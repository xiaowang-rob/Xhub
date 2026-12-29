import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "software"), str(root / "software/sdk")]
from xhub_qt import QApplication, Window, Link, clock
from xhub_probe import decode
from xhub_tap import STATUS_FULL
from xhub_version import V


class CanWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        w = self.w = Window()
        self.addCleanup(w.close)
        w.link = Link()
        w.link.online = w.connected = True
        w.link.usb_revision = "010f"
        w.can.enable(True)

    def test_formats_and_ack_snapshot(self):
        w, b = self.w, self.w.can
        b.ident.setText("1")
        for flags in range(4):
            b.frame_type.setCurrentIndex(flags)
            b.payload.setText("8" if flags & 2 else "AA")
            b.send()
            packet = w.link.send.get_nowait()[1]
            cmd, raw = decode(packet)
            self.assertEqual(cmd, 18 if flags else 6)
            if flags:
                self.assertEqual(raw[0], flags)
            b.frame_type.setCurrentIndex(0)
            w.ingest(clock(), 0x86, b"\1")
            self.assertEqual(b.history[-1][2], "00000001" if flags & 1 else "001")
            self.assertEqual(b.history[-1][4], "8" if flags & 2 else "1")
        self.assertEqual(len(b.latest), 4)

    def test_read_only(self):
        w = self.w
        w.link.read_only = True
        w.ingest(clock(), 0x97, bytes.fromhex("03 FF FF FF 1F 08"))
        self.assertEqual(w.can.history[-1][2:5], ("1FFFFFFF", "扩展远程·已入队", "8"))
        self.assertEqual(w.can.tx, 1)
        w.ingest(clock(), 0x98, STATUS_FULL.pack(3, 0, 500000, 115200, 0, 255, 0, 0,
                                                 400, 0x18ff0123, 2, 1, bytes(8), 8, 3))
        self.assertIn("18FF0123  RTR DLC 8", w.queue_info.text())
        self.assertTrue(w.link.send.empty())

    def test_old_firmware_and_timeout(self):
        w = self.w
        w.link.usb_revision = "010e"
        w.can.frame_type.setCurrentIndex(1)
        w.can.send()
        self.assertTrue(w.link.send.empty())
        w.can.frame_type.setCurrentIndex(0)
        w.can.send()
        with patch("gui.main_window.clock", return_value=clock()+2):
            w.poll()
        self.assertIsNone(w.link)
        self.assertFalse(w.can.pending)

    def test_wrong_board(self):
        w = self.w
        w.disconnect()
        w.boot.addItem("test", "uid")
        w.boot.setCurrentIndex(0)
        w.image_sha = V["bin_sha256"]
        with patch("gui.main_window.controller_busy", return_value=False), \
                patch("gui.main_window.QInputDialog.getItem", return_value=("v1.2", True)), \
                patch.object(w, "start_job") as job:
            w.flash("flash")
        job.assert_not_called()
        self.assertIn("不匹配", w.fwinfo.text())
