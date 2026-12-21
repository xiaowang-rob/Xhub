"""Optional single-owner PC timing helper. No I/O, retries or stored frames."""
import math
import time


class CanPacer:
    """Absolute perf_counter schedule. poll() returns a slot time or None.

    Call only when ready to submit fresh data. By default skip elapsed slots.
    max_lag is the number of past slots that may still be served, one per
    poll. A positive value permits bursts and is intended for traffic tests.
    This does not cancel frames already submitted or enforce wire timing.
    """

    def __init__(self, hz, *, start=None, max_lag=0):
        if isinstance(hz, bool) or not math.isfinite(hz) or not 0 < hz <= 1e6:
            raise ValueError("Invalid rate")
        if type(max_lag) is not int or not 0 <= max_lag <= 16:
            raise ValueError("Invalid lag")
        self.start = time.perf_counter() if start is None else start
        if not math.isfinite(self.start):
            raise ValueError("Invalid start")
        self.hz = hz
        self.max_lag = max_lag
        self.index = 0
        self.skipped = 0

    @property
    def due(self):
        return self.start + self.index / self.hz

    def poll(self, now=None):
        if now is None:
            now = time.perf_counter()
        if not math.isfinite(now):
            raise ValueError("Invalid time")
        if now < self.due:
            return None
        latest = max(self.index, math.floor((now-self.start)*self.hz))
        if self.start + (latest+1)/self.hz <= now:
            latest += 1
        elif self.start + latest/self.hz > now:
            latest -= 1
        drop = max(0, latest-self.index-self.max_lag)
        self.skipped += drop
        self.index += drop
        scheduled = self.due
        self.index += 1
        return scheduled
