import unittest
from xhub_probe import frame, decode, rs485_tx, can_tx


def firmware_crc(data):
    value = 0xffff
    for b in data:
        value ^= b << 8
        for _ in range(8):
            value = ((value << 1) ^ (0x1021 if value & 0x8000 else 0)) & 0xffff
    return value.to_bytes(2, "little")


class TestProbe(unittest.TestCase):
    def test_crc(self):
        for n in (0, 1, 57, 58, 255, 256):
            data = bytes(range(n))
            packet = frame(1, data)
            self.assertEqual(packet[-2:], firmware_crc(packet[2:-2]))
            self.assertEqual(decode(packet), (1, data))

    def test_can(self):
        self.assertEqual(decode(can_tx(0x321, b"AB")), (6, b"\x21\x03\x02AB"))
        for ident, size in ((0, 0), (0x7ff, 8)):
            self.assertEqual(len(can_tx(ident, bytes(size))), 10 + size)
        for ident, size in ((-1, 1), (2048, 1), (1, 9)):
            with self.assertRaises(ValueError):
                can_tx(ident, bytes(size))

    def test_485(self):
        self.assertEqual(decode(rs485_tx(bytes(256))), (5, bytes(256)))
        for n in (0, 257):
            with self.assertRaises(ValueError):
                rs485_tx(bytes(n))

    def test_corruption(self):
        p = frame(0x85, b"\1")
        for bad in (p[1:], p[:-1], p+p, p[:5]+b"\0"+p[6:]):
            with self.assertRaises(ValueError):
                decode(bad)
