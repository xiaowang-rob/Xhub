import unittest
from xhub_timing import CanPacer

class Pacing(unittest.TestCase):
    def test_absolute(self):
        p=CanPacer(3000,start=219005.1)
        for i in range(100000):
            target=219005.1+i/3000
            self.assertEqual(p.poll(target),target)
            self.assertIsNone(p.poll(target))
        self.assertEqual(p.skipped,0)

    def test_overrun(self):
        p=CanPacer(1000,start=5.)
        self.assertIsNone(p.poll(4.9))
        self.assertEqual(p.poll(5.0043),5.004)
        self.assertEqual(p.skipped,4)
        self.assertIsNone(p.poll(5.0044))
        self.assertEqual(p.due,5.005)

    def test_limit(self):
        p=CanPacer(1000,start=10.,max_lag=1)
        self.assertEqual(p.poll(10.0091),10.008)
        self.assertEqual(p.poll(10.0091),10.009)
        self.assertIsNone(p.poll(10.0091))
        self.assertEqual(p.skipped,8)

    def test_invalid(self):
        for n in [True,0,-1,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):CanPacer(n)
        for n in [False,1.5,-1,17]:
            with self.assertRaises(ValueError):CanPacer(1000,max_lag=n)
        with self.assertRaises(ValueError):CanPacer(1,start=float('nan'))
        with self.assertRaises(ValueError):CanPacer(1).poll(float('nan'))
