"""Linux bridge: XHub USBFS <-> dedicated vcan + raw RS485 pseudoterminal."""
import argparse
import os
import socket
import struct
import sys
from pathlib import Path

sdk = str(Path(__file__).resolve().parents[1] / 'sdk')
if sdk not in sys.path:
    sys.path.insert(0, sdk)

from xhub_sdk import XHub, CanFrame, SerialChunk, Ack

CAN = struct.Struct('=IB3x8s')
EFF, RTR, ERR = 1 << 31, 1 << 30, 1 << 29


def pack_can(msg):
    flags = (EFF if msg.extended else 0) | (RTR if msg.remote else 0)
    return CAN.pack(flags | msg.arbitration_id, msg.dlc, msg.data)


def unpack_tx(packet, *, full=False):
    if len(packet) != CAN.size:
        raise ValueError('Not a classic SocketCAN frame')
    ident, dlc, data = CAN.unpack(packet)
    ext, remote = bool(ident & EFF), bool(ident & RTR)
    if ident & ERR or dlc > 8 or (not ext and (ident & ~RTR) > 0x7ff):
        raise ValueError('Invalid classic CAN frame')
    if full:
        return CanFrame(0, ident & 0x1fffffff, b'' if remote else data[:dlc], dlc, ext, remote)
    if ext or remote:
        raise ValueError('Use full=True for extended or remote frames')
    return ident, data[:dlc]


def open_vcan(name):
    import subprocess,json
    socket.if_nametoindex(name)
    result = subprocess.run(['ip','-j','-d','link','show','dev',name],
                            check=True, capture_output=True, text=True)
    meta = json.loads(result.stdout)[0]
    if meta.get('linkinfo',{}).get('info_kind') != 'vcan' or 'UP' not in meta['flags']:
        raise RuntimeError('Use a dedicated, active vcan interface')
    bus = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    # Applications see our injections. The single bridge socket must not receive its own.
    bus.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_RECV_OWN_MSGS, 0)
    bus.bind((name,))
    bus.setblocking(False)
    return bus


def run(args):
    import tty, pty, select
    from contextlib import ExitStack
    with ExitStack() as stack:
        bus = None
        master = None
        if args.can:
            lock = stack.enter_context(socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM))
            lock.bind(b'\0xhub.bridge.'+str(socket.if_nametoindex(args.can)).encode())
            bus = stack.enter_context(open_vcan(args.can))
        if args.rs485:
            master, slave = pty.openpty()
            stack.callback(os.close,master)
            stack.callback(os.close,slave)
            tty.setraw(slave)
            os.set_blocking(master,False)
        hub = stack.enter_context(XHub(allow_tx=args.can_tx or args.rs485_tx))
        if bus is not None:
            print('SocketCAN:',args.can, 'TX enabled' if args.can_tx else 'monitor',flush=True)
        if master is not None:
            print('RS485:',os.ttyname(slave),'TX enabled' if args.rs485_tx else 'monitor',flush=True)
        # Consume local traffic even in monitor mode. Never silently retry TX.
        sources = [x for x in (bus,master) if x is not None]
        pending = bytearray()
        rejected = dropped = 0
        try:
            while True:
                event = hub.recv(.002)
                if isinstance(event,CanFrame) and bus is not None:
                    try:
                        bus.send(pack_can(event))
                    except BlockingIOError:
                        dropped += 1
                elif isinstance(event,SerialChunk) and master is not None:
                    if len(pending)+len(event.data)>65536:
                        raise BufferError('RS485 client not reading, stopping bridge')
                    pending.extend(event.data)
                elif isinstance(event,Ack) and not event.queued:
                    rejected += 1
                    print('Board rejected',event.bus,'TX',file=sys.stderr)
                if pending:
                    try:
                        written = os.write(master,pending)
                        del pending[:written]
                    except BlockingIOError:
                        pass
                for source in select.select(sources,[],[],0)[0]:
                    if source is bus:
                        raw = bus.recv(72)
                        if args.can_tx:
                            try:
                                m = unpack_tx(raw, full=True)
                                hub.send_can(m.arbitration_id, m.data, extended=m.extended,
                                             remote=m.remote, dlc=m.dlc)
                            except ValueError as exc:
                                rejected += 1
                                print(exc,file=sys.stderr)
                    else:
                        block = os.read(master,256)
                        if block and args.rs485_tx:
                            hub.write_rs485(block)
        finally:
            print('rejected',rejected,'vcan drops',dropped,'USB event drops',hub.link.drops,
                  'invalid USB frames',hub.link.invalid,file=sys.stderr)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--can',metavar='VCAN')
    ap.add_argument('--rs485',action='store_true')
    ap.add_argument('--can-tx',action='store_true')
    ap.add_argument('--rs485-tx',action='store_true')
    args=ap.parse_args()
    if not sys.platform.startswith('linux'):
        ap.error('Linux only. Use xhub_sdk directly on Windows.')
    if not (args.can or args.rs485) or (args.can_tx and not args.can) or (args.rs485_tx and not args.rs485):
        ap.error('Select --can NAME and/or --rs485 before enabling TX')
    try:run(args)
    except KeyboardInterrupt:pass


if __name__ == '__main__':
    main()
