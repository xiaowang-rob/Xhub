import hashlib
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "software"))
from gui.services import updates as u


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tag = "v1.2.10"
        self.cancel = threading.Event()

    def package(self, bad=None):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            manifest = {"tool": self.tag}
            for hw, board in (("v1.0", manifest), ("v1.2", manifest.setdefault("v12", {}))):
                image = f"Xhub-Firmware-{hw}.9.bin"
                data = hw.encode()
                board.update(hardware=hw, firmware=hw+".9", image=image,
                             bin_sha256=hashlib.sha256(data).hexdigest())
                z.writestr("firmware/" + image, data if bad != "bin" else b"X")
            z.writestr("versions.json", json.dumps(manifest))
            for name in ("wchisp.exe", f"Xhub-tool-{self.tag}.exe", "快速上手.txt", "SHA256.txt"):
                z.writestr(name, "test")
            if bad == "path":
                z.writestr("../test", "X")
        data = buf.getvalue()
        return u.Release(self.tag, len(data), hashlib.sha256(data).hexdigest()), data

    def test_semver_and_source(self):
        r, _ = self.package()
        a = dict(name=r.name+".zip", digest="sha256:"+r.sha, size=r.size,
                 state="uploaded", browser_download_url=r.url)
        m = dict(tag_name=r.tag, assets=[a], draft=False, prerelease=False)
        self.assertEqual(u.select_release(m, "v1.2.9"), r)
        self.assertIsNone(u.select_release(m, "v1.3.0"))
        self.assertIsNone(u.select_release(m, r.tag))
        for changes in (dict(tag_name="x"), dict(draft=True), dict(prerelease=True),
                        dict(assets=[]), dict(assets=[a,a]), dict(assets=[dict(a, digest=None)]),
                        dict(assets=[dict(a, browser_download_url="https://example.com/x")])):
            with self.assertRaises(ValueError):
                u.select_release({**m, **changes}, "v1.2.9")
        with self.assertRaises(ValueError):
            u.GitHubRedirect().redirect_request(None, None, 302, "", {}, "http://github.com/")

    def install(self, r, data, validate=None):
        with patch.object(u, "fetch", return_value=io.BytesIO(data)):
            return u.install(r, self.root, lambda n: None, self.cancel, validate)

    def test_side_by_side(self):
        r, data = self.package()
        old = self.install(r, data)
        old.write_bytes(b"old")
        new = self.install(r, data)
        self.assertEqual(old.read_bytes(), b"old")
        self.assertEqual(new.read_bytes(), b"test")

    def test_failed_self_test(self):
        def fail(_):
            raise RuntimeError("self-test")
        with self.assertRaises(RuntimeError):
            self.install(*self.package(), validate=fail)
        self.assertFalse(list(self.root.iterdir()))

    def test_fail_closed(self):
        r, data = self.package()
        for rel, buf in [(r, data[:-1]), (r, b"x"+data[1:]), (r, data+b"x"),
                         self.package("bin"), self.package("path")]:
            with self.assertRaises(ValueError):
                self.install(rel, buf)
            self.assertFalse(list(self.root.iterdir()))
        self.cancel.set()
        with self.assertRaises(InterruptedError):
            self.install(r, data)
        self.assertFalse(list(self.root.iterdir()))
