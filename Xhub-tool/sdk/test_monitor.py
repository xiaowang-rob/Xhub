from unittest import TestCase
from xhub_monitor import Stream, describe
from xhub_probe import frame


class MonitorTests(TestCase):
    def test_stream(self):
        payload = bytes(range(64))
        can = bytes.fromhex('00 21 03 00 00 01 04')
        burst = frame(0x90, payload) + frame(0x91, can)
        for split in range(len(burst)+1):
            stream = Stream()
            events = list(stream.feed(burst[:split])) + list(stream.feed(burst[split:]))
            self.assertEqual(events, [(0x90,payload), (0x91,can)])
            self.assertEqual(stream.buf, b'')
        self.assertEqual(describe(0x91, can), 'CAN RX STD 0x321 DLC=1 04')

    def test_recover(self):
        stream = Stream()
        data = frame(0x85, b'\1')
        self.assertEqual(list(stream.feed(b'garbage'+data[:-1]+b'x'+data)), [(0x85,b'\1')])
        self.assertEqual(stream.invalid, 1)

    def test_remote(self):
        self.assertEqual(describe(0x91, bytes.fromhex('03 67 45 23 01 08')), 'CAN RX EXT 0x1234567 DLC=8 RTR')
        self.assertIn('cmd=', describe(0x91, bytes.fromhex('03 67 45 23 01 09')))
