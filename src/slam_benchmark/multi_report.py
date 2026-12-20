"""Compare any selected mappers on one shared support, including unlabelled bags."""

import hashlib
import html
import json

import numpy as np
from nav_msgs.msg import OccupancyGrid
from rclpy.serialization import deserialize_message

from catalog import ALGORITHMS, obstacles, world_path
from report import map_image
from scoring import evaluate_track
from simulation import interpolate


def surface_error(path, source):
    """Median distance from estimated occupied cell centers to the nearest SDF surface."""
    if not source.get("world") or not source.get("geometry_sha256"):
        return None
    world = world_path(source["world"])
    if hashlib.sha256(world.read_bytes()).hexdigest() != source["geometry_sha256"]:
        return None
    grid = deserialize_message(path.read_bytes(), OccupancyGrid)
    info = grid.info
    row, col = np.where(np.array(grid.data).reshape(info.height, info.width) > 50)
    if not len(row):
        return None
    x = (col + 0.5) * info.resolution + info.origin.position.x
    y = (row + 0.5) * info.resolution + info.origin.position.y
    distances = []
    for px, py, a, w, h in obstacles(source["world"]):
        u, v = x - px, y - py
        if h:
            dx = abs(u * np.cos(a) + v * np.sin(a)) - w / 2
            dy = abs(-u * np.sin(a) + v * np.cos(a)) - h / 2
            distances.append(np.hypot(dx.clip(0), dy.clip(0)) + abs(np.maximum(dx, dy).clip(max=0)))
        else:
            distances.append(abs(np.hypot(u, v) - w))
    if distances:
        return float(np.median(np.min(distances, axis=0)))


def publish(out, bag, names, tracks, truth, common, scans, rate, audit):
    from comparison import run_details

    labels = dict(interpolate(truth, common)) if truth else dict.fromkeys(sorted(common))
    if len(labels) < 2:
        raise ValueError("Need at least two scan timestamps shared by all selected mappers.")
    scores = run_details(out, bag, truth, scans, labels, rate, audit)
    scores["algorithms"] = names
    stamps = np.array(list(labels), dtype=np.int64)
    routes = [np.array([track[t] for t in stamps]) for track in tracks]
    if truth:
        ref = np.array(list(labels.values()))
        scores["reference_path_m"] = float(
            np.linalg.norm(np.diff(ref[:, :2], axis=0), axis=1).sum()
        )
    errors, headings, maps = [], [], []
    for name, track, route in zip(names, tracks, routes):
        if truth:
            stats, error, yaw = evaluate_track(stamps, route, ref)
            errors.append(error)
            headings.append(yaw)
        else:
            stats = dict(
                path_m=float(np.linalg.norm(np.diff(route[:, :2], axis=0), axis=1).sum()),
                end_to_start_m=float(np.linalg.norm(route[-1, :2] - route[0, :2])),
            )
        path = out / name / "map.cdr"
        maps.append(map_image(path))
        stats.update(
            poses=len(track),
            scan_matches=len(scans.intersection(track)),
            surface_m=surface_error(path, scores["source"]),
            known_m2=maps[-1]["known"],
        )
        scores[name] = stats
    if truth:
        routes.append(ref)
        keys = [n + "_m" for n in names] + [n + "_yaw_deg" for n in names]
    else:
        errors = [
            np.maximum.reduce(
                [
                    np.linalg.norm(a[:, :2] - b[:, :2], axis=1)
                    for i, a in enumerate(routes)
                    for b in routes[:i]
                ]
            )
        ]
        keys = ["max_pair_separation_m"]
        scores["median_separation_m"] = float(np.median(errors[0]))
    with (out / ("errors.csv" if truth else "separation.csv")).open("w") as f:
        f.write("stamp_ns," + ",".join(keys) + "\n")
        for row in zip(stamps, *errors, *headings):
            f.write(",".join(map(str, row)) + "\n")
    data = dict(
        time=((stamps - stamps[0]) / 1e9).round(6).tolist(),
        position=(np.array(errors) * 100).round(5).tolist(),
        heading=np.array(headings).round(5).tolist(),
        routes=np.round(routes, 6).tolist(),
        maps=maps,
    )
    (out / "snapshot.json").write_text(json.dumps(data, separators=(",", ":"), allow_nan=False))
    render(out, scores, data, truth)
    (out / "comparison.json").write_text(json.dumps(scores, indent=2, allow_nan=False))


