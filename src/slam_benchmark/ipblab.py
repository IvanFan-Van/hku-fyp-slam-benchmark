"""Convert PRBonn lidar sequences to ROS 2 bags. Only IPBLab supplies a reference."""

import hashlib
import json
import math
import os
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import rosbag2_py as rb
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import Odometry
from rclpy.serialization import serialize_message
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_msgs.msg import TFMessage

from catalog import CLASSIC

URL = "https://www.ipb.uni-bonn.de/html/projects/kuang2023ral/ipblab.zip"
DIGEST = "e554004646b05a16a9bc7858bf1176bc412ebe814ef1256a1e6eeadc61e77baa"


CLASSIC_URL = "https://www.ipb.uni-bonn.de/html/projects/kuang2023ral/2dslam.zip"
CLASSIC_HASH = "ce1971c8bb414bad95c194d161927b1f15a05ca6c488e7a0a15ec6925103765c"


def archive(url=URL, digest=DIGEST):
    cache = Path.home() / ".cache/slam-benchmark"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / url.split("/")[-1]
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as temp:
            try:
                with urllib.request.urlopen(url, timeout=45) as response:
                    temp.write(response.read(20000000))
                temp.flush()
                verify(Path(temp.name), digest)
                os.replace(temp.name, path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
    verify(path, digest)
    return path


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Dataset archive checksum mismatch. Check the download before continuing.")


def local_pose(pose, origin):
    x, y, a = origin
    dx, dy = pose[0] - x, pose[1] - y
    return (dx * math.cos(a) + dy * math.sin(a), dy * math.cos(a) - dx * math.sin(a), pose[2] - a)


def odometry(t, pose, frame):
    msg = Odometry()
    msg.header.frame_id = frame
    msg.header.stamp = t
    msg.child_frame_id = "base_footprint"
    x, y, a = pose
    p = msg.pose.pose
    p.position.x, p.position.y = x, y
    p.orientation.z, p.orientation.w = math.sin(a / 2), math.cos(a / 2)
    return msg


def convert(path, classic=None, limit=None):
    if classic:
        with ZipFile(archive(CLASSIC_URL, CLASSIC_HASH)) as z:
            dataset = json.load(z.open(classic + "/train.json"))
        # The published splits omit reliable time and independent ground truth.
        # Use file order and the supplied odom field only as a motion prior.
        rows = [
            dict(timestamp=i * 0.2, odom_reading=row["odom"], range_reading=row["range_readings"])
            for i, row in enumerate(dataset["scans"][:limit])
        ]
        mount = np.eye(4)
        laser = dict(
            angle_min=dataset["angle_min"],
            angle_increment=dataset["angle_res"],
            angle_max=dataset["angle_min"] + (dataset["num_beams"] - 1) * dataset["angle_res"],
            range_min=0.05,
            range_max=dataset["max_range"],
        )
    else:
        with ZipFile(archive()) as z:
            rows = json.load(z.open("ipblab/loc_test/test1/seq_1.json"))["scans"]
            laser = json.load(z.open("ipblab/lidar_info.json"))
            mount = np.loadtxt(z.open("ipblab/loc_test/b2l.txt"))
    writer = rb.SequentialWriter()
    writer.open(rb.StorageOptions(uri=str(path), storage_id="sqlite3"), rb.ConverterOptions("", ""))
    for topic, kind in [
        ("/scan", "sensor_msgs/msg/LaserScan"),
        ("/tf", "tf2_msgs/msg/TFMessage"),
        ("/tf_static", "tf2_msgs/msg/TFMessage"),
        ("/odom", "nav_msgs/msg/Odometry"),
        ("/ground_truth/odom", "nav_msgs/msg/Odometry"),
    ]:
        if classic and topic == "/ground_truth/odom":
            continue
        writer.create_topic(rb.TopicMetadata(name=topic, type=kind, serialization_format="cdr"))
    fixed = TransformStamped()
    fixed.header.frame_id = "base_footprint"
    fixed.child_frame_id = "laser"
    offset = fixed.transform.translation
    offset.x, offset.y, offset.z = mount[:3, 3].tolist()
    yaw = math.atan2(mount[1, 0], mount[0, 0])
    fixed.transform.rotation.z = math.sin(yaw / 2)
    fixed.transform.rotation.w = math.cos(yaw / 2)
    writer.write("/tf_static", serialize_message(TFMessage(transforms=[fixed])), 1000000000)
    scan = LaserScan()
    scan.header.frame_id = "laser"
    for field in ["angle_min", "angle_max", "angle_increment", "range_min", "range_max"]:
        setattr(scan, field, float(laser[field]))
    for row in rows:
        # Cartographer uses 100 ns ticks. Round once for every channel before replay.
        stamp = 2000000000 + round(row["timestamp"] * 1e7) * 100
        t = Time(nanoseconds=stamp).to_msg()
        wheel = odometry(t, local_pose(row["odom_reading"], rows[0]["odom_reading"]), "odom")
        if not classic:
            ref = odometry(t, local_pose(row["pose_gt"], rows[0]["pose_gt"]), "world")
        tf = TransformStamped(header=wheel.header, child_frame_id=wheel.child_frame_id)
        tf.transform.translation.x = wheel.pose.pose.position.x
        tf.transform.translation.y = wheel.pose.pose.position.y
        tf.transform.rotation = wheel.pose.pose.orientation
        scan.header.stamp = t
        scan.ranges = row["range_reading"]
        writer.write("/tf", serialize_message(TFMessage(transforms=[tf])), stamp)
        writer.write("/odom", serialize_message(wheel), stamp + 1000000)
        writer.write("/scan", serialize_message(scan), stamp + 5000000)
        if not classic:
            writer.write("/ground_truth/odom", serialize_message(ref), stamp + 6000000)
    del writer
    if classic:
        (path / "source.json").write_text(
            json.dumps(
                dict(
                    name=CLASSIC[classic] + " · " + str(len(rows)) + " scans",
                    url=CLASSIC_URL,
                    archive_sha256=CLASSIC_HASH,
                    split="train",
                    scans=len(rows),
                    classic=classic,
                    timing="Synthetic 5 Hz, file order",
                    origin="Supplied odom prior only, laser at base origin. No independent reference.",
                ),
                indent=2,
            )
        )
        return
    (path / "source.json").write_text(
        json.dumps(
            dict(
                name="IPBLab • Test 1",
                url=URL,
                archive_sha256=DIGEST,
                scans=len(rows),
                timing="Original intervals, +2 s, rounded to 100 ns",
                origin="Independent initial SE(2) poses for odometry and reference",
            ),
            indent=2,
        )
    )
