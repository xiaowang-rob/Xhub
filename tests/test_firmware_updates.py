import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "software"), str(root / "software/sdk")]
from gui.services import firmware as fw, updates
from xhub_qt import QApplication, Link, Window
from xhub_version import V


class FirmwareUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.info = copy.deepcopy(V)
        self.blobs = {}
        for b in (self.info, self.info["v12"]):
            hw = b["hardware"]
            b["firmware"] = hw + ".10"
            b["usb_bcdDevice"] = {"v1.0": "0110", "v1.2": "012a"}[hw]
            b["image"] = "Xhub-Firmware-" + b["firmware"] + ".bin"
            data = hw.encode()
            self.blobs[b["image"]] = data
            b["bin_sha256"] = hashlib.sha256(data).hexdigest()
        self.publish()
        mock = patch.object(updates, "fetch", side_effect=self.fetch)
        mock.start()
        self.addCleanup(mock.stop)

    def publish(self):
        self.blobs["versions.json"] = json.dumps(self.info).encode()
        assets = []
        for name, blob in self.blobs.items():
            assets.append(dict(name=name, size=len(blob), state="uploaded",
                               digest="sha256:" + hashlib.sha256(blob).hexdigest(),
                               browser_download_url=f"{updates.RELEASES}/download/{V['tool']}/{name}"))
        self.meta = dict(tag_name=V["tool"], assets=assets, draft=False, prerelease=False)

    def fetch(self, url):
        if url == updates.LATEST:
            return io.BytesIO(json.dumps(self.meta).encode())
        return io.BytesIO(self.blobs[url.rsplit("/", 1)[1]])

    def test_independent_versions(self):
        entries = fw.check()
        self.assertEqual(fw.running("010e", 1, entries), ("v1.0", "v1.0.1"))
        self.assertEqual(fw.running("0122", 1, entries), ("v1.2", "v1.2.2"))
        self.assertIsNone(fw.running("0122", 2, entries))
        self.assertIsNone(fw.running("ffff", 1, entries))
        for hardware, item in entries.items():
            self.assertEqual(fw.running(item.revision, 1, entries), (hardware, item.version))
            self.assertEqual(fw.cache(item, self.path).read_bytes(), hardware.encode())

    def test_metadata(self):
        for change in ({"draft": True}, {"prerelease": True}, {"assets": []}):
            self.publish()
            self.meta.update(change)
            with self.assertRaises(ValueError):
                fw.check()
        for key, value in [("hardware", "v1.2"), ("firmware", "v1.0.0"), ("image", "../wrong.bin"),
                           ("usb_bcdDevice", "0122"), ("bin_sha256", "0"*64), ("mcu", "unknown")]:
            original = self.info[key]
            self.info[key] = value
            self.publish()
            with self.assertRaises(ValueError):
                fw.check()
            self.info[key] = original

    def test_download_integrity(self):
        item = fw.check()["v1.0"]
        path = fw.cache(item, self.path)
        self.blobs[item.asset.name] = b"xxxx"
        with self.assertRaises(ValueError):
            fw.cache(item, self.path)
        self.assertEqual(path.read_bytes(), b"v1.0")
        self.blobs["versions.json"] = b"{}"
        with self.assertRaises(ValueError):
            fw.check()

    def wait(self, ui):
        end = time.monotonic() + 3
        while ui.timer.isActive() and time.monotonic() < end:
            time.sleep(.005)
            ui.poll()
        self.assertFalse(ui.timer.isActive())
        self.assertFalse(ui.error, ui.error)

    def test_runtime_to_boot(self):
        w = Window()
        self.addCleanup(w.close)
        w.link = Link()
        w.link.online = True
        w.link.usb_revision, w.link.protocol = "010e", 1
        ui = w.fw_updates
        ui.root = lambda: self.path
        ui.auto = True
        w.navigate(2)
        self.wait(ui)
        self.assertIn("有更新", ui.status.text())
        self.assertEqual(ui.board.currentText(), "v1.0")
        self.assertFalse(ui.board.isEnabled())
        ui.obtain()
        self.wait(ui)
        self.assertFalse(w.write_flash.isEnabled())
        self.assertFalse(w.image.text())
        w.disconnect()
        w.boot.addItem("test1", "uid1")
        w.boot.addItem("test2", "uid2")
        w.boot.setCurrentIndex(0)
        ui.obtain()
        w.boot.setCurrentIndex(1)
        self.wait(ui)
        self.assertFalse(w.image.text())
        ui.obtain()
        self.wait(ui)
        self.assertTrue(w.write_flash.isEnabled())
        self.assertEqual(w.image_hw, "v1.0")
        self.assertFalse(w.job)
        ui.board.setCurrentText("v1.2")
        self.assertFalse(w.write_flash.isEnabled())
        self.assertFalse(w.image.text())
