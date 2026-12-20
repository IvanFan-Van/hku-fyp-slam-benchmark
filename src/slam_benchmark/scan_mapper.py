"""Two planar, odometry-seeded scan-to-map baselines. No loop closure or label input."""

import hashlib
import json
import math

import cv2
import numpy as np
import rosbag2_py as rb
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.serialization import deserialize_message, serialize_message
from scipy.spatial import cKDTree
from sensor_msgs.msg import LaserScan
from tf2_msgs.msg import TFMessage

from scoring import wrap
from simulation import planar, stamp


def rotation(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, s], [-s, c]])


def transform(xy, pose):
    return xy @ rotation(pose[2]) + pose[:2]


def compose(a, b):
    return np.r_[transform(b[:2], a), wrap(a[2] + b[2])]


def mount(frames, frame):
    pose = np.zeros(3)
    seen = set()
    while frame not in ("base_footprint", "base_link"):
        if frame in seen or frame not in frames:
            raise ValueError("Missing fixed laser transform for " + frame)
        seen.add(frame)
        frame, offset = frames[frame]
        pose = compose(offset, pose)
    if frame == "base_link" and frame in frames and frames[frame][0] == "base_footprint":
        pose = compose(frames[frame][1], pose)
    return pose


def messages(bag, out):
    reader = rb.SequentialReader()
    reader.open(rb.StorageOptions(uri=str(bag), storage_id="sqlite3"), rb.ConverterOptions("", ""))
    reader.set_filter(rb.StorageFilter(topics=["/tf_static", "/scan", "/odom"]))
    channels = {k: hashlib.sha256() for k in ("/scan", "/odom")}
    counts = dict.fromkeys(channels, 0)
    odom, frames, scans = {}, {}, []
    while reader.has_next():
        key, raw, _ = reader.read_next()
        if key == "/tf_static":
            for t in deserialize_message(raw, TFMessage).transforms:
                q = t.transform.rotation
                v = t.transform.translation
                yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y**2 + q.z**2))
                frames[t.child_frame_id.strip("/")] = (
                    t.header.frame_id.strip("/"),
                    np.array([v.x, v.y, yaw]),
                )
            continue
        channels[key].update(len(raw).to_bytes(8, "little") + raw)
        counts[key] += 1
        if key == "/odom":
            m = deserialize_message(raw, Odometry)
            odom[stamp(m)] = planar(m.pose.pose)
        else:
            scans.append(deserialize_message(raw, LaserScan))
    (out / "inputs.json").write_text(
        json.dumps({k: dict(count=counts[k], sha256=h.hexdigest()) for k, h in channels.items()})
    )
    times = np.array(sorted(odom))
    if not len(times):
        raise ValueError("Missing odometry.")
    values = np.array([odom[t] for t in times])
    values[:, 2] = np.unwrap(values[:, 2])
    stamps = [stamp(s) for s in scans]
    wheel = np.array([np.interp(stamps, times, column) for column in values.T]).T
    for s, w in zip(scans, wheel):
        laser = mount(frames, s.header.frame_id.strip("/"))
        ranges = np.asarray(s.ranges)
        angles = s.angle_min + np.arange(len(ranges)) * s.angle_increment
        keep = np.isfinite(ranges) & (ranges > s.range_min) & (ranges < min(s.range_max, 25))
        points = np.column_stack((np.cos(angles[keep]), np.sin(angles[keep]))) * ranges[keep, None]
        yield stamp(s), w, laser, transform(points, laser)


def icp(points, pose, tree):
    """Trim distant correspondences and solve a rigid 2-D least squares fit."""
    for _ in range(9):
        world = transform(points, pose)
        distances, idx = tree.query(world, distance_upper_bound=0.24)
        mask = distances < min(0.24, max(0.045, np.percentile(np.minimum(distances, 0.24), 80)))
        if mask.sum() < max(12, len(points) * 0.35):
            break
        a, b = world[mask], tree.data[idx[mask]]
        x, y = a.mean(0), b.mean(0)
        mat = (a - x).T @ (b - y)
        yaw = math.atan2(mat[0, 1] - mat[1, 0], np.trace(mat))
        updated = np.r_[(pose[:2] - x) @ rotation(yaw) + y, pose[2] + yaw]
        change = np.linalg.norm(updated - pose)
        pose = updated
        if change < 0.00025:
            break
    return pose


