from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
import xhub_isp as isp

class BootTest(TestCase):
    def setUp(self):
        self.log=Path('fixtures/wchisp-rc2.log.txt').read_text(encoding='utf8')
        self.a=isp.identify(self.log)
        self.log2=self.log.replace('Chip UID: FE','Chip UID: 11')
        self.b=isp.identify(self.log2)
    def test_runtime_not_boot(self):
        with patch.object(isp,'run',return_value='Found 0 USB devices'):
            self.assertEqual(isp.boot_targets(),{})
    def test_distinct(self):
        with patch.object(isp,'run',side_effect=['Found 4 USB devices',self.log,self.log,self.log2,'Chip: OTHER']):
            self.assertEqual(isp.boot_targets(),{self.a:0,self.b:2})
    def test_index(self):
        with patch.object(isp,'digest',return_value='abc'),patch.object(isp,'run',side_effect=['Found 2 USB devices',self.log2,self.log,self.log,self.log]) as call:
            isp.execute(Path('image.bin'),'abc',self.a,'flash')
            call.assert_called_with('-d','1','flash','image.bin')
    def test_unplug(self):
        with patch.object(isp,'digest',return_value='abc'),patch.object(isp,'run',side_effect=['Found 1 USB device',self.log,self.log2]) as call:
            with self.assertRaises(RuntimeError):isp.execute(Path('image.bin'),'abc',self.a,'flash')
            self.assertEqual(call.call_count,3)
    def test_image_changed(self):
        with patch.object(isp,'digest',return_value='changed'),patch.object(isp,'run') as call:
            with self.assertRaises(RuntimeError):isp.execute(Path('image.bin'),'abc',self.a,'flash')
            call.assert_not_called()