def render(out, scores, data, truth):
    import base64
    from io import BytesIO

    from matplotlib.figure import Figure
    from PIL import Image

    names = scores["algorithms"]
    colors = ["#1865db", "#cf591b", "#00886c", "#9745cb"]
    title = html.escape(scores["source"]["name"])
    figure = Figure(figsize=(13, 9), layout="constrained")
    axes = figure.add_gridspec(2, len(names), height_ratios=[1.25, 1])
    chart = figure.add_subplot(axes[1, :])
    rows = []
    maps = data["maps"]
    for i, name in enumerate(names):
        label = ALGORITHMS[name]
        ax = figure.add_subplot(axes[0, i])
        m = maps[i]
        ax.imshow(
            Image.open(BytesIO(base64.b64decode(m["image"]))),
            extent=(m["x"], m["x"] + m["w"], m["y"], m["y"] + m["h"]),
        )
        ax.set_xlim(min(g["x"] for g in maps), max(g["x"] + g["w"] for g in maps))
        ax.set_ylim(min(g["y"] for g in maps), max(g["y"] + g["h"] for g in maps))
        ax.set_title(label, color=colors[i], weight="bold")
        ax.plot(*np.array(data["routes"][i]).T[:2], color=colors[i], lw=2)
        if truth:
            ax.plot(*np.array(data["routes"][-1]).T[:2], "--", color="#263345", lw=0.8)
            chart.plot(data["time"], data["position"][i], color=colors[i], label=label)
        ax.axis("off")
        d = scores[name]
        cells = (
            [
                f"{d['ate_rmse_m'] * 100:.2f} cm",
                f"{d['yaw_rmse_deg']:.2f}°",
                f"{d['p95_m'] * 100:.2f} cm",
            ]
            if truth
            else [f"{d['path_m']:.2f} m", f"{d['end_to_start_m']:.2f} m"]
        )
        cells += [
            f"{d['known_m2']:.2f} m²",
            f"{d['surface_m'] * 100:.2f} cm" if d["surface_m"] is not None else "—",
        ]
        rows.append("<tr><th>" + label + "</th><td>" + "</td><td>".join(cells) + "</td></tr>")
    if not truth:
        chart.plot(data["time"], data["position"][0], label="Largest pairwise gap")
    chart.set_ylabel("Position error (cm)" if truth else "Separation (cm)")
    chart.set_xlabel("Elapsed time (s)")
    chart.legend(ncol=len(names))
    chart.grid(alpha=0.2)
    figure.savefig(out / "comparison.png", dpi=140)
    png = base64.b64encode((out / "comparison.png").read_bytes()).decode()
    columns = (
        "<th>Position RMSE</th><th>Heading RMSE</th><th>95th percentile</th>"
        if truth
        else "<th>Path</th><th>End to start</th>"
    )
    note = (
        "Dashed lines show the reference. Errors use only timestamps shared by all algorithms."
        if truth
        else "No reference. The largest distance between any two estimates does not establish accuracy."
    )
    if scores["source"].get("classic"):
        note += " Reconstructed 5 Hz timing. Supplied odometry is a motion prior only."
    (
        out / "report.html"
    ).write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>SLAM Studio · {title}</title>
<style>body{{font:15px system-ui;color:#182842;max-width:1140px;margin:3% auto;padding:0 3%}}b{{color:#235cea}}table,img{{width:100%}}th,td{{padding:10px;border-bottom:1px solid #dae2ee;text-align:left}}button{{float:right;padding:10px}}@media print{{button{{display:none}}body{{font-size:10px}}}}</style>
<button onclick="window.print()">Print / Save PDF</button><b>SLAM STUDIO / COMPARISON</b><h1>{title}</h1>
<p>{scores["common"]} of {scores["scans"]} scans · {scores["coverage"]:.1%} paired · {scores["duration_s"]:.1f} s · Inputs verified</p>
<table><tr><th>Mapper</th>{columns}<th>Mapped area</th><th>Surface offset</th></tr>{"".join(rows)}</table>
<p>{note} Area counts known cells. Surface offset is the median distance from occupied cells to the nearest modeled Gazebo wall or obstacle. It does not measure missing walls.</p>
<img alt="Maps and position chart" src="data:image/png;base64,{png}"><script></script></html>""")
