"""Start MoveIt's planning service for the Panda arm and run the planner once. No hardware, no physics."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, EmitEvent, RegisterEventHandler
from launch.event_handlers import OnProcessExit
from launch.events import Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    moveit = (
        MoveItConfigsBuilder("moveit_resources_panda")
        .robot_description(file_path="config/panda.urdf.xacro")
        .planning_pipelines(pipelines=["pilz_industrial_motion_planner"])
        .to_moveit_configs()
    )
    move_group = Node(package="moveit_ros_move_group", executable="move_group", parameters=[moveit.to_dict()])
    planner = Node(
        package="sorting_arm",
        executable="planner",
        output="screen",
        parameters=[
            moveit.to_dict(),
            {"jobs": LaunchConfiguration("jobs"), "out": LaunchConfiguration("out")},
        ],
    )
    stop = RegisterEventHandler(OnProcessExit(target_action=planner, on_exit=[EmitEvent(event=Shutdown())]))
    return LaunchDescription(
        [DeclareLaunchArgument("jobs"), DeclareLaunchArgument("out"), move_group, planner, stop]
    )
