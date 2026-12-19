# ROS 2 Humble 二维 SLAM Benchmark

在 Ubuntu 22.04 的工作区运行。依赖见 package.xml，需安装 slam_toolbox、rosbag2 SQLite 插件及 Python NumPy、Matplotlib。

```bash
cd ~/fyp
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select slam_benchmark
source install/setup.bash
export ROS_DOMAIN_ID=84
ros2 run slam_benchmark run --out results/example
ros2 run slam_benchmark run --algorithm async --bag results/example/bag --labels results/example/labels.csv
```

每次指定新输出目录，省略 --out 会使用 results/时间戳。离线实验使用空闲的 ROS_DOMAIN_ID，避免其他节点同时发布 TF、扫描或时钟。默认 sync 与 async 均使用 slam_toolbox。

## 数据源

- 默认生成 8 秒、10 Hz 的二维合成 rosbag2。激光位于 base_footprint 原点，量程 12 m，测距噪声标准差 5 mm，里程计含比例误差和漂移。真值单独保存。可替换 dataset.py 中的转换逻辑，将其他数据集转换为相同的 bag 和标签格式。
- --bag PATH 使用 ros2 bag play --clock 回放 /scan、/odom、/tf、/tf_static。使用仅包含传感器和里程计 TF 的录包，排除已有 map → odom 变换。需要 odom → base_footprint → 激光坐标系。--rate 默认 1。
- 在与机器人相同的 ROS 域运行 ros2 run slam_benchmark run --live 30，采集约 30 秒。Gazebo 加 --sim-time。请先启动机器人及传感器。程序不会发送运动指令。

## 算法接口

另一个终端中启动自己的算法，每轮重启以清空历史地图。回放时启用 use_sim_time，使用同一个 ROS 域。算法应持续发布地图和带原始扫描时间戳的平面位姿，两者使用同一地图坐标系。

```bash
ros2 run slam_benchmark run --algorithm external --pose /pose --map /map \
  --bag results/example/bag --labels results/example/labels.csv
```

位姿为 geometry_msgs/msg/PoseWithCovarianceStamped，地图为 nav_msgs/msg/OccupancyGrid。其他消息类型需要适配节点。回放结束后额外接收 1.2 秒，保存最后收到的地图，慢速算法可降低 --rate。

## 结果

report.png 展示地图、轨迹和误差，map.cdr 为序列化 OccupancyGrid，trajectory.csv 为估计位姿，metrics.json 保存统计。标签 CSV 与轨迹格式一致，每行 stamp_ns,x_m,y_m,yaw_rad，表头以 # 开头。按整数纳秒精确匹配，要求同一原点和朝向，无后处理对齐。位置 RMSE 和归一化航向差 RMSE 仅统计匹配项，对比时同时检查覆盖率。无标签时仅展示位移和地图统计。已知面积统计所有非未知栅格，不能衡量地图准确性。

## Gazebo 自动评估

在 ~/fyp 下执行，图形界面使用 WSLg。安装依赖后首次构建两个包。

```bash
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-up-to slam_benchmark
source install/setup.bash
ros2 run slam_benchmark gazebo_demo
```

使用 robot_description 的 spawn_robot.launch.py 和默认 slam_test.world，固定原点、零航向出生。请保持本机 ROS 域 91 和 Gazebo 端口 11491 空闲，每次运行一个实例。默认运行 sync，可选 --algorithm async。--headless 关闭 Gazebo 客户端、RViz 和结果窗口，仍需支持 Gazebo 相机渲染的环境。--out 指定新目录，默认写入 results/gazebo-时间戳。

机器人等到首张地图、估计位姿和真值可用后，按仿真时间执行 16.5 秒的直行、转弯、倒车和停车动作。路线仅适用于该场景。RViz 白色占用点取自 /map，橙色为 Gazebo，蓝色为 SLAM。结束后关闭仿真，保留结果窗口。replay.gif 根据各时刻的栅格快照、真值和估计轨迹绘制，机器人符号表示真实位姿。

轮编码器提供 odom TF，Gazebo P3D 的 /ground_truth/odom 单独保存为 ground_truth.csv。假定初始 world 与 map 重合。对每个 /pose 时间戳线性插值位置及展开后的航向，跳过范围外或间隔超过 100 ms 的插值，写入 labels.csv。比较 metrics.json 中 matched 和 poses 判断覆盖率。结果针对这段短路线，不衡量全场景地图精度。

## 同一份 Gazebo 录包对比两种算法

Ubuntu 22.04、ROS 2 Humble，需安装 ros-humble-cartographer-ros 和 ros-humble-slam-toolbox。首次安装或更新后在 ~/fyp 中运行：

```bash
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-up-to slam_benchmark
source install/setup.bash
ros2 run slam_benchmark compare --out results/pair01
```

程序使用本机 ROS 域 92 和 Gazebo 端口 11492，启动 slam_test.world。等待记录器连接各话题后执行自动行驶，结束录制并关闭 Gazebo，再依次用 ROS 域 93、94 回放同一个 SQLite3 rosbag2。请保持这三个域空闲。默认显示 Gazebo 和最终对比图，--headless 关闭窗口。

复用已有 bag，跳过 Gazebo，输出到新目录：

```bash
ros2 run slam_benchmark compare --bag results/pair01/bag --out results/pair02 --headless
ros2 run slam_benchmark run --algorithm cartographer --bag results/pair01/bag
```

- 回放白名单为 /scan、/odom、/tf、/tf_static。/cmd_vel 和 /ground_truth/odom 留在 bag 内。TF 应只包含机器人外参、关节及轮式里程计。使用本程序生成的包，避免回放其他算法的 map TF。
- SLAM Toolbox 同步模式使用轮式 TF，Cartographer 2D 使用 /odom，不启用 IMU，开启在线相关扫描匹配。两者跟踪 base_footprint，地图分辨率 0.05 m。Cartographer 关闭位姿外推以保留原始扫描时间戳。可编辑 planar.lua 调整配置。
- comparison.png 对比最后收到的在线地图和轨迹。图幅固定为 slam_test 场地。comparison.json 保存数据库 SHA-256、覆盖率和误差。errors.csv 逐时间戳记录位置误差，ground_truth.csv 保存原始真值。sync 和 cartographer 子目录含各自轨迹及地图。
- 仅评分同时有 /scan、/pose 和 /tracked_pose 的时间戳。对 Gazebo 真值做相邻插值，最大间隔 100 ms。位置误差为二维欧氏距离，航向差按最短角计算。不做轨迹拟合，也不使用终止节点之后的离线优化结果。输出数量受位姿发布策略和回放调度影响，覆盖率不等同于传感器丢帧率。
- 本场景从世界原点静止出发。若首个位姿时真值已离原点超过 2 cm 或偏航超过 0.02 rad，拒绝生成误导性的对比图，可用 --bag 复用录包并降低 --rate 至 0.5。比较时两种算法始终使用相同速率。
