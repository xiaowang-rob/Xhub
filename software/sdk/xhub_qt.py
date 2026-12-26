"""Compatibility facade re-exporting Xhub-tool GUI from software/gui/."""
import csv  # noqa: F401
from pathlib import Path
import queue  # noqa: F401
import struct  # noqa: F401
import sys
import threading  # noqa: F401
import time  # noqa: F401

_SOFTWARE = Path(__file__).resolve().parents[1]
for _p in (str(_SOFTWARE), str(_SOFTWARE / "sdk")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from PySide6.QtCore import Qt, QTimer  # noqa: F401
from PySide6.QtWidgets import (  # noqa: F401
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableView,
    QWidget,
)

from gui.app import main  # noqa: F401
from gui.main_window import Window  # noqa: F401
from gui.pages.bus_page import Bus, Rows  # noqa: F401
from gui.services.device_service import DeviceService, clock  # noqa: F401
from gui.theme import HAS_FLUENT_WIDGETS, apply_theme, btn, combo, icon, label, panel, row  # noqa: F401
from gui.widgets.bus_plot import BusRatePlot, HAS_PYQTGRAPH  # noqa: F401
from xhub_can import Capture, frame_bits, match_filter  # noqa: F401
from xhub_config import CAN_RATES, FORMATS, SERIAL_RATES, config_packet, config_reply  # noqa: F401
import xhub_isp as isp  # noqa: F401
from xhub_link import Link  # noqa: F401
from xhub_modbus import Decoder, describe, encode  # noqa: F401
from xhub_probe import can_tx, frame, rs485_tx  # noqa: F401
from xhub_sdk import parse_event, periodic_packet  # noqa: F401
import xhub_version as version  # noqa: F401

if __name__ == "__main__":
    sys.exit(main())
