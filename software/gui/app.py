"""Xhub-tool GUI entry point (PySide6 + PySide6-Fluent-Widgets + pyqtgraph)."""
from pathlib import Path
import sys

_SOFTWARE = Path(__file__).resolve().parents[1]
for p in (str(_SOFTWARE), str(_SOFTWARE / "sdk")):
    if p not in sys.path:
        sys.path.insert(0, p)

from PySide6.QtWidgets import QApplication

from gui.main_window import Window
from gui.services.device_service import clock


def main(argv=None) -> int:
    args = sys.argv if argv is None else argv
    app = QApplication(args)
    app.setStyle("Fusion")
    window = Window()
    if "--self-test" in args:
        if sys.platform == "win32":
            import libusb_package
            assert libusb_package.get_libusb1_backend() is not None
        else:
            from usb.backend import libusb1
            assert libusb1.get_backend() is not None
        window.ingest(clock(), 0x91, bytes.fromhex("00 21 03 00 00 01 04"))
        window.ingest(clock(), 0x90, b"1234")
        window.ingest(clock(), 0x91, bytes.fromhex("03 ff ff ff 1f 08"))
        assert window.can.history[-1][2:5] == ("1FFFFFFF", "扩展远程", "8")
        window.poll()
        assert window.can.total == 2 and window.rs.bytes == 4
        window.close()
        return 0
    window.fw_updates.auto = True
    window.show()
    from PySide6.QtCore import QTimer
    QTimer.singleShot(3500, window.updates.automatic)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
