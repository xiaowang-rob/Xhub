"""Offline tests for the layered GUI architecture, Fluent theme, pyqtgraph plot, and ros2 shims."""
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT / "software"), str(ROOT / "software" / "sdk"), str(ROOT / "software" / "ros2")):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from PySide6.QtWidgets import QApplication
    HAS_PYSIDE6 = True
except Exception:
    HAS_PYSIDE6 = False


class TestRos2Layout(unittest.TestCase):
    def test_ros2_files_present_and_bridge_importable(self):
        self.assertTrue((ROOT / "software" / "ros2" / "xhub_ros2.py").is_file())
        self.assertTrue((ROOT / "software" / "ros2" / "xhub_bridge.py").is_file())
        import xhub_bridge

        self.assertTrue(callable(getattr(xhub_bridge, "run", None)))
        self.assertTrue(callable(getattr(xhub_bridge, "main", None)))


@unittest.skipUnless(HAS_PYSIDE6, "PySide6 not installed in this Python interpreter")
class TestGuiArchitecture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_service_and_facade_layers(self):
        import xhub_qt
        from gui.main_window import Window
        from gui.services.device_service import DeviceService
        from gui.theme import HAS_FLUENT_WIDGETS
        from gui.widgets.bus_plot import BusRatePlot, HAS_PYQTGRAPH

        self.assertIs(xhub_qt.Window, Window)
        self.assertTrue(HAS_FLUENT_WIDGETS, "Expected PySide6-Fluent-Widgets in GUI environment")
        self.assertTrue(HAS_PYQTGRAPH, "Expected pyqtgraph in GUI environment")

        w = Window()
        try:
            self.assertIsInstance(w.service, DeviceService)
            self.assertIsInstance(w.can.plot_widget, BusRatePlot)
            self.assertIsInstance(w.rs.plot_widget, BusRatePlot)

            # Verify pyqtgraph ring buffer updates via refresh()
            t0 = xhub_qt.clock()
            w.can.record_can(t0, "RX", 0x123, b"\x01\x02", 2, "标准")
            w.can.refresh(t0 + 0.05)
            self.assertGreaterEqual(w.can.plot_widget.sample_count, 1)

            # Verify Fluent theme toggle
            dark_before = w.dark
            w.change_theme()
            self.assertNotEqual(w.dark, dark_before)
            w.change_theme()
            self.assertEqual(w.dark, dark_before)
        finally:
            w.close()


if __name__ == "__main__":
    unittest.main()
