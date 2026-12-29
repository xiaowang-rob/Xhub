"""XHub USBFS monitor. Default is offline; --live uses optional PyUSB/libusb."""
import argparse
import time
from struct import unpack
from xhub_probe import frame, decode, can_tx, rs485_tx


class Stream:
    def __init__(self):
        self.buf = bytearray()
        self.invalid = 0

    def feed(self, data):
        b = self.buf
        b.extend(data)
        while len(b) >= 2:
            i = b.find(b'\xa5\x5a')
            if i < 0:
                del b[:len(b)-int(b[-1] == 0xa5)]
                break
            del b[:i]
            if len(b) < 5:
                break
            n = int.from_bytes(b[3:5], 'little') + 7
            if n <= 263 and len(b) < n:
                break
            try:
                if n > 263:
                    raise ValueError
                packet = decode(bytes(b[:n]))
            except ValueError:
                self.invalid += 1
                del b[0]
                continue
            del b[:n]
            yield packet


def describe(cmd, p):
    if cmd == 0x90:
        return '485 RX ' + p.hex(' ')
    if cmd == 0x91 and len(p) >= 6:
        flags, ident, dlc = unpack('<BIB', p[:6])
        ext, remote = flags & 1, flags & 2
        if flags <= 3 and ident <= (0x1fffffff if ext else 0x7ff) and dlc <= 8 and len(p) == 6 + (0 if remote else dlc):
            return f"CAN RX {'EXT' if ext else 'STD'} 0x{ident:X} DLC={dlc} " + ('RTR' if remote else p[6:].hex(' '))
    if cmd in (0x85, 0x86) and p in (b'\0', b'\1'):
        return ('485' if cmd == 0x85 else 'CAN') + (' queued only' if p[0] else ' rejected')
    if cmd == 0x87 and len(p) == 15:
        return 'rx=%d crc=%d unknown=%d serial_drop_flag=%d tec=%d rec=%d' % unpack('<IIIBBB', p)
    return f'cmd=0x{cmd:02x} data={p.hex(" ")}'


def run(request, seconds):
    import usb.core
    import usb.util
    devices = [d for d in usb.core.find(find_all=True, idVendor=0x1209, idProduct=1)
               if d.product == 'XHub-Core' and d.manufacturer == 'XHub']
    if len(devices) != 1:
        raise RuntimeError('Expected exactly one XHub-Core USBFS interface')
    dev = devices[0]
    if request and request[2] == 0x12:
        from xhub_caps import require_can
        require_can(f"{dev.bcdDevice:04x}", True, False)
    try:
        interface = dev.get_active_configuration()[(0, 0)]
        endpoints = {e.bEndpointAddress for e in interface if e.bmAttributes & 3 == 2}
        if interface.bInterfaceClass != 255 or endpoints != {1, 129}:
            raise RuntimeError('Unexpected USB interface')
        stream = Stream()
        def receive(end, stop=None):
            while time.monotonic() < end:
                try:
                    data = dev.read(0x81, 64, timeout=100)
                except usb.core.USBTimeoutError:
                    continue
                batch = list(stream.feed(data))
                yield from batch
                if stop in batch:
                    return
        def send(data):
            if dev.write(1, data, timeout=500) != len(data):
                raise RuntimeError('Short write')
        import os
        nonce = os.urandom(8)
        send(frame(1, nonce))
        found = False
        for event in receive(time.monotonic()+2, (0x81, nonce)):
            print(describe(*event))
            if event == (0x81, nonce):
                found = True
        if not found:
            raise RuntimeError('PING failed, no bus write attempted')
        if request:
            send(request)
        count = 0
        for event in receive(time.monotonic()+seconds):
            print(describe(*event), flush=True)
            count += 1
        print(f'frames={count} invalid={stream.invalid} pending_bytes={len(stream.buf)}')
    finally:
        usb.util.dispose_resources(dev)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--live', action='store_true', help='send USB PING, then optional request')
    cli.add_argument('--seconds', type=float, default=5)
    cli.add_argument('--extended', action='store_true')
    cli.add_argument('--rtr', type=int, metavar='DLC')
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--can', nargs=2, metavar=('ID','HEX'))
    mode.add_argument('--rs485', type=bytes.fromhex)
    mode.add_argument('--stats', action='store_true')
    args = cli.parse_args()
    request = None
    if args.can:
        request = can_tx(int(args.can[0], 0), bytes.fromhex(args.can[1]), extended=args.extended,
                         remote=args.rtr is not None, dlc=args.rtr)
    elif args.rs485 is not None:
        request = rs485_tx(args.rs485)
    elif args.stats:
        request = frame(7)
    if args.live:
        run(request, args.seconds)
    else:
        print('Offline preview:', (request or frame(1, b'PING')).hex(' '))
