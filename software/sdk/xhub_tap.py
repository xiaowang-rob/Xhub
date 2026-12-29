"""One controller per user. The tap never opens interface 0 or starts a writer."""
import os
import errno
import struct
import time
import xhub_caps as caps
from contextlib import contextmanager
from pathlib import Path
from xhub_monitor import Stream

STATUS = struct.Struct("<4I4B2H2I8sB")
STATUS_FULL = struct.Struct("<4I4BH3I8sBB")


def unpack_status(payload):
    if len(payload) == STATUS.size:
        return (*STATUS.unpack(payload), 0)
    if len(payload) == STATUS_FULL.size:
        return STATUS_FULL.unpack(payload)
    raise ValueError("监测状态长度异常")


@contextmanager
def control_lease():
    # Keep the inode stable across exits. OS releases the lock even after a crash.
    path = Path.home() / ".cache" / "xhub" / "controller.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            yield False
        else:
            yield True


def controller_busy():
    with control_lease() as acquired:
        return not acquired


@contextmanager
def usb_reader(stop):
    import usb.core
    import usb.util
    if os.name == "nt":
        from libusb_package import find
    else:
        find = usb.core.find
    devices = list(find(find_all=True, idVendor=0x1209, idProduct=1))
    if len(devices) != 1 or f"{devices[0].bcdDevice:04x}" not in caps.MONITOR:
        raise RuntimeError("控制接口已占用，旁路监测需要一台 支持监测的 XHub 设备")
    dev = devices[0]
    claimed = False
    try:
        interface = dev.get_active_configuration()[(1, 0)]
        endpoints = [(e.bEndpointAddress, e.bmAttributes & 3, e.wMaxPacketSize) for e in interface]
        if interface.bInterfaceClass != 255 or endpoints != [(0x82, 2, 64)]:
            raise RuntimeError("监测接口描述符不匹配")
        usb.util.claim_interface(dev, 1)
        claimed = True
        def read():
            try:
                return dev.read(0x82, 64, timeout=80)
            except usb.core.USBTimeoutError:
                return b""
        yield read, f"{dev.bcdDevice:04x}"
    finally:
        if claimed:
            usb.util.release_interface(dev, 1)
        usb.util.dispose_resources(dev)


def monitor(link):
    if os.name == "nt":
        from xhub_pipe import reader
    else:
        reader = usb_reader
    with reader(link.stop) as (receive, revision):
        link.usb_revision = revision
        link.protocol = 1
        stream = Stream()
        first = None
        deadline = time.monotonic() + 3
        check = 0
        while not link.stop.is_set():
            now = time.monotonic()
            if now >= check:
                if not controller_busy():
                    raise RuntimeError("控制端已退出，监测结束。可重新连接进入独立调试。")
                check = now + 0.25
            if now > deadline:
                raise TimeoutError("监测接口无有效状态，已断开")
            data = receive()
            for cmd, p in stream.feed(data):
                stamp = time.perf_counter()
                if cmd == 0x98 and len(p) == (STATUS_FULL if revision in caps.FULL_CAN else STATUS).size:
                    # Discard a stale probe or queued data from a previous reader.
                    if first is None:
                        first = stamp
                    if stamp - first < 0.1:
                        continue
                    link.online = True
                    deadline = time.monotonic() + 2
                if link.online and cmd in (0x90,0x91,0x95,0x96,0x97,0x98):
                    link._publish(stamp, cmd, p)
            link.invalid = stream.invalid
