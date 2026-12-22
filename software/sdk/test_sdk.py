import unittest,struct
from xhub_sdk import XHub, CanFrame, SerialChunk, Ack, parse_event
from xhub_bridge import pack_can, unpack_tx, CAN, EFF, RTR, ERR
from xhub_probe import frame, decode
from xhub_monitor import Stream


class TestSDK(unittest.TestCase):
    def test_monitor_only(self):
        h=XHub()
        with self.assertRaises(PermissionError):h.send_can(0x100,b'')
        with self.assertRaises(PermissionError):h.write_rs485(b'123')
        self.assertTrue(h.link.send.empty())

    def test_can_roundtrip(self):
        for dlc in range(9):
            for ident in range(0x800):
                data=bytes(range(dlc))
                m=parse_event(1,0x91,struct.pack('<BIB',0,ident,dlc)+data)
                self.assertEqual(unpack_tx(pack_can(m)),(ident,data))

    def test_flags(self):
        msg=parse_event(1,0x91,bytes.fromhex('03 67 45 23 01 08'))
        self.assertEqual(CAN.unpack(pack_can(msg)),(EFF|RTR|0x1234567,8,bytes(8)))
        for flags in (ERR,RTR,EFF,0x800):
            with self.assertRaises(ValueError):unpack_tx(CAN.pack(flags,0,b''))
        with self.assertRaises(ValueError):unpack_tx(bytes(72))

    def test_commands(self):
        h=XHub(allow_tx=True)
        h.link.online=True
        h.send_can(0x321,b'AB')
        h.write_rs485(b'\x00\xff')
        self.assertEqual(decode(h.link.send.get()),(6,bytes.fromhex('21 03 02 41 42')))
        self.assertEqual(decode(h.link.send.get()),(5,b'\x00\xff'))
        for cmd,p in [(0x85,b'\0'),(0x86,b'\1'),(0x90,b'\0\xff')]:
            h.link.events.put((1,cmd,p))
        self.assertEqual(h.recv(0),Ack(1,'rs485',False))
        self.assertEqual(h.recv(0),Ack(1,'can',True))
        self.assertEqual(h.recv(0),SerialChunk(1,b'\0\xff'))
        self.assertIsNone(h.recv(0))
        h.close()
        with self.assertRaises(ConnectionError):h.recv(0)

    def test_bad_events(self):
        for p in (b'',bytes(4),bytes.fromhex('00 01 00 00 00 08'),bytes.fromhex('04 01 00 00 00 00')):
            with self.assertRaises(ValueError):parse_event(0,0x91,p)

    def test_mixed_stream(self):
        stream=Stream()
        wire=(frame(0x90,bytes(range(64)))+frame(0x91,bytes.fromhex('00 21 03 00 00 01 04')))*500
        events=[parse_event(0,c,p) for i in range(0,len(wire),64) for c,p in stream.feed(wire[i:i+64])]
        self.assertEqual(len(events),1000)
        self.assertEqual(events[-1],CanFrame(0,0x321,b'\4',1))
        self.assertEqual(stream.invalid,0)

    def test_quality(self):
        import queue
        h=XHub(allow_tx=True)
        h.link.online=True
        h.link.events=queue.Queue(1)
        h.link._publish(0,0x86,b'\0')
        h.link._publish(0,0x90,b'a')
        self.assertEqual(h.health()['tx_rejected'],1)
        self.assertEqual(h.health()['host_drops'],1)
        with self.assertRaises(ValueError):h.send_can(1,b'',ttl=0)
        h.link.send.put((0,b'expired'))
        h.send_can(1,b'valid',ttl=1)
        out=[]
        def write(p):
            out.append(decode(p))
            h.link.stop.set()
        h.link._tx_loop(write)
        self.assertEqual(out,[(6,b'\1\0\5valid')])
        self.assertEqual(h.health()['tx_expired'],1)

    def test_no_replay(self):
        h=XHub(allow_tx=True)
        h.link.online=True
        h.write_rs485(b'A')
        h.write_rs485(b'B')
        attempts=[]
        def fail(data):
            attempts.append(data)
            raise IOError('disconnected')
        h.link._tx_loop(fail)
        self.assertEqual(len(attempts),1)
        self.assertFalse(h.link.online)
        self.assertEqual(h.link.error,'disconnected')
