"""Audit serialized sensor messages seen by a separate ROS subscriber."""

import hashlib
import json

from nav_msgs.msg import Odometry
from sensor_msgs.msg import LaserScan


class InputAudit:
    def __init__(self, node):
        self.channels = {}
        for topic, kind in [("/scan", LaserScan), ("/odom", Odometry)]:
            self.channels[topic] = (0, hashlib.sha256())
            node.create_subscription(
                kind, topic, lambda data, k=topic: self.add(k, data), 100, raw=True
            )

    def add(self, key, data):
        count, digest = self.channels[key]
        digest.update(len(data).to_bytes(8, "little"))
        digest.update(data)
        self.channels[key] = count + 1, digest

    def save(self, out):
        records = {k: dict(count=n, sha256=d.hexdigest()) for k, (n, d) in self.channels.items()}
        (out / "inputs.json").write_text(json.dumps(records, indent=2))


def inspect_inputs(bag, out):
    import rosbag2_py as rb

    reader = rb.SequentialReader()
    reader.open(rb.StorageOptions(uri=str(bag), storage_id="sqlite3"), rb.ConverterOptions("", ""))
    reader.set_filter(rb.StorageFilter(topics=["/scan", "/odom"]))
    channels = {k: hashlib.sha256() for k in ["/scan", "/odom"]}
    counts = dict.fromkeys(channels, 0)
    while reader.has_next():
        key, data, _ = reader.read_next()
        channels[key].update(len(data).to_bytes(8, "little"))
        channels[key].update(data)
        counts[key] += 1
    expected = {k: dict(count=counts[k], sha256=v.hexdigest()) for k, v in channels.items()}
    if not all(counts.values()):
        raise ValueError("The recording has empty laser or wheel data.")
    observed = {
        name: json.loads((out / name / "inputs.json").read_text())
        for name in ["sync", "cartographer"]
    }
    verified = all(v == expected for v in observed.values())
    return dict(expected=expected, observed=observed, verified=verified)
