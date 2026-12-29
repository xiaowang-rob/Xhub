"""Exercise the actual one-way Windows relay without claiming a USB device."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.name == "nt", "Windows named pipe")
class MonitorPipeTests(unittest.TestCase):
    def test_revisions_and_idle(self):
        import xhub_pipe as pipe

        def receive():
            time.sleep(.005)
            return b"test"

        for rev in ("010e", "0122", "010f", "0123"):
            with self.subTest(revision=rev), TemporaryDirectory() as folder:
                state = []
                path = Path(folder) / "tap"
                with patch.object(pipe, "path", path):
                    with pipe.relay(rev, lambda: state.append("open"),
                                    lambda: state.append("close"), receive, TimeoutError):
                        with pipe.reader(threading.Event()) as (read, revision):
                            self.assertEqual(revision, rev)
                            end = time.monotonic() + 1
                            data = b""
                            while not data and time.monotonic() < end:
                                data = read()
                            self.assertTrue(data.startswith(b"test"))
                self.assertEqual(state, ["open", "close"])

    def test_legacy_no_relay(self):
        import xhub_pipe as pipe
        with pipe.relay("010d", self.fail, self.fail, self.fail, TimeoutError):
            pass
