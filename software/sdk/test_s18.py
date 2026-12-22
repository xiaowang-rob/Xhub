import unittest
from unittest.mock import Mock
from xhub_sdk import XHub, Ack
from xhub_link import Link
from xhub_probe import frame, rs485_tx

class Batch485(unittest.TestCase):
    def setUp(self):
        self.h = XHub(allow_tx=True)
        self.h.link.online = True
        self.h.link.usb_revision = '010c'

    def test_default(self):
        self.assertIs(type(self.h.link), Link)
        with self.assertRaises(ValueError):
            XHub(transport='other')

    def test_shape(self):
        for size in [1,248,249,250,498,747,800,996]:
            data = bytearray(i%251 for i in range(size))
            expected = [rs485_tx(bytes(data[i:i+249])) for i in range(0,size,249)]
            self.assertEqual(self.h.write_rs485_batch(data,ttl=.1),len(expected))
            data.clear()
            deadline, packet = self.h.link.send.get_nowait()
            self.assertEqual(packet,b''.join(expected))
            self.assertTrue(self.h.link.send.empty())

    def test_reject(self):
        for data in (b'',bytes(997)):
            with self.assertRaises(ValueError):
                self.h.write_rs485_batch(data)
        with self.assertRaises(TypeError):
            self.h.write_rs485_batch(200)
        with self.assertRaises(ValueError):
            self.h.write_rs485_batch(b'a',ttl=0)
        with self.assertRaises(PermissionError):
            XHub().write_rs485_batch(b'a')
        self.h.link.usb_revision='010b'
        with self.assertRaises(RuntimeError):
            self.h.write_rs485_batch(b'a')
        self.assertTrue(self.h.link.send.empty())

    def test_partial_reject_no_retry(self):
        self.h.write_rs485_batch(bytes(400))
        self.h.link.send.get_nowait()
        for i,cmd in enumerate([0x85,0x86,0x85]):
            self.h.link._publish(i,cmd,bytes([i!=2]))
        self.assertEqual(self.h.recv_many(timeout=0),
                         [Ack(0,'rs485',True),Ack(1,'can',True),Ack(2,'rs485',False)])
        self.assertTrue(self.h.link.send.empty())
        self.assertEqual(self.h.health()['tx_rejected'],1)

class AsyncTest(unittest.TestCase):
    def test_callbacks(self):
        try:
            import usb1
        except ImportError:
            self.skipTest('libusb1 optional')
        link = XHub(transport='async').link
        transfers = [Mock() for _ in range(9)]
        for x in transfers:
            x.isSubmitted.return_value = False
            x.getStatus.return_value = usb1.TRANSFER_COMPLETED
            x.getUserData.side_effect = lambda x=x:x.setUserData.call_args.args[0]
        dev=Mock()
        dev.getTransfer.side_effect=transfers
        ctx=Mock()
        def run(_):
            link.online=True
            pkt=frame(5|128,b'\x01')+frame(6|128,b'\x00')
            for idx,part in [(1,pkt[4:]),(0,pkt[:4])]:
                x=transfers[idx]
                x.getActualLength.return_value=len(part)
                x.getBuffer.return_value=part
                x.setBulk.call_args.kwargs['callback'](x)
            link.stop.set()
        ctx.handleEventsTimeout.side_effect=run
        link._tx_loop=lambda write:None
        link.exchange(ctx,dev)
        self.assertEqual([link.events.get_nowait()[1] for _ in range(2)],[133,134])
        self.assertEqual(link.invalid,0)
        self.assertFalse(link.online)
