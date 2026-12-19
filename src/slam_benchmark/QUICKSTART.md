# SLAM Benchmark

On this PC, double-click **SLAM Benchmark** on the Windows desktop. You can also double-click **Start SLAM.cmd** in the project folder. Leave the launcher open during the test.

## First test

1. Choose **Try the example** and click **Compare algorithms**.
2. Wait for **Test complete**. Both algorithms process the same drive. The previous report stays on screen until the new one is ready.
3. Click **Enlarge** to inspect the maps. **How to read this** explains the numbers. **Save report** exports a PNG. Find Windows drives under /mnt in the file picker.
4. Choose an earlier test from **Saved runs**. **Reuse recording** lets you run both algorithms on that same data again.

Choose **Run a new simulation** to watch a virtual robot drive. Gazebo closes automatically after recording. The two mapping runs follow, one at a time.

## Test your robot

Ask the person who set up the robot to check the connection once. You need a ROS 2 robot with a 2D laser, wheel odometry and sensor transforms visible to this Ubuntu installation. A Wi-Fi connection alone does not guarantee discovery through WSL2.

1. Start the sensors and stop other mapping and localization apps.
2. Choose **Record my robot**, enter the recording duration and the ROS domain number from the robot setup. Click **Compare algorithms**. The app listens without sending movement commands.
3. Keep the robot still while connecting. When the countdown begins, drive with your normal controller. For a simple repeatable test, mark the starting point and return to it before time runs out. Stop the robot yourself.
4. If the connection fails, check **Connection guide**. Alternatively, use **Open a recording** and select a ROS 2 SQLite recording folder containing metadata.yaml and a .db3 file.

### For the person connecting the robot

Provide /scan (LaserScan), /odom (Odometry), /tf and /tf_static. Use odom → base_footprint → laser, consistent sensor timestamps and no map transform. Domains 92–94 are reserved for the benchmark. Keep the laser and wheel streams active throughout the drive. Live recording captures these four topics only. Imported recordings may also include /ground_truth/odom aligned to the map origin at startup.

## Reading the results

With a reference path, lower position and yaw RMSE indicate closer agreement with the reference for this drive. Only shared scan timestamps count. Output counts depend on the algorithms' publishing strategies.

Without a reference, the report shows estimated distance travelled, distance from start to finish, and separation between the estimates. A smaller start-to-finish distance suggests less drift only if the robot returned to its starting point. Agreement alone cannot establish accuracy. This measures mapping on recorded sensor data, not autonomous driving performance.

## Onboard display

On a configured ROS 2 Humble computer with a graphical session, run `ros2 run slam_benchmark panel.py` after sourcing the workspace and starting the sensors. The panel can also be launched with `python3 src/slam_benchmark/panel.py` from the repository root if the ROS and Python dependencies are available. Neither command starts Gazebo or controls the motors.

1. Mark the start and heading. Choose **Free drive** or **Return to start**. These are instructions for a human driver.
2. Tap **SLAM Toolbox** or **Cartographer**. Wait for the map. The blue line shows the estimated route and the orange arrow shows the current estimated pose.
3. Drive with the robot's controller. Stop the robot yourself, then tap **Finish run**. Each session is limited to one hour.
4. Repeat with the other mapper. Select the two saved drives and tap **Compare drives**. Runs and reports are stored under **SLAM Runs** in your home folder.

The map, estimated route length and separation between estimated start and end positions are shown per drive. Different physical runs do not share timestamps or exact wheel motion. Use one recorded bag for a controlled, same-input comparison. Neither mode estimates absolute accuracy without an independent reference.
