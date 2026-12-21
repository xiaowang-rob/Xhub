from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
import xhub_isp as isp
class TestISP(TestCase):
    def test_actual_log(self):
        log=Path('fixtures/wchisp-rc2.log.txt').read_text(encoding='utf8')
        self.assertEqual(len(isp.identify(log)),23)
        self.assertIn('校验通过',isp.result(log,'flash'))
        with self.assertRaises(RuntimeError):isp.result('device reset','flash')
        with self.assertRaises(RuntimeError):isp.identify(log.replace('protected: false','protected: true'))
        with patch.object(isp,'run',side_effect=['Found 2 USB devices',log,log]):
            self.assertEqual(isp.inspect_target(),isp.identify(log))
        with patch.object(isp,'run',side_effect=['Found 2 USB devices',log,log.replace('Chip UID: FE','Chip UID: 00')]):
            with self.assertRaises(RuntimeError):isp.inspect_target()
