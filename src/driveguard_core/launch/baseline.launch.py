"""Launch the Windows-host baseline coordinator from a configured ROS workspace.

On WSL, host_python must be the /mnt/c/.../.venv/Scripts/python.exe executable;
remaining paths must be Windows paths understood by that interpreter.
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    names = ("host_python", "repo_root", "profile", "scenario", "output_root")
    arguments = [DeclareLaunchArgument(name) for name in names]
    command = [LaunchConfiguration("host_python"), "-m", "driveguard_core.cli", "run-baseline"]
    for name in names[1:]:
        command.extend(["--" + name.replace("_", "-"), LaunchConfiguration(name)])
    return LaunchDescription([*arguments, ExecuteProcess(cmd=command, output="screen")])
