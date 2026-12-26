"""Compatibility shim for software/ros2/xhub_ros2.py."""
from pathlib import Path
import sys

_ROS2 = str(Path(__file__).resolve().parents[1] / "ros2")
if _ROS2 not in sys.path:
    sys.path.insert(0, _ROS2)

from xhub_ros2 import *  # noqa: F401,F403

if __name__ == "__main__":
    main()  # noqa: F405
