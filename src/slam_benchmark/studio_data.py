"""Index completed runs and reconstruct paired data without running either mapper."""

import csv
import json
from pathlib import Path

from catalog import ALGORITHMS, DEFAULT

ROOT = Path.cwd()
RESULTS = ROOT / "results"
FILES = {
    "comparison.png",
    "report.html",
    "report.pdf",
    "comparison.json",
    "audit.json",
    "errors.csv",
    "separation.csv",
    "verification.json",
    "ground_truth.csv",
    "sync/trajectory.csv",
    "cartographer/trajectory.csv",
    "planar.lua",
    *(k + "/trajectory.csv" for k in ALGORITHMS),
    *(k + "/map.cdr" for k in ALGORITHMS),
}


def run_folder(name):
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("Unknown run.")
    folder = RESULTS / name
    if folder.is_symlink() or not (folder / "comparison.json").is_file():
        raise ValueError("This saved run is no longer available.")
    return folder


def enrich(folder, stats):
    # Some recorder versions store the audit and order separately.
    for key in ("audit", "order"):
        path = folder / (key + ".json")
        if key not in stats and path.is_file():
            stats[key] = json.loads(path.read_text())
    return stats


def metadata(folder, stats=None):
    path = folder / "comparison.json"
    if stats is None:
        stats = enrich(folder, json.loads(path.read_text()))
    source = stats.get("source", {}).get("name")
    label_file = folder / "title.txt"
    if label_file.exists():
        title = label_file.read_text().strip()
    elif source and source != "ROS 2 recording":
        title = source.replace(" • ", " · ") + (
            " · Reverse" if stats.get("order", [""])[0] == "cartographer" else ""
        )
    else:
        title = folder.name
    return dict(
        id=folder.name,
        title=title,
        date=int(path.stat().st_mtime),
        source=source,
        synthetic_time=bool(stats.get("source", {}).get("classic")),
        common=stats["common"],
        scans=stats["scans"],
        coverage=stats["coverage"],
        verified=stats.get("audit", {}).get("verified", False),
        algorithms=stats.get("algorithms", DEFAULT),
        summary=[
            {
                k: stats.get(alg, {}).get(k)
                for k in (
                    "ate_rmse_m",
                    "yaw_rmse_deg",
                    "p95_m",
                    "surface_m",
                    "path_m",
                    "end_to_start_m",
                )
            }
            for alg in stats.get("algorithms", DEFAULT)
        ],
        recording_hashes=sorted(stats.get("bag_sha256", {}).values()),
        reference=bool(stats.get("truth_samples")),
        duration=stats.get("duration_s"),
        replayable=bool(stats.get("bag") and (Path(stats["bag"]) / "metadata.yaml").is_file()),
    )


def history():
    runs = []
    for path in RESULTS.glob("*/comparison.json"):
        try:
            runs.append(metadata(run_folder(path.parent.name)))
        except (ValueError, OSError, KeyError, TypeError, IndexError):
            continue
    return sorted(runs, key=lambda run: run["date"], reverse=True)


def load_run(name):
    folder = run_folder(name)
    stats = enrich(folder, json.loads((folder / "comparison.json").read_text()))
    stats.update(metadata(folder, stats))
    stats.pop("bag", None)
    stats["files"] = sorted(file for file in FILES if (folder / file).is_file())
    if not stats["reference"] and "ground_truth.csv" in stats["files"]:
        stats["files"].remove("ground_truth.csv")
    if (folder / "snapshot.json").exists():
        snapshot = json.loads((folder / "snapshot.json").read_text())
        for key in ("time", "position", "heading", "routes", "maps"):
            stats[key] = snapshot[key]
        return stats
    # Use the same immutable snapshot that was exported in a full report.
    if "report.html" in stats["files"]:
        html = (folder / "report.html").read_text()
        for marker in ("const data = {", "const data={"):
            start = html.find(marker)
            if start >= 0:
                try:
                    snapshot, _ = json.JSONDecoder().raw_decode(html, start + len(marker) - 1)
                    if len(snapshot["time"]) == stats["common"] and all(
                        snapshot.get(k) for k in ("routes", "maps", "position")
                    ):
                        for key in (
                            "time",
                            "position",
                            "heading",
                            "routes",
                            "maps",
                            "verification",
                        ):
                            if key in snapshot:
                                stats[key] = snapshot[key]
                        return stats
                except (ValueError, TypeError, KeyError):
                    pass
    return legacy_data(folder, stats)


def legacy_data(folder, stats):
    from evaluate import read_labels
    from report import map_image

    tracks = [read_labels(folder / key / "trajectory.csv") for key in ("sync", "cartographer")]
    if stats["reference"]:
        from simulation import interpolate

        truth = read_labels(folder / "ground_truth.csv")
    csv_file = "errors.csv" if stats["reference"] else "separation.csv"
    with (folder / csv_file).open() as stream:
        reader = csv.reader(stream)
        next(reader)
        rows = list(reader)
    stamps = [int(row[0]) for row in rows]
    if stats["reference"]:
        tracks.append(dict(interpolate(truth, stamps)))
    stats["routes"] = [[track[t] for t in stamps] for track in tracks]
    stats["time"] = [(t - stamps[0]) / 1e9 for t in stamps]
    stats.setdefault("max_gap_s", max((b - a) / 1e9 for a, b in zip(stamps, stamps[1:])))
    stats["position"] = [[100 * float(row[k]) for row in rows] for k in range(1, len(tracks))]
    stats["maps"] = [map_image(folder / key / "map.cdr") for key in ("sync", "cartographer")]
    if stats["reference"]:
        import math

        stats["heading"] = [
            [
                math.degrees(math.remainder(track[t][2] - tracks[-1][t][2], 2 * math.pi))
                for t in stamps
            ]
            for track in tracks[:2]
        ]
    return stats
