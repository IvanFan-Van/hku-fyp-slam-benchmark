# SLAM Benchmark

On this PC, double-click **SLAM Benchmark** on the Windows desktop. You can also double-click **Start SLAM.cmd** in the project folder. Leave the launcher open during the test.

## First test

1. Open **New benchmark**. Choose **Quick example** for a short Gazebo recording or **IPBLab** for the 42 m indoor route. The first IPBLab run downloads 18 MB from the University of Bonn. Allow about six minutes.
2. Enter a run name, keep the default speed and select **Start benchmark**. Watch the stages above the last result. The selected algorithms process the same recording. A completed comparison opens automatically.
3. In **Analysis**, drag the timeline or click the error chart to inspect a scan. **Peak error** jumps to the largest absolute value across the selected algorithms. The arrows move over the final occupancy grids. **Split** shows all grids at a shared scale. Drag to pan, scroll to zoom and use the fit button to reset the view.
4. Choose **View all metrics** for detailed measurements and **Input audit** for message counts and fingerprints. For runs with reference poses, **Full report** includes **Print / Save PDF**. **Export** downloads individual files through the browser.
5. In **Run history**, star a result, filter by reference availability or select two runs and choose **Compare runs**. The dialog checks recording hashes when available. Different scan coverage can affect the comparison even if the recordings match. For another trial on the same recording, use **Rerun** and change **Run order**.

SLAM Studio runs on this computer. The desktop shortcut opens a Chrome or Edge app window using the WSL loopback server. Run names are saved with the results. Your browser profile remembers the color theme, starred runs and last opened result. To use a browser manually, run `python3 src/slam_benchmark/desktop.py --serve` from the sourced workspace and open the printed address. Stop that manual server with Ctrl+C when finished.

## Drive one route and compare maps

1. Choose **New benchmark → Gazebo simulation**. Select two to four mappers, click a floor plan and keep **Keyboard · WASD** selected. Alternatively choose **Preset drive**.
2. Start the benchmark. After Gazebo opens, click the Studio recording panel. Hold W or S to move and A or D to turn. Releasing the keys stops motion. The live arrow and trace show Gazebo ground truth. The keyboard controller is only available in this simulation workflow.
3. Select **Finish & compare** before the 15 minute recording limit. Studio saves one bag, closes Gazebo and runs the mappers sequentially. Use **Rerun** to change the algorithm selection without driving again.
4. Inspect **Surface offset** alongside position and heading error. This is the median distance between occupied cell centers and the nearest modeled wall or obstacle surface, including pillars. Only bundled worlds with a matching geometry fingerprint are scored. This measure ignores missing walls. Check the final maps and mapped areas too.

**Scenario library** offers warehouse, office and gallery preset recordings. Studio reuses a saved bag when available and otherwise generates it using Gazebo. **Quick example** uses the original SLAM test room.

## Mapper and dataset choices

SLAM Toolbox and Cartographer receive ROS replay in separate domains. ICP Mapper uses trimmed nearest-neighbor registration against recent keyframes. Grid Matcher uses coarse-to-fine search over a local likelihood field. These two project baselines process the bag directly, interpolate an odometry prior and assume a planar fixed laser transform. Neither performs global loop closure. Replay speed applies to ROS playback. The audit hashes the streams received by ROS subscribers or read by the offline mappers. Only common scan timestamps are scored. Changing the selection can change that sample set.

**Classic datasets** downloads the [PRBonn 2D SLAM archive](https://github.com/PRBonn/ir-mcl/blob/main/PREPARE_DATA.md) into the local cache. Select Intel Lab, MIT CSAIL or Freiburg 079. Choose the first 150 scans or the complete training split. These sparse scans lack usable timing and independent truth. Studio preserves file order, assigns a 5 Hz timeline, treats the supplied odom field as a motion prior and assumes the laser is at the base origin. The separation plot shows the largest pairwise distance at each shared scan. Use IPBLab or Gazebo for absolute accuracy.

For a command-line comparison from a sourced workspace, use a fresh output folder for each command.

```bash
ros2 run slam_benchmark compare --headless --world office --algorithms sync cartographer icp correlative --out results/office-run
ros2 run slam_benchmark compare --headless --classic fr079 --preview --algorithms sync icp correlative --out results/freiburg-run
```

## Test your robot

Ask the person who set up the robot to check the connection once. You need a ROS 2 robot with a 2D laser, wheel odometry and sensor transforms visible to this Ubuntu installation. A Wi-Fi connection alone does not guarantee discovery through WSL2.

1. Start the sensors and stop other mapping and localization apps.
2. Choose **New benchmark → Manual recording**, enter the recording duration and the ROS domain number from the robot setup. Click **Start recording**. The app listens without sending movement commands.
3. Keep the robot still while connecting. When the countdown begins, drive with your normal controller. For a simple repeatable test, mark the starting point and return to it before time runs out. Stop the robot yourself.
4. If the connection fails, check the ROS topic requirements below. Alternatively, use **New benchmark → Open recording** and select a ROS 2 SQLite recording folder containing metadata.yaml and a .db3 file.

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

## Independent reproduction

Use the public recording without connecting to a robot. In a sourced ROS 2 Humble workspace, use fresh output directories for each test.

```bash
ros2 run slam_benchmark compare --ipblab --out results/first --headless
ros2 run slam_benchmark compare --reverse --bag results/first/bag --out results/second --headless
ros2 run slam_benchmark verify_repeat.py results/first results/second
```

Open **results/first/report.html**. The third section reports the input audit and repeat check. The verifier checks the same database hashes, speed and opposite run order. It recomputes position and heading differences using the published TUM file and compares trajectory, paired-error and Lua file hashes. Two runs can differ because of scheduling or internal optimization. An exact match on one recording is no guarantee for other runs.

[Public IPBLab data and format](https://github.com/PRBonn/ir-mcl/blob/main/PREPARE_DATA.md). The importer uses Test 1 JSON, the supplied laser parameters and the base-to-laser transform. It preserves the time intervals with a two-second offset and rounds all channels once to 100 ns. Wheel and reference poses each use their own starting frame. The source archive remains in the user's cache. No dataset is published with this repository.

## Reading the audit

A dedicated subscriber hashes the ordered serialized /scan and /odom messages for each replay and compares them with the bag. A mismatch stops the comparison. The audit does not prove that every callback was processed inside each mapper. Check the number of shared timestamps and any gaps before interpreting accuracy. The only scored timestamps are original scans with both estimates and a reference, using at most 100 ms between reference samples. Missing estimates are never interpolated.

The report covers online pose estimates and the last received occupancy grid. It does not grade map accuracy. Each mapper uses its own optimization and filtering policy. Results apply to these settings and this recording. For recordings without reference poses, use the PNG and separation CSV instead of accuracy metrics.
