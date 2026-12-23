"""Offline checks only. All calls that could touch an ISP target are replaced."""
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import sys
import unittest
import isp


class GuardTests(unittest.TestCase):
    def check(self,op,answer='',expected=False,hw='1.0'):
        with patch.object(isp.isp,'executable',return_value='mock-wchisp'), patch.object(sys,'argv',['isp.py',op,'--hw',hw]), patch.object(isp.isp,'inspect_target',return_value='SAMPLE') as target, patch.object(isp.isp,'execute',return_value='mock') as action, patch('builtins.input',return_value=answer), redirect_stdout(io.StringIO()):
            if op=='flash' and not expected:
                with self.assertRaises(SystemExit):
                    isp.main()
            else:
                isp.main()
            self.assertEqual(target.called,op!='check')
            self.assertEqual(action.called,expected)
            if expected:
                self.assertEqual(action.call_args.args[-1],op)

    def test_v12(self):
        self.check('check',hw='1.2')
        self.check('flash','FLASH OTHER',hw='1.2')
        self.check('flash','FLASH SAMPLE',True,hw='1.2')

    def test_modes(self):
        self.check('check')
        self.check('identify')
        self.check('verify',expected=True)
        self.check('flash','')
        self.check('flash','FLASH OTHER')
        self.check('flash','FLASH SAMPLE',True)

    def test_wrong_digest(self):
        with patch.object(sys,'argv',['isp.py','flash']), patch.object(isp.isp,'digest',return_value='bad'), patch.object(isp.isp,'inspect_target') as target:
            with self.assertRaises(SystemExit):
                isp.main()
            target.assert_not_called()


if __name__=='__main__':
    unittest.main()
