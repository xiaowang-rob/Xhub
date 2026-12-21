import struct, unittest
from xhub_modbus import Decoder, encode
from xhub_sdk import XHub, parse_event
from xhub_config import *
from xhub_probe import decode

class ProtocolTest(unittest.TestCase):
    def test_vectors(self):
        p=bytes.fromhex('01 03 00 00 00 0a')
        self.assertEqual(encode(p),p+b'\xc5\xcd')
        self.assertEqual(encode(p,True),b':01030000000AF2\r\n')

    def test_split_join(self):
        for ascii_mode in (True,False):
            packets=[encode(bytes.fromhex(p),ascii_mode) for p in
                     ('010300000002','010304000000ff','018302','010600000003',
                      '0110000000020400110022','01010101','010200000003','01050000ff00','010f0000000801ff','0104020000')]
            raw=b''.join(packets)
            for n in range(1,len(raw)+1):
                d=Decoder(ascii_mode)
                got=[]
                for i in range(0,len(raw),n):got.extend(d.feed(raw[i:i+n]))
                self.assertEqual([p for p,s in got],packets)
                self.assertTrue(all('✓' in s for _,s in got))
                self.assertIn('255',got[1][1])
                self.assertIn('异常 02',got[2][1])
    def test_recover(self):
        for a in (True,False):
            d=Decoder(a)
            good=encode(bytes.fromhex('0103020001'),a)
            bad=bytearray(good)
            bad[3]^=1
            got=d.feed(bad+good,True)
            self.assertTrue('异常' in got[0][1])
            self.assertEqual(got[-1][0],good)
            self.assertEqual(b''.join(p for p,s in got),bad+good)
    def test_rates(self):
        for n in CAN_RATES:
            self.assertEqual(decode(config_packet('can',n)),(10,struct.pack('<BIB',1,n,0)))
        for n in SERIAL_RATES:
            for i,f in enumerate(FORMATS):
                self.assertEqual(decode(config_packet('rs485',n,f)),(10,struct.pack('<BIB',2,n,i)))
                self.assertEqual(parse_event(0,138,struct.pack('<BIIB',0,500000,n,i)).serial_format,f)
        with self.assertRaises(ValueError):config_packet('can',123)
    def test_monitor(self):
        h=XHub()
        h.link.online=True
        with self.assertRaises(RuntimeError):h.configure()
        h.link.usb_revision='0107'
        h.configure()
        self.assertEqual(decode(h.link.send.get()),(10,b''))
        with self.assertRaises(PermissionError):h.configure('can',250000)
