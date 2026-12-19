"""Score online poses at identical scan stamps; never replay the reference topic."""

import hashlib
import json

import numpy as np
import rosbag2_py as rb
from audit import inspect_inputs
from evaluate import read_labels
from nav_msgs.msg import Odometry
from rclpy.serialization import deserialize_message
from scoring import evaluate_track
from sensor_msgs.msg import LaserScan
from simulation import interpolate, planar, stamp


def reference(bag):
    reader = rb.SequentialReader()
    reader.open(rb.StorageOptions(uri=str(bag), storage_id="sqlite3"), rb.ConverterOptions("", ""))
    types = {item.name: item.type for item in reader.get_all_topics_and_types()}
    needed = {
        "/scan": "sensor_msgs/msg/LaserScan",
        "/odom": "nav_msgs/msg/Odometry",
        "/tf": "tf2_msgs/msg/TFMessage",
        "/tf_static": "tf2_msgs/msg/TFMessage",
    }
    missing = [k for k, v in needed.items() if types.get(k) != v]
    if missing:
        raise ValueError("Missing robot data: " + ", ".join(missing))
    reader.set_filter(rb.StorageFilter(topics=["/ground_truth/odom", "/scan", "/tf", "/tf_static"]))
    truth, scans = {}, set()
    while reader.has_next():
        topic, raw, _ = reader.read_next()
        if topic in ("/tf", "/tf_static"):
            from tf2_msgs.msg import TFMessage

            if any(
                t.header.frame_id.lstrip("/") == "map"
                for t in deserialize_message(raw, TFMessage).transforms
            ):
                raise ValueError("Stop other mapping or localization apps before recording.")
        elif topic == "/scan":
            timestamp = stamp(deserialize_message(raw, LaserScan))
            if timestamp in scans:
                raise ValueError("Duplicate laser timestamp. Use a single continuous recording.")
            scans.add(timestamp)
        else:
            msg = deserialize_message(raw, Odometry)
            if stamp(msg) in truth:
                raise ValueError("Duplicate reference timestamp.")
            truth[stamp(msg)] = planar(msg.pose.pose)
    if len(scans) < 2:
        raise ValueError("No usable laser scans. Check that the laser is on.")
    return truth, scans


def run_details(out, bag, truth, scans, labels, rate, audit):
    scores = dict(
        bag=str(bag.resolve()),
        scans=len(scans),
        truth_samples=len(truth),
        common=len(labels),
        coverage=len(labels) / len(scans),
    )
    with (out / "ground_truth.csv").open("w") as f:
        f.write("# stamp_ns,x_m,y_m,yaw_rad\n")
        for t, (x, y, a) in sorted(truth.items()):
            f.write(f"{t},{x},{y},{a}\n")
    scores["rate"] = rate
    scores["order"] = (
        json.loads((out / "order.json").read_text())
        if (out / "order.json").exists()
        else ["sync", "cartographer"]
    )
    scores["audit"] = audit
    source = bag / "source.json"
    scores["source"] = (
        json.loads(source.read_text()) if source.exists() else {"name": "ROS 2 recording"}
    )
    scores["duration_s"] = (max(scans) - min(scans)) / 1e9
    scores["max_gap_s"] = float(np.max(np.diff(list(labels)))) / 1e9
    scores["time_span_fraction"] = (max(labels) - min(labels)) / (max(scans) - min(scans))
    scores["bag_sha256"] = {}
    for db in bag.glob("*.db3"):
        digest = hashlib.sha256()
        with db.open("rb") as stream:
            for block in iter(lambda: stream.read(1048576), b""):
                digest.update(block)
        scores["bag_sha256"][db.name] = digest.hexdigest()
    return scores


def compare(bag, out, truth, scans, rate):
    names = ["sync", "cartographer"]
    tracks = [read_labels(out / k / "trajectory.csv") for k in names]
    # A late first scan can give a moving robot a different map origin.
    for name, track in zip(names, tracks) if truth else ():
        t = min(track)
        nearest = min(truth, key=lambda k: abs(k - t))
        x, y, yaw = truth[nearest]
        if np.hypot(x, y) > 0.02 or abs(yaw) > 0.02:
            raise ValueError(
                f"{name} initialized away from the origin. Replay the stationary start with --rate 0.5"
            )
    audit = inspect_inputs(bag, out)
    (out / "audit.json").write_text(json.dumps(audit, indent=2))
    if not audit["verified"]:
        raise ValueError(
            "Replay inputs differ from the recording. Retry at a slower rate. See audit.json."
        )
    common = scans.intersection(*tracks)
    if not truth:
        return unlabelled(out, bag, names, tracks, scans, sorted(common), rate)
    labels = dict(interpolate(truth, common))
    if len(labels) < 2:
        raise ValueError("Not enough common scan timestamps with reference poses")
    scores = run_details(out, bag, truth, scans, labels, rate, audit)
    stamps = np.array(list(labels), dtype=np.int64)
    t = (stamps - stamps[0]) * 1e-9
    ref = np.array(list(labels.values()))
    scores["reference_path_m"] = float(np.linalg.norm(np.diff(ref[:, :2], axis=0), axis=1).sum())
    errors, headings = [], []
    for name, track in zip(names, tracks):
        samples = np.array([track[s] for s in labels])
        metrics, error, yaw = evaluate_track(stamps, samples, ref)
        metrics.update(poses=len(track), scan_matches=len(scans.intersection(track)))
        scores[name] = metrics
        errors.append(error)
        headings.append(yaw)
    with (out / "errors.csv").open("w") as f:
        f.write("stamp_ns,toolbox_m,cartographer_m,toolbox_yaw_deg,cartographer_yaw_deg\n")
        for row in zip(stamps, *errors, *headings):
            f.write(",".join(map(str, row)) + "\n")
    data = json.dumps(scores, indent=2, allow_nan=False)
    from plots import plot

    plot(out, names, tracks, labels, scores, t, errors)
    from report import render

    render(out, tracks, labels, scores, t, errors, headings)
    (out / "comparison.json").write_text(data + "\n")
    print(data, flush=True)


def unlabelled(out, bag, names, tracks, scans, common, rate):
    """Compare estimates without assuming that either is a reference."""
    from plots import plot_separation

    if len(common) < 2:
        raise ValueError("No shared scan times. Check the laser and wheel clock settings.")
    xy = [np.array([track[t][:2] for t in common]) for track in tracks]
    gap = np.linalg.norm(xy[0] - xy[1], axis=1)
    seconds = (np.array(common) - common[0]) / 1e9
    scores = dict(
        bag=str(bag.resolve()),
        scans=len(scans),
        truth_samples=0,
        rate=rate,
        common=len(common),
        coverage=len(common) / len(scans),
        median_separation_m=float(np.median(gap)),
    )
    plot_separation(out, names, tracks, xy, common, scores, seconds, gap)
    with (out / "separation.csv").open("w") as f:
        f.write("stamp_ns,separation_m\n")
        for stamp_ns, distance in zip(common, gap):
            f.write(f"{stamp_ns},{distance}\n")
    (out / "comparison.json").write_text(json.dumps(scores, indent=2) + "\n")
