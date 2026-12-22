import unittest
from pathlib import Path
import xhub_version as v

class VersionTests(unittest.TestCase):
    def test_mapping(self):
        self.assertIn(v.V['rc2']['firmware'],v.label('0102',1))
        self.assertIn(v.V['firmware'],v.label('010d',1))
        self.assertIn('S1-dev1',v.label('0103',1))
        self.assertIn('S1-dev2',v.label('0104',1))
        self.assertIn('S2-dev1',v.label('0105',1))
        self.assertIn('S2-dev2',v.label('0106',1))
        for values in [('0106',2),('0104',2),('0100',1),('0102',None),('0102',2)]:
            self.assertIn('未匹配',v.label(*values))

    def test_named_image(self):
        path=Path('XHub-V1.0-bridge-rc2.bin')
        v.check_named_image(path,v.V['rc2']['bin_sha256'])
        with self.assertRaises(ValueError):
            v.check_named_image(path,'0'*64)

        v.check_named_image(Path(v.V['image']),v.V['bin_sha256'])
        with self.assertRaises(ValueError):
            v.check_named_image(Path(v.V['image']),'0'*64)
