"""Compatibility shim for software/ros2/xhub_bridge.py."""
from pathlib import Path
import sys

_SOFTWARE = str(Path(__file__).resolve().parents[1])
if _SOFTWARE not in sys.path:
    sys.path.insert(0, _SOFTWARE)

from ros2.xhub_bridge import *  # noqa: F401,F403

if __name__ == "__main__":
    main()  # noqa: F405
