"""Service layer decoupling USB Link I/O, stats polling, and ISP background jobs from UI."""
import queue
import threading
import time

from xhub_link import Link
from xhub_probe import frame

clock = time.perf_counter

CONFIG_REVISIONS = ("0107", "0108", "0109", "010a", "010b", "010c", "010d", "010e", "0120", "0121", "0122")
HIGH_BAUD_REVISIONS = ("010b", "010c", "010d", "010e", "0120", "0121", "0122")
HW_PERIODIC_REVISIONS = ("010d", "010e", "0120", "0121", "0122")
QUEUE_STATS_REVISIONS = ("0109", "010a", "010b", "010c", "010d", "010e", "0120", "0121", "0122")
RX_STATS_REVISIONS = ("010a", "010b", "010c", "010d", "010e", "0120", "0121", "0122")


class DeviceService:
    """Owns the single USB Link worker thread and background ISP jobs."""

    def __init__(self, poll_ms: int = 3):
        self.poll_ms = poll_ms
        self.link = None
        self.thread = None
        self.connected = False
        self.supported = False
        self.job = None
        self.results = queue.Queue()

    @property
    def usb_revision(self) -> str:
        return getattr(self.link, "usb_revision", "") or ""

    @property
    def is_online(self) -> bool:
        return bool(self.link and self.link.online and not self.link.stop.is_set())

    @property
    def read_only(self):
        return bool(getattr(self.link, "read_only", False))

    def supports_config(self) -> bool:
        return self.usb_revision in CONFIG_REVISIONS

    def supports_high_baud(self) -> bool:
        return self.usb_revision in HIGH_BAUD_REVISIONS

    def supports_hw_periodic(self) -> bool:
        return self.usb_revision in HW_PERIODIC_REVISIONS

    def connect(self) -> Link:
        self.link = Link(poll_ms=self.poll_ms, allow_monitor=True)
        self.thread = threading.Thread(target=self.link.worker, daemon=True)
        self.thread.start()
        self.connected = False
        return self.link

    def disconnect(self) -> None:
        if self.link is not None:
            self.link.stop.set()
            if self.thread is not None and self.thread.is_alive():
                self.thread.join(0.7)
        self.link = None
        self.thread = None
        self.connected = False
        self.supported = False

    def enqueue(self, packet: bytes, ttl_s: float = 0.5) -> None:
        if self.read_only:
            raise RuntimeError("旁路监测禁止发送")
        if not self.is_online:
            raise RuntimeError("设备未连接")
        self.link.send.put_nowait((clock() + ttl_s, packet))

    def request_version(self) -> None:
        if not self.read_only and self.link is not None:
            self.link.send.put_nowait(frame(2))

    def request_stats(self) -> None:
        if self.read_only or not self.link or self.link.send.full():
            return
        query = frame(7)
        rev = self.usb_revision
        if rev in QUEUE_STATS_REVISIONS:
            query += frame(11)
        if rev in RX_STATS_REVISIONS:
            query += frame(12)
        if rev in ("0121", "0122"):
            query += frame(15)
        self.link.send.put_nowait(query)

    def drain_events(self, on_event, on_error=None, budget_s: float = 0.004, limit: int = 2000) -> int:
        link = self.link
        if not link:
            return 0
        deadline = clock() + budget_s
        count = 0
        for i in range(limit):
            if i and i % 64 == 0 and clock() >= deadline:
                break
            try:
                evt = link.events.get_nowait()
            except queue.Empty:
                break
            count += 1
            try:
                on_event(*evt)
            except ValueError as exc:
                if on_error:
                    on_error(str(exc))
        return count

    def is_disconnected(self) -> bool:
        if not self.link:
            return False
        if self.link.stop.is_set():
            return True
        if self.thread is not None and not self.thread.is_alive():
            return True
        return False

    def start_job(self, op: str, fn) -> None:
        def worker():
            try:
                self.results.put((op, fn(), None))
            except Exception as exc:
                self.results.put((op, None, str(exc)))

        self.job = threading.Thread(target=worker, daemon=True)
        self.job.start()

    def poll_job(self):
        if self.job and not self.results.empty():
            item = self.results.get()
            self.job = None
            return item
        return None
