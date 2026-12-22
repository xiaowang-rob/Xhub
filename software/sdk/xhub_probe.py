"""Offline USB frame builder/decoder for Xhub 06a2115. No device access."""
import argparse
from binascii import crc_hqx
from struct import pack, unpack_from


def frame(cmd, payload=b""):
    if len(payload) > 256:
        raise ValueError("payload exceeds 256 bytes")
    body = pack("<BH", cmd, len(payload)) + payload
    return b"\xa5\x5a" + body + pack("<H", crc_hqx(body, 0xffff))


def can_tx(identifier, data):
    if not 0 <= identifier <= 0x7ff or len(data) > 8:
        raise ValueError("expected 11-bit CAN ID and at most eight bytes")
    return frame(6, pack("<HB", identifier, len(data)) + data)


def rs485_tx(data):
    if not data:
        raise ValueError("empty RS485 write")
    return frame(5, data)


def decode(packet):
    if len(packet) < 7 or packet[:2] != b"\xa5\x5a":
        raise ValueError("invalid header")
    cmd, size = unpack_from("<BH", packet, 2)
    if size > 256 or len(packet) != size + 7:
        raise ValueError("expected one complete frame")
    if crc_hqx(packet[2:-2], 0xffff) != unpack_from("<H", packet, len(packet)-2)[0]:
        raise ValueError("CRC mismatch")
    return cmd, packet[5:-2]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="op", required=True)
    for op in ("ping", "can", "rs485", "decode", "stats"):
        parser = subs.add_parser(op)
        if op == "can":
            parser.add_argument("identifier", type=lambda s: int(s, 0))
        if op != "stats":
            parser.add_argument("data", type=bytes.fromhex, help="hex bytes")
    args = cli.parse_args()
    try:
        if args.op == "decode":
            cmd, data = decode(args.data)
            print(f"cmd=0x{cmd:02x} len={len(data)} data={data.hex(' ')}")
            if cmd in (0x85, 0x86) and data in (b"\0", b"\1"):
                print("queued only" if data[0] else "rejected")
            return
        packet = {
            "ping": lambda: frame(1, args.data),
            "stats": lambda: frame(7),
            "can": lambda: can_tx(args.identifier, args.data),
            "rs485": lambda: rs485_tx(args.data),
        }[args.op]()
        print(packet.hex(" "))
    except ValueError as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
