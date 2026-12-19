"""Paired SE(2) evaluation. All timestamps are integer nanoseconds."""

import numpy as np


def wrap(angle):
    return (angle + np.pi) % (2 * np.pi) - np.pi


def rmse(values):
    return float(np.sqrt(np.mean(np.square(values))))


def relative_motion(poses, start, end):
    """Displacement in each interval's initial body frame."""
    dx, dy, da = (poses[end] - poses[start]).T
    yaw = poses[start, 2]
    c, s = np.cos(yaw), np.sin(yaw)
    return np.column_stack((dx * c + dy * s, dy * c - dx * s, wrap(da)))


def interval_pairs(stamps, seconds=1.0, tolerance=0.06):
    t = np.asarray(stamps, dtype=np.int64)
    target = t + round(seconds * 1e9)
    right = np.searchsorted(t, target).clip(1, len(t) - 1)
    nearest = np.where(abs(t[right] - target) < abs(t[right - 1] - target), right, right - 1)
    valid = abs(t[nearest] - target) <= round(tolerance * 1e9)
    return np.nonzero(valid)[0], nearest[valid]


def evaluate_track(stamps, estimate, reference):
    if len(stamps) < 2 or not np.all(np.diff(stamps) > 0):
        raise ValueError("Expected at least two distinct, increasing timestamps.")
    if estimate.shape != reference.shape or estimate.shape != (len(stamps), 3):
        raise ValueError("Pose arrays must have one planar pose per shared timestamp.")
    if not np.isfinite([estimate, reference]).all():
        raise ValueError("A pose contains a non-finite number.")
    delta = estimate - reference
    error = np.linalg.norm(delta[:, :2], axis=1)
    heading = np.degrees(wrap(delta[:, 2]))
    i, j = interval_pairs(stamps)
    rpe = relative_motion(estimate, i, j) - relative_motion(reference, i, j)
    metrics = dict(
        matched=len(error),
        labels=len(error),
        ate_rmse_m=rmse(error),
        median_m=float(np.median(error)),
        p95_m=float(np.percentile(error, 95)),
        max_m=float(error.max()),
        end_m=float(error[-1]),
        yaw_rmse_deg=rmse(heading),
        peak_s=float((stamps[error.argmax()] - stamps[0]) * 1e-9),
        rpe_pairs=len(i),
        rpe_rmse_m=rmse(np.linalg.norm(rpe[:, :2], axis=1)) if len(i) else None,
        rpe_yaw_deg=rmse(np.degrees(wrap(rpe[:, 2]))) if len(i) else None,
    )
    return metrics, error, heading
