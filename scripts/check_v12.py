"""Read-only v1.2 USB diagnosis. No configuration writes or bus transmission."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "software" / "sdk"))
from xhub_sdk import XHub, BusConfig, CanQueue, Rs485Diagnostics, TypeCStatus


def diagnose(hub):
    rev = hub.link.usb_revision
    if rev not in ("0120", "0121", "0122", "0123"):
        raise RuntimeError(f"Expected v1.2 firmware, USB revision {rev}")
    print("USB", rev)
    pending = {BusConfig, CanQueue, Rs485Diagnostics}
    hub.configure()  # No arguments means GET.
    hub.can_queue()
    hub.rs485_diagnostics()
    if rev in ("0121", "0122", "0123"):
        hub.typec_status()
        pending.add(TypeCStatus)
    deadline = time.monotonic() + 2
    while pending and time.monotonic() < deadline:
        item = hub.recv(timeout=0.1)
        if type(item) in pending:
            print(item)
            pending.remove(type(item))
            if isinstance(item, TypeCStatus):
                print("Type-C advertisement:", item.advertisement)
            if isinstance(item, BusConfig) and item.status:
                raise RuntimeError("Board rejected configuration readback")
    if pending:
        raise TimeoutError(", ".join(sorted(t.__name__ for t in pending)))
    print(hub.health())


if __name__ == "__main__":
    try:
        with XHub() as hub:
            diagnose(hub)
    except (ConnectionError, RuntimeError, TimeoutError) as exc:
        sys.exit(str(exc))
