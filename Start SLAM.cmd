@echo off
title SLAM Benchmark
echo Opening SLAM Benchmark. Keep this window open while you test.
wsl.exe -d Ubuntu-22.04 --cd /home/ivan/fyp bash -lc "source /opt/ros/humble/setup.bash && source install/setup.bash && python3 src/slam_benchmark/desktop.py"
if errorlevel 1 (
  echo Could not start. Check that Ubuntu-22.04 and the ROS workspace are installed.
  pause
)
