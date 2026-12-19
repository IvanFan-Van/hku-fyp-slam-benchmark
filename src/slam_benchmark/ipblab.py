"""Convert PRBonn IPBLab test 1 to a ROS 2 SQLite bag with separate reference."""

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

URL = "https://www.ipb.uni-bonn.de/html/projects/kuang2023ral/ipblab.zip"
DIGEST = "e554004646b05a16a9bc7858bf1176bc412ebe814ef1256a1e6eeadc61e77baa"


def archive():
    cache = Path.home() / ".cache/slam-benchmark"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "ipblab.zip"
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as temp:
            try:
                with urllib.request.urlopen(URL, timeout=45) as response:
                    temp.write(response.read(20000000))
                temp.flush()
                verify(Path(temp.name))
                os.replace(temp.name, path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
    verify(path)
    return path


def verify(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("IPBLab archive checksum mismatch. Check the download before continuing.")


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


def convert(path):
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
        setattr(scan, field, laser[field])
    for row in rows:
        # Cartographer uses 100 ns ticks. Round once for every channel before replay.
        stamp = 2000000000 + round(row["timestamp"] * 1e7) * 100
        t = Time(nanoseconds=stamp).to_msg()
        wheel = odometry(t, local_pose(row["odom_reading"], rows[0]["odom_reading"]), "odom")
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
        writer.write("/ground_truth/odom", serialize_message(ref), stamp + 6000000)
    del writer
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
