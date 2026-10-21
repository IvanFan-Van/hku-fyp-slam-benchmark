"""Spawn the robot into a Gazebo Classic world."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    Command,
    FindExecutable,
    LaunchConfiguration,
    PathJoinSubstitution,
)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    pkg_share = FindPackageShare("robot_description")
    gazebo_share = FindPackageShare("gazebo_ros")

    model = LaunchConfiguration("model")
    odometry_source = LaunchConfiguration("odometry_source")
    world = LaunchConfiguration("world")
    entity = LaunchConfiguration("entity")
    x = LaunchConfiguration("x")
    y = LaunchConfiguration("y")
    z = LaunchConfiguration("z")
    yaw = LaunchConfiguration("yaw")
    gui = LaunchConfiguration("gui")
    paused = LaunchConfiguration("paused")
    rviz = LaunchConfiguration("rviz")
    use_sim_time = LaunchConfiguration("use_sim_time")
    rviz_config = LaunchConfiguration("rviz_config")

    robot_description = ParameterValue(
        Command(
            [
                FindExecutable(name="xacro"),
                " ",
                model,
                " odometry_source:=",
                odometry_source,
            ]
        ),
        value_type=str,
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "model",
                default_value=PathJoinSubstitution(
                    [pkg_share, "urdf", "slam_robot.urdf.xacro"]
                ),
                description="Path to the robot xacro file.",
            ),
            DeclareLaunchArgument(
                "odometry_source",
                default_value="0",
                description="0 = wheel encoders, 1 = Gazebo world ground truth.",
            ),
            DeclareLaunchArgument(
                "world",
                default_value=PathJoinSubstitution(
                    [pkg_share, "worlds", "slam_test.world"]
                ),
                description="Gazebo world file (.world).",
            ),
            DeclareLaunchArgument(
                "entity",
                default_value="slam_robot",
                description="Name of the spawned Gazebo entity.",
            ),
            DeclareLaunchArgument("x", default_value="0.0", description="Spawn x [m]."),
            DeclareLaunchArgument("y", default_value="0.0", description="Spawn y [m]."),
            DeclareLaunchArgument(
                "z", default_value="0.02", description="Spawn z [m]."
            ),
            DeclareLaunchArgument(
                "yaw", default_value="0.0", description="Spawn yaw [rad]."
            ),
            DeclareLaunchArgument(
                "gui", default_value="true", description="Start the Gazebo client."
            ),
            DeclareLaunchArgument(
                "paused",
                default_value="false",
                description="Start Gazebo paused.",
            ),
            DeclareLaunchArgument(
                "rviz", default_value="false", description="Start RViz2."
            ),
            DeclareLaunchArgument(
                "use_sim_time",
                default_value="true",
                description="Use the simulation clock.",
            ),
            DeclareLaunchArgument(
                "rviz_config",
                default_value=PathJoinSubstitution([pkg_share, "rviz", "gazebo.rviz"]),
                description="RViz2 configuration file.",
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    PathJoinSubstitution([gazebo_share, "launch", "gazebo.launch.py"])
                ),
                launch_arguments={
                    "world": world,
                    "gui": gui,
                    "pause": paused,
                    "verbose": "false",
                }.items(),
            ),
            Node(
                package="robot_state_publisher",
                executable="robot_state_publisher",
                output="screen",
                parameters=[
                    {
                        "robot_description": robot_description,
                        "use_sim_time": use_sim_time,
                    }
                ],
            ),
            Node(
                package="gazebo_ros",
                executable="spawn_entity.py",
                output="screen",
                arguments=[
                    "-topic",
                    "robot_description",
                    "-entity",
                    entity,
                    "-x",
                    x,
                    "-y",
                    y,
                    "-z",
                    z,
                    "-Y",
                    yaw,
                    "-timeout",
                    "60.0",
                ],
            ),
            Node(
                package="rviz2",
                executable="rviz2",
                condition=IfCondition(rviz),
                arguments=["-d", rviz_config],
                parameters=[{"use_sim_time": use_sim_time}],
                output="screen",
            ),
        ]
    )
