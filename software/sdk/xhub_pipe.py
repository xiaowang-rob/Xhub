"""Windows libusb opens both MI handles. Relay EP82 only, on demand."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import logging
from pathlib import Path
import secrets
import threading
import time
import xhub_caps as caps

kernel = c.WinDLL("kernel32", use_last_error=True)
create = kernel.CreateNamedPipeW
create.restype = w.HANDLE
create.argtypes = [w.LPCWSTR] + [w.DWORD]*6 + [w.LPVOID]
path = Path.home() / ".cache" / "xhub" / "tap"
prefix = "\\\\.\\pipe\\XHub-"


def serve(stop, read, revision):
    name = secrets.token_hex(16)
    # PIPE_ACCESS_OUTBOUND, PIPE_REJECT_REMOTE_CLIENTS | PIPE_NOWAIT
    pipe = w.HANDLE(create(prefix+name, 2, 9, 1, 262144, 0, 0, None))
    if pipe.value == w.HANDLE(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        path.write_text(name if revision == "0122" else revision + ":" + name, encoding="ascii")
        sent = w.DWORD()
        while not stop.is_set():
            if not kernel.ConnectNamedPipe(pipe, None) and c.get_last_error() != 535:
                if c.get_last_error() == 232:  # client left before connect
                    kernel.DisconnectNamedPipe(pipe)
                stop.wait(.05)
                continue
            while not stop.is_set():
                data = read()
                if data and (not kernel.WriteFile(pipe, data, len(data), c.byref(sent), None)
                             or sent.value != len(data)):
                    break
            kernel.DisconnectNamedPipe(pipe)
    finally:
        kernel.CloseHandle(pipe)


@contextmanager
def relay(revision, claim, release, read, timeout):
    if revision not in caps.MONITOR:
        yield
        return
    stop = threading.Event()

    def receive():
        try:
            return bytes(read())
        except timeout:
            return None

    def worker():
        try:
            claim()
            try:
                serve(stop, receive, revision)
            finally:
                release()
        except Exception:
            logging.exception("XHub monitor unavailable")

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


@contextmanager
def reader(stop):
    import msvcrt
    deadline = time.monotonic()+1
    while True:
        try:
            name = path.read_text(encoding="ascii")
            # Bare names are the original v1.2.2 relay format.
            revision = "0122"
            if name.partition(":")[0] in caps.MONITOR and ":" in name:
                revision, name = name.split(":", 1)
            if len(name) != 32 or not all(ch in "0123456789abcdef" for ch in name):
                raise OSError("Invalid tap name")
            stream = open(prefix+name, "rb", buffering=0)
            break
        except OSError as exc:
            if stop.wait(.05) or time.monotonic() > deadline:
                raise RuntimeError("监测不可用，请检查 SDK 和固件版本或关闭其他监测窗口") from exc
    with stream:
        handle = w.HANDLE(msvcrt.get_osfhandle(stream.fileno()))
        avail = w.DWORD()

        def read():
            if not kernel.PeekNamedPipe(handle, None, 0, None, c.byref(avail), None):
                raise RuntimeError("控制端已退出，监测结束。可重新连接进入独立调试。")
            if avail.value:
                return stream.read(min(avail.value, 16384))
            stop.wait(.005)
            return b""
        yield read, revision
