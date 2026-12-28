import unittest
from xhub_probe import frame
from xhub_sdk import XHub, parse_event
import xhub_version


class TypeC(unittest.TestCase):
    def test_table_3(self):
        for raw in range(16):
            s = parse_event(1.0, 0x8f, bytes([raw]))
            self.assertEqual(s.advertisement, ('3 A','1.5 A','default','unattached')[raw & 3])
            self.assertEqual((s.out1, s.out2), (int(bool(raw & 2)), raw & 1))
            self.assertEqual(s.external_enabled, bool(raw & 4))
            self.assertEqual(s.external_fault, bool(raw & 8))
        for bad in (b'', bytes([16]), bytes(2)):
            with self.assertRaises(ValueError):
                parse_event(0, 0x8f, bad)

    def test_query(self):
        h = XHub()
        for rev in ('010d','010e','0120',None):
            h.link.usb_revision = rev
            with self.assertRaises(RuntimeError):
                h.typec_status()
        self.assertTrue(h.link.send.empty())
        h.link.usb_revision = '0121'
        h.typec_status()
        self.assertEqual(h.link.send.get_nowait(), frame(15))
        self.assertIn('v1.2.1', xhub_version.label('0121',1))
