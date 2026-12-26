"""Xhub-tool PySide6 + Fluent-Widgets + pyqtgraph layered GUI package."""
from pathlib import Path
import sys

_SDK = str(Path(__file__).resolve().parents[1] / "sdk")
if _SDK not in sys.path:
    sys.path.insert(0, _SDK)
