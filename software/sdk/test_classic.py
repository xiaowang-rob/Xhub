import struct
import unittest
from unittest.mock import Mock

from xhub_probe import can_tx, decode, frame
from xhub_sdk import Ack, CanFrame, CanQueue, XHub, parse_event, periodic_packet
from xhub_bridge import CAN, EFF, RTR, ERR, pack_can, unpack_tx
from xhub_tap import STATUS, STATUS_FULL, unpack_status
from xhub_version import V, image_board


class ClassicCAN(unittest.TestCase):
    def test_matrix(self):
        for flags in range(4):
            ext, rtr = bool(flags & 1), bool(flags & 2)
            for ident in (0, 1, 0x7ff, 0x800 if ext else 2, 0x1fffffff if ext else 3):
                for n in range(9):
                    data = b"" if rtr else bytes(range(n))
                    args = dict(extended=ext, remote=rtr, dlc=n)
                    payload = struct.pack("<BIB", flags, ident, n) + data
                    msg = parse_event(0, 0x91, payload)
                    self.assertEqual(msg, CanFrame(0, ident, data, n, ext, rtr))
                    self.assertEqual(unpack_tx(pack_can(msg), full=True), msg)
                    cmd, raw = decode(can_tx(ident, data, **args))
                    self.assertEqual(cmd, 0x12 if flags else 6)
                    self.assertEqual(raw, payload if flags else struct.pack("<HB", ident, n) + data)
                    for op in (1, 2):
                        c, p = decode(periodic_packet(op, 9, arbitration_id=ident, data=data,
                                                      period_us=500, **args))
                        self.assertEqual(c, 14)
                        self.assertEqual(p, struct.pack("<BIH", op | (128 if flags else 0), 9, 500) + raw)

    def test_reject_before_send(self):
        h = XHub(allow_tx=True)
        h.link.online = True
        for revision in ["010e", "0122", None, "ffff"]:
            h.link.usb_revision = revision
            for args in [dict(extended=True), dict(remote=True)]:
                with self.assertRaises(ValueError):
                    h.send_can(1, b"", **args)
                with self.assertRaises((RuntimeError, ValueError)):
                    h.can_periodic(1, 1, period_us=200, arbitration_id=0, **args)
        self.assertTrue(h.link.send.empty())

    def test_invalid(self):
        for ident, data, args in [
            (1 << 29, b"", dict(extended=True)), (0x800, b"", {}), (-1, b"", dict(extended=True)),
            (0, b"x", dict(remote=True)), (0, b"", dict(remote=True, dlc=9)), (0, b"", dict(dlc=1)),
            (1, bytes(9), dict(extended=True)), (True, b"", {}), (1, b"", dict(remote="false")),
        ]:
            with self.assertRaises(ValueError):
                can_tx(ident, data, **args)
        for flags, dlc in ((EFF | ERR, 0), (RTR | 0x800, 1), (EFF, 9)):
            with self.assertRaises(ValueError):
                unpack_tx(CAN.pack(flags, dlc, b""), full=True)

    def test_mixed_queue(self):
        for revision in ("010f", "0123"):
            h = XHub(allow_tx=True)
            h.link.online = True
            h.link.usb_revision = revision
            q = lambda n: CanQueue(0, n, n, 0, 0, 0, 0, 16, n, 0)
            h.recv = Mock(side_effect=[q(0), Ack(1, "can", True), Ack(2, "can", True), q(2)])
            h.send_can_stream([(1, b"A"), CanFrame(0, 1, b"", 8, True, True)], on_event=self.fail)
            self.assertEqual(h.link.send.get_nowait(), frame(11))
            expected = can_tx(1, b"A") + can_tx(1, b"", extended=True, remote=True, dlc=8)
            self.assertEqual(h.link.send.get_nowait()[1], expected + frame(11))
            with self.assertRaises(ValueError):
                h.send_can(1, 8)

    def test_snapshot_compatibility(self):
        fields = (1, 2, 500000, 115200, 0, 255, 0, 0, 500, 1, 0, 0, bytes(8), 8)
        self.assertEqual(unpack_status(STATUS.pack(*fields)), (*fields, 0))
        self.assertEqual(unpack_status(STATUS_FULL.pack(*fields, 3)), (*fields, 3))
        with self.assertRaises(ValueError):
            unpack_status(bytes(43))

    def test_board_mapping(self):
        self.assertEqual(image_board(V["bin_sha256"]), "v1.0")
        self.assertEqual(image_board(V["v12"]["bin_sha256"]), "v1.2")
        self.assertIsNone(image_board("0"*64))
