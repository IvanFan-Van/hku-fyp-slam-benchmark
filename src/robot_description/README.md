# robot_description

用于 SLAM 算法测试的履带式差速机器人模型，配合 **ROS 2 Humble + Gazebo Classic 11** 使用。

## 1. 模型概览

| 项目 | 参数 |
|---|---|
| 底盘形式 | 双履带差速（每侧前后两个驱动轮 + 履带外壳，skid-steer） |
| 车体尺寸 | 0.46 × 0.42 × 0.29 m（LiDAR 顶部约 0.39 m） |
| 履带 | 长 0.40 m，宽 0.06 m，轮半径 0.09 m，轮距 0.36 m |
| 质量 | 约 6.9 kg |
| 2D LiDAR | 360°，720 线，10 Hz，0.12–12 m，噪声 σ=0.01 m |
| RGB-D | 640×480，30 Hz，HFOV 60°，0.05–8 m，输出彩色/深度/点云 |
| IMU | 100 Hz，陀螺 σ=2e-4，加速度 σ=1.7e-2 |
| 轮式里程计 | 默认编码器积分（有真实漂移），可切换为 Gazebo 真值 |
| 真值位姿 | `/ground_truth/odom`（`nav_msgs/Odometry`，frame `world`） |

> 履带物理简化说明：履带外壳（stadium 截面）固定于车体、仅作视觉，地面接触由每侧前后两个驱动轮提供。这样可以获得长接触面和稳定的 skid-steer 转向，避免整条履带旋转时多边形碰撞造成的抖动。转向时四轮横向滑移，与真实双履带车辆一致。

## 2. 目录结构

```
~/fyp/                          # colcon 工作区根目录
├── src/
│   └── robot_description/      # ROS 2 包
│       ├── package.xml
│       ├── CMakeLists.txt
│       ├── urdf/
│       │   ├── slam_robot.urdf.xacro   # 顶层入口
│       │   ├── common.xacro            # 惯量宏与材质
│       │   ├── chassis.xacro           # 车体、履带、驱动/里程计/真值插件
│       │   └── sensors.xacro           # LiDAR / RGB-D / IMU
│       ├── worlds/
│       │   ├── empty.world             # 空世界
│       │   └── slam_test.world         # 8m × 8m 房间 + 非对称障碍物
│       ├── launch/
│       │   ├── display.launch.py       # RViz2 查看模型与 TF
│       │   └── spawn_robot.launch.py   # Gazebo + 生成机器人
│       └── rviz/
│           └── robot.rviz
├── build/                      # colcon 生成（git 忽略）
├── install/                    # colcon 生成（git 忽略）
└── log/                        # colcon 生成（git 忽略）
```

## 3. 构建

```bash
cd ~/fyp
colcon build --symlink-install
source install/setup.bash
```

所有 ROS 2 包放在 `src/` 下；`build/`、`install/`、`log/` 由 colcon 生成，已在 `.gitignore` 中忽略。改动 `src/` 中的文件后重新执行 `colcon build --symlink-install` 即可（`--symlink-install` 下多数资源无需重新编译）。

依赖（Ubuntu 22.04 / Humble）：

```bash
sudo apt install ros-humble-gazebo-ros-pkgs ros-humble-xacro \
                 ros-humble-joint-state-publisher ros-humble-joint-state-publisher-gui
```

## 4. 查看模型（不启动 Gazebo）

```bash
ros2 launch robot_description display.launch.py
```

- `gui:=false`：使用 `joint_state_publisher` 替代 GUI 滑块
- `rviz:=false`：只启动 `robot_state_publisher`
- Fixed Frame 为 `base_footprint`；仅查看模型时没有 `odom`，切换到 `odom` 会报 TF 错误

## 5. 在 Gazebo 中生成机器人

```bash
# 默认使用 slam_test.world
ros2 launch robot_description spawn_robot.launch.py

# 空世界 + 同时打开 RViz
ros2 launch robot_description spawn_robot.launch.py \
  world:=$(pwd)/src/robot_description/worlds/empty.world rviz:=true

# 无 Gazebo 图形界面（仅 gzserver）
ros2 launch robot_description spawn_robot.launch.py gui:=false
```

### 参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `model` | `urdf/slam_robot.urdf.xacro` | xacro 文件路径 |
| `world` | `worlds/slam_test.world` | 世界文件 |
| `entity` | `slam_robot` | Gazebo 实体名 |
| `x`, `y`, `z`, `yaw` | `0, 0, 0.02, 0` | 生成位姿（`base_footprint` 为模型原点） |
| `odometry_source` | `0` | `0`=轮式编码器，`1`=Gazebo 真值 |
| `gui` | `true` | Gazebo 客户端 |
| `paused` | `false` | 启动时暂停 |
| `rviz` | `false` | 同时启动 RViz2 |
| `use_sim_time` | `true` | 使用仿真时钟 |

## 6. 话题与 TF

| 话题 | 类型 | frame |
|---|---|---|
| `/scan` | `sensor_msgs/LaserScan` | `lidar_link` |
| `/camera/image_raw` | `sensor_msgs/Image` | `camera_optical_frame` |
| `/camera/camera_info` | `sensor_msgs/CameraInfo` | `camera_optical_frame` |
| `/camera/depth/image_raw` | `sensor_msgs/Image` (32FC1) | `camera_optical_frame` |
| `/camera/depth/camera_info` | `sensor_msgs/CameraInfo` | `camera_optical_frame` |
| `/camera/points` | `sensor_msgs/PointCloud2` (XYZRGB) | `camera_optical_frame` |
| `/imu/data` | `sensor_msgs/Imu` | `imu_link` |
| `/odom` | `nav_msgs/Odometry` | `odom` → `base_footprint` |
| `/ground_truth/odom` | `nav_msgs/Odometry` | `world` → `base_footprint` |
| `/joint_states` | `sensor_msgs/JointState` | — |
| `/cmd_vel` | `geometry_msgs/Twist` | — |

TF 树：

```
odom -> base_footprint -> base_link
                         ├── left_track_link  -> left_front_wheel_link / left_rear_wheel_link
                         ├── right_track_link -> right_front_wheel_link / right_rear_wheel_link
                         ├── lidar_link
                         ├── camera_link -> camera_optical_frame
                         └── imu_link
```

键盘遥控测试：

```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

## 7. 真值轨迹用于 SLAM 评估

`/ground_truth/odom` 由 `libgazebo_ros_p3d.so` 发布，body 为 `base_footprint`，因此 z≈0，可直接与 2D SLAM 轨迹对比：

```bash
ros2 topic echo /ground_truth/odom --once
```

配合 `evo` 时可先录包，再导出轨迹：

```bash
ros2 bag record /odom /ground_truth/odom /scan /tf /tf_static
```

## 8. 常见问题

- **提示找不到 `robot_description` 包**：确认已 `colcon build` 且 `source install/setup.bash`。
- **没有 `/scan`、`/camera/*`**：确认安装了 `ros-humble-gazebo-plugins`，并查看 `gzserver` 终端里的插件加载错误。
- **Gazebo/RViz 无法打开窗口（WSL2）**：确认使用 WSLg（Windows 11）且 `echo $DISPLAY` 非空；否则用 `gui:=false` 只跑 `gzserver`，或通过 X 服务器转发。
- **模型生成后下沉/悬空**：生成 z 使用默认 `0.02` 即可；模型原点为 `base_footprint`（地面投影）。
- **想改传感器位置/参数**：修改 `urdf/sensors.xacro`；底盘尺寸和轮距在 `urdf/chassis.xacro` 顶部集中定义。
