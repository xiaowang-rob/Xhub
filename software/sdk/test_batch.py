import unittest
from unittest.mock import Mock
from xhub_sdk import XHub,CanQueue,Ack
from xhub_probe import can_tx,frame

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.h=XHub(allow_tx=True)
        self.h.link.online=True
        self.h.link.usb_revision='010a'
    def test_invalid(self):
        for b in (0,-1,9,1.1,True,'2'):
            with self.assertRaises(ValueError):
                self.h.send_can_stream([],batch_size=b,on_event=print)
        self.assertTrue(self.h.link.send.empty())
    def test_paced(self):
        def q(i):
            return CanQueue(0,i,i,0,0,0,0,16,1,0)
        self.h.recv=Mock(side_effect=[q(0),Ack(1,'can',True),q(1),Ack(2,'can',True),q(2)])
        def gen():
            self.assertEqual(self.h.link.send.get_nowait(),frame(11))
            yield 1,b'a'
            self.assertEqual(self.h.link.send.get_nowait()[1],can_tx(1,b'a')+frame(11))
            yield 2,b'b'
        last=self.h.send_can_stream(gen(),depth=4,batch_size=1,on_event=print)
        self.assertEqual(last.completed,2)
        self.assertEqual(self.h.link.send.get_nowait()[1],can_tx(2,b'b')+frame(11))
    def test_bound(self):
        ack=Ack(1,'can',True)
        def q(i):
            return CanQueue(0,i,i,0,0,0,0,16,2,0)
        self.h.recv=Mock(side_effect=[q(0),ack,ack,q(2),ack,q(3)])
        self.h.send_can_stream([(1,b'a')]*3,depth=2,batch_size=8,on_event=print)
        self.assertEqual(self.h.link.send.get_nowait(),frame(11))
        for n in (2,1):
            self.assertEqual(self.h.link.send.get_nowait()[1],can_tx(1,b'a')*n+frame(11))
