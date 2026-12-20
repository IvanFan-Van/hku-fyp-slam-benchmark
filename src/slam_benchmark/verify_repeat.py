#!/usr/bin/env python3
"""Independently verify two IPBLab trials against the published TUM file."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from ipblab import DIGEST, archive


def check_trial(folder, times, positions, rotations):
    scores = json.loads((folder / "comparison.json").read_text())
    if not scores["audit"]["verified"] or scores["source"]["archive_sha256"] != DIGEST:
        raise ValueError("Expected audited IPBLab results.")
    paired = np.loadtxt(folder / "errors.csv", delimiter=",", skiprows=1, ndmin=2)
    if len(paired) != scores["common"] or not np.all(np.diff(paired[:, 0]) > 0):
        raise ValueError("Inconsistent matched timestamps.")
    idx = np.searchsorted(times, paired[:, 0])
    np.testing.assert_array_equal(times[idx], paired[:, 0])
    discrepancies = []
    names = scores.get("algorithms", ["sync", "cartographer"])
    for column, mapper in enumerate(names):
        poses = np.loadtxt(folder / mapper / "trajectory.csv", delimiter=",", skiprows=1, ndmin=2)
        samples = poses[np.searchsorted(poses[:, 0], paired[:, 0])]
        np.testing.assert_array_equal(samples[:, 0], paired[:, 0])
        distance = np.abs(samples[:, 1] + 1j * samples[:, 2] - positions[idx])
        angle = np.angle(np.exp(1j * samples[:, 3]) / rotations[idx], deg=True)
        np.testing.assert_allclose(distance, paired[:, column + 1], rtol=0, atol=1e-9)
        np.testing.assert_allclose(angle, paired[:, column + 1 + len(names)], rtol=0, atol=1e-9)
        np.testing.assert_allclose(
            np.linalg.norm(distance) / np.sqrt(len(distance)),
            scores[mapper]["ate_rmse_m"],
            rtol=0,
            atol=1e-9,
        )
        discrepancies.append(float(np.max(abs(distance - paired[:, column + 1]))))
    return scores, max(discrepancies)


def verify(first, second):
    with ZipFile(archive()) as z:
        tum = np.loadtxt(z.open("ipblab/loc_test/test1/seq_1_gt_pose.txt"))
    times = np.rint(tum[:, 0] * 1e7).astype(np.int64) * 100 + 2000000000
    xy = tum[:, 1] + 1j * tum[:, 2]
    rotations = (tum[:, 7] + 1j * tum[:, 6]) ** 2
    reference = (times, (xy - xy[0]) / rotations[0], rotations / rotations[0])
    a, da = check_trial(first, *reference)
    b, db = check_trial(second, *reference)
    if (
        a["bag_sha256"] != b["bag_sha256"]
        or a["rate"] != b["rate"]
        or a["order"] != b["order"][::-1]
    ):
        raise ValueError("Expected the same bag and speed, with opposite mapper order.")
    files = ["errors.csv", "planar.lua", *(name + "/trajectory.csv" for name in a["order"])]
    fingerprints = [
        {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in files}
        for root in (first, second)
    ]
    validation = dict(
        identical=fingerprints[0] == fingerprints[1],
        fingerprints=fingerprints,
        max_numeric_difference_m=max(da, db),
        orders=[a["order"], b["order"]],
        coverage=[a["coverage"], b["coverage"]],
        rate=a["rate"],
    )
    (first / "verification.json").write_text(json.dumps(validation, indent=2))
    from comparison import compare
    from comparison import reference as read_reference

    bag = Path(a["bag"])
    compare(bag, first, *read_reference(bag), a["rate"])
    print(json.dumps(validation, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    verify(args.first, args.second)
