"""Numerical checks independent of a running ROS graph."""

import numpy as np
import pytest
from scoring import evaluate_track, interval_pairs, relative_motion, wrap
from simulation import interpolate


def test_zero_error():
    samples = np.array([[0.0, 0.0, 0.0], [3.0, 4.0, 0.5]])
    metrics, error, yaw = evaluate_track(np.array([0, 10**9]), samples, samples)
    assert not error.any() and not yaw.any()
    assert metrics["ate_rmse_m"] == metrics["rpe_rmse_m"] == 0


def test_known_translation_and_yaw():
    ref = np.zeros((2, 3))
    est = np.array([[0.0, 0.0, 0.0], [3.0, 4.0, np.pi / 2]])
    metrics, error, yaw = evaluate_track(np.array([0, 10**9]), est, ref)
    np.testing.assert_allclose(error, [0, 5])
    np.testing.assert_allclose(yaw, [0, 90])
    assert metrics["ate_rmse_m"] == pytest.approx(5 / np.sqrt(2))
    assert metrics["rpe_rmse_m"] == 5
    assert metrics["rpe_yaw_deg"] == pytest.approx(90)


def test_body_frame_invariance():
    a = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    b = np.array([[4.0, 5.0, np.pi / 2], [4.0, 6.0, np.pi / 2]])
    np.testing.assert_allclose(
        relative_motion(a, [0], [1]), relative_motion(b, [0], [1]), atol=1e-12
    )
    scores, *_ = evaluate_track([0, 10**9], a, b)
    assert scores["ate_rmse_m"] > 1
    assert scores["rpe_rmse_m"] < 1e-12


def test_wrap_and_interpolate():
    assert np.degrees(wrap(np.radians(358))) == pytest.approx(-2)
    truth = {0: (0.0, 0.0, 3.1), 10: (2.0, 0.0, -3.1), 200000000: (0.0, 0.0, 0.0)}
    matched = dict(interpolate(truth, [-1, 5, 10, 20, 200000001]))
    assert list(matched) == [5, 10]
    assert abs(matched[5][2]) == pytest.approx(np.pi)
    assert matched[5][0] == 1


def test_missing_intervals_are_not_zero():
    stamps = [10**18, 10**18 + 2000000000]
    scores, *_ = evaluate_track(stamps, np.zeros((2, 3)), np.zeros((2, 3)))
    assert scores["rpe_pairs"] == 0 and scores["rpe_rmse_m"] is None
    assert interval_pairs([0, 1060000000])[0].tolist() == [0]
    assert interval_pairs([0, 1060000001])[0].tolist() == []


@pytest.mark.parametrize("stamps", [[0], [0, 0], [2, 1]])
def test_bad_stamps(stamps):
    with pytest.raises(ValueError):
        evaluate_track(stamps, np.zeros((2, 3)), np.zeros((2, 3)))


def test_nan_rejected():
    with pytest.raises(ValueError):
        evaluate_track([0, 1], np.full((2, 3), np.nan), np.zeros((2, 3)))
