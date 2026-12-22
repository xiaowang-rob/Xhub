import unittest
from xhub_sdk import XHub,CanFrame,SerialChunk,Ack
import struct

class BatchRead(unittest.TestCase):
    def setUp(self):
        self.h=XHub()
        self.h.link.online=True
    def test_order(self):
        for n,(c,p) in enumerate([(0x91,struct.pack('<BIB',0,17,1)+b'a'),(0x86,b'\x01'),(0x90,b'foo')]):
            self.h.link._publish(n,c,p)
        self.assertEqual(self.h.recv_many(2,timeout=0),[CanFrame(0,17,b'a',1),Ack(1,'can',True)])
        self.assertEqual(self.h.recv_many(timeout=0),[SerialChunk(2,b'foo')])
        self.assertEqual(self.h.recv_many(timeout=0),[])
    def test_invalid(self):
        for limit in [0,-1,True,1.5,32769]:
            with self.assertRaises(ValueError):self.h.recv_many(limit)
        for timeout in [-1,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):self.h.recv_many(timeout=timeout)
    def test_offline(self):
        self.h.link.online=False
        with self.assertRaises(ConnectionError):self.h.recv_many(timeout=0)