def correlate(points, pose, field):
    """Coarse-to-fine discrete SE(2) search over a local likelihood field."""
    image, origin = field
    prior = pose.copy()
    offsets = np.array([(x, y) for x in range(-2, 3) for y in range(-2, 3)])
    for step in (0.05, 0.0125):
        best = -np.inf
        center = pose.copy()
        for yaw in center[2] + np.arange(-2, 3) * step * 0.35:
            shifts = center[:2] + offsets * step
            xy = np.rint((points @ rotation(yaw) + shifts[:, None, :] - origin) / 0.025).astype(int)
            x, y = xy.transpose(2, 0, 1)
            scores = image[y.clip(0, len(image) - 1), x.clip(0, image.shape[1] - 1)].mean(1)
            scores -= 1.8 * ((shifts - prior[:2]) ** 2).sum(1) + 5 * (yaw - prior[2]) ** 2
            i = scores.argmax()
            if scores[i] > best:
                pose = np.r_[shifts[i], yaw]
                best = scores[i]
    return pose


def build_target(keyframes, kind):
    cloud = np.vstack(keyframes)
    if kind == "icp":
        return cKDTree(cloud)
    origin = cloud.min(0) - 0.5
    ij = np.rint((cloud - origin) / 0.025).astype(int)
    image = np.ones(tuple(ij.max(0)[::-1] + 21), np.uint8)
    image[ij[:, 1], ij[:, 0]] = 0
    d = cv2.distanceTransform(image, cv2.DIST_L2, 3)
    return np.exp(-0.5 * (d / 2.4) ** 2), origin


def occupancy(rays, res=0.05):
    bounds = np.vstack([np.vstack([a, b]) for a, b in rays])
    lo = bounds.min(0) - res
    w, h = np.ceil((bounds.max(0) - lo) / res).astype(int) + 2
    odds = np.zeros((h, w), np.int16)
    for origin, endpoints in rays:
        a = tuple(np.floor((origin - lo) / res).astype(int))
        b = np.floor((endpoints - lo) / res).astype(int)
        free = np.zeros_like(odds, dtype=np.uint8)
        for p in b:
            cv2.line(free, a, tuple(p), 1)
        odds -= free
        odds[b[:, 1], b[:, 0]] += 4
    grid = OccupancyGrid()
    grid.header.frame_id = "map"
    grid.info.resolution = res
    grid.info.width, grid.info.height = int(w), int(h)
    grid.info.origin.orientation.w = 1.0
    grid.info.origin.position.x, grid.info.origin.position.y = lo.tolist()
    grid.data = np.where(odds == 0, -1, np.where(odds > 0, 100, 0)).ravel().tolist()
    return grid


def execute(bag, out, kind):
    out.mkdir()
    pose = np.zeros(3)
    previous = target = anchor = None
    cloud, rays = [], []
    matcher = icp if kind == "icp" else correlate
    with (out / "trajectory.csv").open("w") as stream:
        stream.write("# stamp_ns,x_m,y_m,yaw_rad\n")
        for t, wheel, laser, points in messages(bag, out):
            if previous is not None:
                local = (wheel[:2] - previous[:2]) @ rotation(-previous[2])
                pose = compose(pose, np.r_[local, wheel[2] - previous[2]])
            previous = wheel
            sample = points[:: max(1, len(points) // 200)]
            if len(sample) >= 16:
                if target is not None:
                    pose = matcher(sample, pose, target)
                if (
                    anchor is None
                    or np.linalg.norm(anchor[:2] - pose[:2]) > 0.12
                    or abs(wrap(anchor[2] - pose[2])) > 0.12
                ):
                    anchor = pose.copy()
                    cloud.append(transform(points, pose))
                    cloud = cloud[-10:]
                    target = build_target(cloud, kind)
                    rays.append((transform(laser[:2], pose), cloud[-1]))
            stream.write(f"{t},{pose[0]},{pose[1]},{pose[2]}\n")
    if not rays:
        raise ValueError("Too few valid laser returns to build a map.")
    (out / "map.cdr").write_bytes(serialize_message(occupancy(rays)))
