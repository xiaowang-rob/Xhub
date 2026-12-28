"""Read the board configuration, then allow a GUI observer for one minute."""
import time
from xhub_sdk import XHub, BusConfig


def main():
    with XHub() as hub:
        hub.configure()
        end = time.monotonic() + 3
        while time.monotonic() < end:
            event = hub.recv(.25)
            if isinstance(event, BusConfig):
                if event.status:
                    raise RuntimeError(f"Configuration query failed: {event.status}")
                print("USB", hub.link.usb_revision, event, flush=True)
                break
        else:
            raise TimeoutError("No configuration response")
        print("Open Xhub-tool for read-only monitoring. Ctrl+C to exit.", flush=True)
        end = time.monotonic() + 60
        while time.monotonic() < end:
            hub.recv(.25)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
