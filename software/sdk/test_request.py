import unittest
from unittest.mock import Mock
from xhub_sdk import XHub, Ack, CanFrame, SerialChunk
import time

class Requests(unittest.TestCase):
    def setUp(self):
        self.h=XHub(allow_tx=True)
        self.h.link.online=True
        self.extra=[]
        self.ack=Ack(time.perf_counter()+.01,'can',True)
        self.reply=CanFrame(self.ack.timestamp,2,b'42',2)

    def ask(self, events, **kw):
        self.h.recv=Mock(side_effect=events)
        return self.h.request_can(1,b'42',match=lambda m:m.arbitration_id==2 and m.data==b'42',
                                  on_event=self.extra.append,**kw)

    def test_both_orders(self):
        for events in ([self.reply,self.ack],[self.ack,self.reply]):
            self.assertEqual(self.ask(events),self.reply)

    def test_other_events(self):
        other=[CanFrame(0,2,b'42',2),CanFrame(self.ack.timestamp,2,b'41',2),SerialChunk(0,b'a')]
        self.ask([self.ack,*other,self.reply])
        self.assertEqual(self.extra,other)

    def test_timeout_no_retry(self):
        with self.assertRaises(TimeoutError):self.ask([self.ack,None])
        with self.assertRaises(RuntimeError):self.ask([])
        self.assertEqual(self.h.link.send.qsize(),1)

    def test_duplicate(self):
        with self.assertRaises(RuntimeError):self.ask([self.reply,self.reply])

    def test_rejected(self):
        with self.assertRaises(RuntimeError):self.ask([Ack(self.ack.timestamp,'can',False)])

    def test_stale_ack(self):
        with self.assertRaises(RuntimeError):self.ask([Ack(0,'can',True)])

    def test_invalid(self):
        for timeout in [0,-1,True,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):self.ask([],timeout=timeout)
        self.h.allow_tx=False
        with self.assertRaises(PermissionError):self.ask([])
        self.assertTrue(self.h.link.send.empty())
