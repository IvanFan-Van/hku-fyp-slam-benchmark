# SLAM Benchmark

Compare SLAM Toolbox and Cartographer on one recording in ROS 2 Humble. The English desktop app includes a public indoor dataset, a quick Gazebo example, imported ROS 2 SQLite recordings and a separate robot recording workflow.

## Offline demo

On the configured Windows PC, open **SLAM Benchmark** on the desktop. In SLAM Studio choose **New benchmark → Quick example → Start benchmark**. For the longer public route choose **IPBLab**. Select **Split** to inspect both final maps and **Peak error** to jump to the largest discrepancy. No robot is required.

For Ubuntu 22.04 with ROS 2 Humble, run from the repository root after installing the dependencies in the package manifests.

```bash
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-up-to slam_benchmark
source install/setup.bash
python3 src/slam_benchmark/desktop.py
```

[Getting started and reproducing a run](src/slam_benchmark/QUICKSTART.md) · [ROS interfaces](src/slam_benchmark/README.md)

## Data flow

```mermaid
flowchart LR
  Sources[IPBLab / Gazebo / robot] --> Bag[(ROS 2 bag)]
  Bag --> Replay[Sensor replay]
  Replay --> Toolbox[SLAM Toolbox]
  Replay --> Cartographer
  Toolbox --> Score[Paired evaluation]
  Cartographer --> Score
  Bag --> Reference[Reference poses]
  Reference --> Score
  Score --> Report[Interactive report]
```

| Responsibility | Implementation in src/slam_benchmark |
|---|---|
| Acquire one recording | ipblab.py, capture.py, simulation.py |
| Coordinate isolated runs and validate inputs | compare, run, audit.py, replay_qos.yaml |
| Match timestamps and score planar motion | comparison.py, scoring.py |
| Display evidence and verify repeats | plots.py, report.py, report.html, verify_repeat.py |
| Control desktop or onboard sessions | desktop.py, studio/, studio_data.py, studio_jobs.py, panel.py, onboard.py |

Run the numerical tests with `python3 -m pytest -q src/slam_benchmark/test_scoring.py` in a sourced workspace. Keep results and recordings local. Each run writes a fresh directory below results/.
