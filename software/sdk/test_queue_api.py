import struct,unittest
from unittest.mock import Mock
from xhub_sdk import XHub,CanQueue,Ack,SerialChunk,parse_event
from xhub_probe import frame,can_tx

def snapshot(a=0,c=0,f=0):
    n=(a-c-f)&0xffffffff
    return parse_event(1,139,struct.pack('<5I4B',a,c,0,f,0,n,16,16,min(n,3)))

class QueueTest(unittest.TestCase):
    def setUp(self):
        h=self.h=XHub(allow_tx=True)
        h.link.online=True
        h.link.usb_revision='0109'
    def test_invalid(self):
        with self.assertRaises(ValueError):parse_event(1,139,bytes(24))
        with self.assertRaises(ValueError):parse_event(1,139,bytes(20))
        with self.assertRaises(ValueError):snapshot(17)
    def test_stream(self):
        h=self.h
        ack=Ack(1,'can',True)
        rx=SerialChunk(1,b'xyz')
        h.recv=Mock(side_effect=[snapshot(),ack,rx,ack,snapshot(2,1),ack,snapshot(3,1),snapshot(3,2),snapshot(3,3)])
        events=[]
        q=h.send_can_stream([(1,b'a')]*3,depth=2,on_event=events.append)
        self.assertEqual(events,[rx])
        self.assertEqual(q.completed,3)
        self.assertEqual(h.link.send.get_nowait(),frame(11))
        for n in [2,1,0,0]:
            self.assertEqual(h.link.send.get_nowait()[1],can_tx(1,b'a')*n+frame(11))
    def test_no_replay(self):
        for response in [None,Ack(1,'can',False),snapshot()]:
            self.setUp()
            self.h.recv=Mock(side_effect=[snapshot(),response])
            with self.assertRaises((TimeoutError,RuntimeError)):
                self.h.send_can_stream([(1,b'a')],on_event=print)
            self.assertEqual(self.h.link.send.qsize(),2)
    def test_counter_wrap(self):
        self.h.recv=Mock(side_effect=[snapshot(0xffffffff,0xffffffff),Ack(1,'can',True),snapshot()])
        self.assertEqual(self.h.send_can_stream([(1,b'a')],on_event=print).completed,0)
    def test_busy(self):
        self.h.recv=Mock(return_value=snapshot(1))
        with self.assertRaises(BufferError):self.h.send_can_stream([(1,b'')],on_event=print)
    def test_old(self):
        self.h.link.usb_revision='0108'
        with self.assertRaises(RuntimeError):self.h.can_queue()
