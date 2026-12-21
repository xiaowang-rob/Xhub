from xhub_sdk import XHub, periodic_packet, parse_event
from xhub_probe import decode
import struct,unittest
class PeriodicTests(unittest.TestCase):
    def test_layout(self):
        cmd,p=decode(periodic_packet(1,0xdeadbeef,arbitration_id=0x321,period_us=1000,data=b'ab'))
        self.assertEqual((cmd,p),(14,bytes.fromhex('01 efbeadde e803 2103 02 6162')))
        for op in (3,4):
            self.assertEqual(decode(periodic_packet(op,123)),(14,struct.pack('<BI',op,123)))
        self.assertEqual(decode(periodic_packet(0)),(14,b'\0'))
    def test_invalid(self):
        for i,p,d in [(0x800,200,b''),(1,199,b''),(0,60001,b''),(0,1000,bytes(9))]:
            with self.assertRaises(ValueError):
                periodic_packet(2,4,arbitration_id=i,period_us=p,data=d)
        for op,tag in [(0,1),(1,0),(3,-1),(5,1),(4,2**32)]:
            with self.assertRaises(ValueError):periodic_packet(op,tag)
    def test_capabilities(self):
        h=XHub()
        h.link.usb_revision='010c'
        with self.assertRaises(RuntimeError):h.can_periodic(0)
        h.link.usb_revision='010d'
        h.link.online=True
        h.can_periodic(0)
        self.assertEqual(h.link.send.get_nowait(),periodic_packet(0))
        with self.assertRaises(PermissionError):h.can_periodic(3,1)
    def test_reply(self):
        m=parse_event(0,142,struct.pack('<BBH5I',3,0,333,5,9,8,1,3))
        self.assertEqual((m.active,m.pending,m.completed,m.token),(True,True,8,5))
        for p in (bytes(25),bytes(23),bytes(20)+b'\1\0\0\0'):
            with self.assertRaises(ValueError):parse_event(0,142,p)
