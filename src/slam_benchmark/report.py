"""Build a portable report. No server, CDN or access to the original bag is required."""

import json
from base64 import b64encode
from io import BytesIO
from pathlib import Path

import numpy as np
from nav_msgs.msg import OccupancyGrid
from PIL import Image
from rclpy.serialization import deserialize_message


def map_image(path):
    msg = deserialize_message(path.read_bytes(), OccupancyGrid)
    info = msg.info
    p = info.origin.position
    cells = np.asarray(msg.data, dtype=int).reshape(info.height, info.width)
    rgb = np.where(
        cells[:, :, None] < 0,
        [215, 225, 233],
        [251, 253, 254] - np.maximum(cells, 0)[:, :, None] * np.array([2.25, 2.1, 1.9]),
    )
    buf = BytesIO()
    Image.fromarray(rgb[::-1].astype("uint8")).save(buf, format="PNG")
    return dict(
        image=b64encode(buf.getvalue()).decode(),
        x=p.x,
        y=p.y,
        w=info.width * info.resolution,
        h=info.height * info.resolution,
        resolution=info.resolution,
        known=float(np.sum(cells >= 0) * info.resolution**2),
    )


def render(out, tracks, labels, scores, t, errors, headings):
    public = {k: v for k, v in scores.items() if k != "bag"}
    verification = out / "verification.json"
    if verification.exists():
        check = json.loads(verification.read_text())
        import hashlib

        if all(
            hashlib.sha256((out / f).read_bytes()).hexdigest() == digest
            for f, digest in check["fingerprints"][0].items()
        ):
            public["verification"] = check
    public["maps"] = [map_image(out / name / "map.cdr") for name in ("sync", "cartographer")]
    public["routes"] = [
        np.round([track[k] for k in labels], 6).tolist() for track in [*tracks, labels]
    ]
    public["time"] = t.round(6).tolist()
    public["position"] = (np.array(errors) * 100).round(5).tolist()
    public["heading"] = np.array(headings).round(5).tolist()
    payload = json.dumps(public, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    html = Path(__file__).with_name("report.html").read_text()
    (out / "report.html").write_text(html.replace("/*DATA*/", payload))
