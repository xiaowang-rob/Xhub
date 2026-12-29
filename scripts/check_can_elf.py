"""Run compiled CAN protocol paths with simulated CH32 peripherals (unicorn + pyelftools)."""
from pathlib import Path
import struct
import sys

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_RISCV, UC_MODE_RISCV32, UC_HOOK_CODE
from unicorn.riscv_const import (UC_RISCV_REG_A0 as A0, UC_RISCV_REG_RA as RA,
                                UC_RISCV_REG_GP as GP, UC_RISCV_REG_SP as SP,
                                UC_RISCV_REG_PC as PC)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "software/sdk"))
from xhub_probe import can_tx, decode, frame
from xhub_sdk import periodic_packet, parse_event

CAN = 0x40006400
BUF = 0x20010000
STOP = 0x3fff0


def run(path):
    uc = Uc(UC_ARCH_RISCV, UC_MODE_RISCV32)
    for base, length in [(0, 0x40000), (0x1ffff000, 0x1000), (0x20000000, 0x20000), (0x40000000, 0x30000),
                         (0xe0000000, 0x10000)]:
        uc.mem_map(base, length)
    with path.open("rb") as f:
        elf = ELFFile(f)
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
                uc.mem_write(seg["p_vaddr"], seg.data())
        sym = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    uc.reg_write(GP, sym["__global_pointer$"])
    replies, tap = [], []
    now = 0

    def stub(u, address, size, name):
        a, b, c = (u.reg_read(A0 + i) for i in range(3))
        if name == "bsp_usb_vendor_send":
            replies.append(decode(bytes(u.mem_read(a, b))))
        if name == "Monitor_Queued":
            tap.append((a, bytes(u.mem_read(b, c))))
        u.reg_write(A0, now if name == "bsp_usb_millis" else 1)
        u.reg_write(PC, u.reg_read(RA))

    for name in ["bsp_usb_vendor_send", "Monitor_Queued", "bsp_usb_millis", "TIM_GetITStatus"]:
        uc.hook_add(UC_HOOK_CODE, stub, name, sym[name], sym[name])
    # Stop at interrupt return. No PFIC or real CAN/USB peripheral is emulated.
    start = sym["TIM3_IRQHandler"]
    end = start + bytes(uc.mem_read(start, 512)).index(bytes.fromhex("73002030"))

    def call(name, *args):
        for i, arg in enumerate(args):
            uc.reg_write(A0+i, arg)
        uc.reg_write(SP, BUF-16)
        uc.reg_write(RA, STOP)
        until = end if name == "TIM3_IRQHandler" else STOP
        try:
            uc.emu_start(sym[name], until, count=50000)
        except Exception:
            print(name, hex(uc.reg_read(PC)))
            raise
        assert uc.reg_read(PC) == until

    def word(address, value):
        uc.mem_write(address, struct.pack("<I", value))

    def send(packet):
        uc.mem_write(BUF, packet)
        call("Protocol_Feed", 0, BUF, len(packet))

    def idle():
        word(CAN+4, 0)
        word(CAN+8, 7 << 26)

    word(sym["configured_baud"], 1000000)
    call("Protocol_Init")
    initial = bytes(uc.mem_read(0x20000000, 65536))
    count = 0
    for ext in (False, True):
        for ident in ([0, 1, 0x7ff, 0x800, 0x18ff0123, 0x1fffffff] if ext else [0, 1, 0x7ff]):
            for rtr in (False, True):
                for dlc in range(9):
                    args = dict(data=b"" if rtr else bytes(range(dlc)), extended=ext, remote=rtr, dlc=dlc)
                    mir = ((ident << 3 | 4) if ext else (ident << 21)) | (rtr << 1) | 1
                    expected = struct.pack("<II8s", mir, dlc, args["data"])
                    uc.mem_write(0x20000000, initial)
                    idle()
                    packet = can_tx(ident, **args)
                    send(packet)
                    assert replies.pop() == (0x86, b"\1")
                    assert tap.pop() == (0x97 if ext or rtr else 0x96, decode(packet)[1])
                    assert uc.mem_read(CAN+0x180, 16) == expected
                    uc.mem_write(0x20000000, initial)
                    idle()
                    send(periodic_packet(1, 55, arbitration_id=ident, period_us=200, **args))
                    assert parse_event(0, *replies.pop()).active
                    idle()
                    call("TIM3_IRQHandler")
                    assert uc.mem_read(CAN+0x1a0, 16) == expected
                    call("CAN1_MonitorSnapshot", BUF)
                    assert struct.unpack("<HIII8sBB", uc.mem_read(BUF, 24)) == (
                        200, ident, 0, 0, args["data"].ljust(8,b"\0"), dlc, ext | rtr << 1)
                    count += 1
    now = 500
    call("CAN1_PeriodicPoll", 1)
    send(periodic_packet(0))
    event = parse_event(0, *replies.pop())
    assert not event.active and event.reason == 1
    uc.mem_write(0x20000000, initial)
    idle()
    for bad in ["", "010000", "040000000000", "010000002000", "020008000000",
                "010000000009", "010000000001", "03000000000800"]:
        send(frame(0x12, bytes.fromhex(bad)))
        assert replies.pop() == (0x86, b"\0") and not tap
    for bad in [b"", b"\x01", b"\0\x08\0", b"\0\0\0X", b"\0\0\x02A"]:
        send(frame(6, bad))
        assert replies.pop() == (0x86, b"\0") and not tap
    send(b"\xa5" + frame(1, b"PING"))
    assert replies.pop() == (0x81, b"PING")
    send(periodic_packet(1, 1, arbitration_id=0, period_us=200))
    assert parse_event(0, *replies.pop()).active
    send(periodic_packet(2, 2, arbitration_id=1, extended=True, period_us=250))
    assert parse_event(0, *replies.pop()).status == 3
    send(periodic_packet(2, 1, arbitration_id=1, extended=True, period_us=250))
    assert parse_event(0, *replies.pop()).status == 0
    call("CAN1_MonitorSnapshot", BUF)
    assert uc.mem_read(BUF+23, 1) == b"\1"
    call("CAN1_PeriodicPoll", 0)
    send(periodic_packet(0))
    assert parse_event(0, *replies.pop()).reason == 3
    idle()
    send(periodic_packet(1, 3, arbitration_id=3, period_us=500))
    assert parse_event(0, *replies.pop()).active
    word(CAN+0x18, 4)
    call("TIM3_IRQHandler")
    send(periodic_packet(0))
    assert parse_event(0, *replies.pop()).reason == 2
    word(CAN+0x18, 0)
    idle()
    packet = can_tx(0x1fffffff, b"abc", extended=True)
    send(packet[:-1]+bytes([packet[-1]^1]))
    assert not replies and not tap
    for n in range(17):
        send(packet)
        assert replies.pop() == (0x86, bytes([n < 16]))
    assert len(tap) == 16
    print(path, count, "single + periodic + snapshot cases, timeout, malformed, CRC and queue full OK")


if __name__ == "__main__":
    for folder in ("build/verified", "build/v1.2/verified"):
        run(ROOT / folder / "Xhub.elf")
