from unittest import TestCase
import struct
from xhub_sdk import CanRxStats,parse_event,XHub
from xhub_probe import frame
class CanRxTest(TestCase):
    def test_packet(self):
        q=parse_event(1,140,struct.pack('<IIIHHHH',65540,123,2,300,511,480,0))
        self.assertEqual(q,CanRxStats(1,65540,123,2,300,511,480))
        for data in (b'',bytes(20),struct.pack('<IIIHHHH',0,1,2,512,511,512,0)):
            with self.assertRaises(ValueError):parse_event(1,140,data)
    def test_query(self):
        h=XHub()
        h.link.usb_revision='0109'
        with self.assertRaises(RuntimeError):h.can_rx_stats()
        h.link.usb_revision='010a'
        h.can_rx_stats()
        self.assertEqual(h.link.send.get_nowait(),frame(12))
