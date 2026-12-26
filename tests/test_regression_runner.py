"""Aggregate SDK unit tests and ISP guard tests under top-level tests/."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDK_DIR = ROOT / "software" / "sdk"
SCRIPTS_DIR = ROOT / "scripts"
for p in (str(SDK_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


class _ChdirSuite(unittest.TestSuite):
    def __init__(self, tests, target_dir: Path):
        super().__init__(tests)
        self._target_dir = str(target_dir)

    def run(self, result, debug=False):
        prev = os.getcwd()
        os.chdir(self._target_dir)
        try:
            return super().run(result, debug=debug)
        finally:
            os.chdir(prev)


def load_tests(loader, standard_tests, pattern):
    sdk_suite = loader.discover(start_dir=str(SDK_DIR), pattern="test_*.py", top_level_dir=str(SDK_DIR))
    isp_suite = loader.discover(
        start_dir=str(SCRIPTS_DIR), pattern="test_isp_guard.py", top_level_dir=str(SCRIPTS_DIR)
    )
    return unittest.TestSuite([_ChdirSuite(sdk_suite, SDK_DIR), isp_suite])


if __name__ == "__main__":
    unittest.main()
