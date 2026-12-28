import unittest,tempfile
from tool_core import *
from unittest.mock import patch

class TestTool(unittest.TestCase):
    def test_rate(self):
        r=Rate()
        for i in range(100):r.put(i/100)
        self.assertEqual(r.metrics(.999),(100,10.0))
        self.assertEqual(r.metrics(2),(0,None))
        self.assertEqual(r.total,100)
    @patch("tool_core.ISP", Path(__file__).resolve())
    def test_isp(self):
        with tempfile.TemporaryDirectory(dir='.') as d:
            p=Path(d)/'test.ini'
            f=Path(d)/'test.bin'
            f.write_bytes(b'123')
            ini=Path('fixtures/Xhub-USB.ini').read_text()
            p.write_text(ini)
            self.assertEqual(isp_args(p,f,'verify')[3:5],['-o','verify'])
            for x in (ini.replace('RCT','VCT'),ini.replace('Protect=0','Protect=1'),ini.replace('CFlash=0','CFlash=1')):
                p.write_text(x)
                with self.assertRaises(ValueError):isp_args(p,f,'download')
    def test_fail_exit_zero(self):
        data=Path('fixtures/flash-rc1.log.txt').read_bytes()
        self.assertIn('失败 (5)',isp_outcome(data,0,'download'))
        self.assertIn('未确认',isp_outcome(b'{"Status":"Ready"}',0,'verify'))
