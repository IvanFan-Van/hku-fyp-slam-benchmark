"""Desktop regression checks without starting ROS nodes or moving a robot."""

import json

import pytest

import studio_data
import studio_jobs


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(studio_data, "RESULTS", tmp_path)
    monkeypatch.setattr(studio_jobs, "RESULTS", tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    bag = folder / "bag"
    bag.mkdir()
    (bag / "metadata.yaml").touch()
    (bag / "recording.db3").touch()
    (folder / "comparison.json").write_text(
        json.dumps(dict(truth_samples=0, common=2, scans=3, coverage=2 / 3, bag=str(bag)))
    )
    return folder


def test_history_skips_partial_results(workspace):
    broken = workspace.parent / "unfinished"
    broken.mkdir()
    (broken / "comparison.json").write_text("{")
    (workspace / "title.txt").write_text("Indoor loop")
    [row] = studio_data.history()
    assert row["title"] == "Indoor loop"
    assert row["replayable"] and not row["reference"]


def test_replay_uses_original_recording(workspace):
    args = studio_jobs.command(
        dict(source="saved", run=workspace.name, reverse=True, rate="0.5"),
        workspace.parent / "second",
    )
    assert args[args.index("--bag") + 1] == str(workspace / "bag")
    assert "--reverse" in args and "--robot" not in args
    assert args[args.index("--rate") + 1] == "0.5"


def test_rejects_missing_bag(workspace):
    with pytest.raises(ValueError, match="metadata"):
        studio_jobs.command(dict(source="bag", folder=str(workspace)), workspace.parent / "second")


def test_run_cannot_escape_results(workspace):
    with pytest.raises(ValueError):
        studio_data.run_folder("../first")
    (workspace.parent / "alias").symlink_to(workspace)
    with pytest.raises(ValueError):
        studio_data.run_folder("alias")


def test_without_reference_returns_separation_in_centimeters(workspace, monkeypatch):
    import report

    monkeypatch.setattr(report, "map_image", lambda path: dict(image="map"))
    for key in ("sync", "cartographer"):
        (workspace / key).mkdir()
        (workspace / key / "trajectory.csv").write_text("1,0,0,0\n1000000001,1,0,0\n")
    (workspace / "separation.csv").write_text("stamp_ns,separation_m\n1,0.15\n1000000001,0.2\n")
    (workspace / "audit.json").write_text('{"verified": true}')
    result = studio_data.load_run(workspace.name)
    assert result["verified"] and not result["reference"]
    assert result["position"] == [[15, 20]]
    assert result["time"] == [0, 1]
    assert len(result["routes"]) == 2 and "heading" not in result
    assert "bag" not in result


@pytest.mark.parametrize("names", [[], ["icp"], ["sync", "sync"], ["sync", "unknown"]])
def test_invalid_selection_is_rejected(workspace, names):
    with pytest.raises(ValueError, match="distinct"):
        studio_jobs.command(dict(source="quick", algorithms=names), workspace.parent / "second")


def test_keyboard_drive_is_bound_to_gazebo(workspace):
    options = dict(
        source="simulation", world="office", drive="keyboard", algorithms=["icp", "correlative"]
    )
    args = studio_jobs.command(options, workspace.parent / "drive")
    assert "--manual" in args and args[args.index("--world") + 1] == "office"
    args = studio_jobs.command(dict(options, source="quick"), workspace.parent / "quick")
    assert "--manual" not in args
    with pytest.raises(ValueError, match="Gazebo"):
        studio_jobs.Jobs().drive(dict(id="unknown", v=1, w=0))


def test_classic_selector(workspace):
    args = studio_jobs.command(dict(source="classic", dataset="fr079"), workspace.parent / "indoor")
    assert "--preview" in args and args[args.index("--classic") + 1] == "fr079"


@pytest.mark.parametrize("kind", ["icp", "correlative"])
def test_matchers_correct_local_translation(kind):
    import numpy as np

    from scan_mapper import build_target, correlate, icp

    points = np.random.default_rng(7).uniform(-2, 2, (140, 2))
    target = build_target([points], kind)
    guess = np.array([0.04, -0.035, 0.008])
    result = (icp if kind == "icp" else correlate)(points, guess, target)
    assert np.linalg.norm(result) < 0.015


def test_three_mapper_unlabelled_report(workspace):
    import numpy as np
    from rclpy.serialization import serialize_message

    from multi_report import publish
    from scan_mapper import occupancy

    names = ["sync", "icp", "correlative"]
    timestamps = [1, 1000000001]
    tracks = [dict(zip(timestamps, [(0.0, 0.0, 0.0), (x, 0.0, 0.0)])) for x in (1.0, 1.1, 0.8)]
    grid = occupancy([(np.zeros(2), np.array([[1, 1], [1, -1]]))])
    for name in names:
        (workspace / name).mkdir()
        (workspace / name / "map.cdr").write_bytes(serialize_message(grid))
    (workspace / "order.json").write_text(json.dumps(names))
    publish(
        workspace,
        workspace / "bag",
        names,
        tracks,
        {},
        timestamps,
        set(timestamps),
        1.0,
        dict(verified=True),
    )
    result = studio_data.load_run(workspace.name)
    assert result["position"] == [[0, 30]]
    assert len(result["maps"]) == 3 and "ate_rmse_m" not in result["icp"]
    assert "No reference" in (workspace / "report.html").read_text()
