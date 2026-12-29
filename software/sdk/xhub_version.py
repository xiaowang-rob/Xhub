"""USB descriptor and protocol identify a firmware target, not a physical PCB."""
import re
import json
import sys
from pathlib import Path

root=Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[2]
V=json.loads((root/'versions.json').read_text(encoding='utf8'))


BOARDS=(V,V['v12'],*V['previous'])
LEGACY={'0102':V['rc2']['firmware'],'0103':'S1-dev1','0104':'S1-dev2','0105':'S2-dev1','0106':'S2-dev2','0107':'S3-dev1','0108':'S3-dev2','0109':'S4-dev1','010a':'S5-dev1','010b':'S14-dev1','010c':'S17-dev1'}


def family(version):
    match=re.fullmatch(r'(v[0-9]+\.[0-9]+)\.[0-9]+',version)
    if not match:
        raise ValueError('Expected vMAJOR.MINOR.PATCH')
    return match[1]


def compatibility(firmware,tool):
    target=family(firmware)
    if target==family(tool):
        return '版本匹配'
    if family(tool)==family(V['tool']) and target in V['tool_backward_compatible']:
        return '向下兼容'
    return '版本不兼容'


def label(revision,protocol):
    usb=f"USB {revision or '未知'} · 协议 {protocol if protocol is not None else '未知'}"
    if protocol==V['protocol']:
        for board in BOARDS:
            if revision==board['usb_bcdDevice']:
                fw=board['firmware']
                return f"目标硬件 {board['hardware']} · 固件 {fw} · {compatibility(fw,V['tool'])} · {usb}"
        if revision in LEGACY:
            return f"历史固件 {LEGACY[revision]} · 兼容性待确认 · {usb}"
    return f"固件未匹配 · 兼容性未知 · {usb}"


def image_board(digest):
    return next((b["hardware"] for b in BOARDS if b["bin_sha256"] == digest.lower()), None)


def check_named_image(path,digest):
    name=path.name.lower()
    if name=='xhub-v1.0-bridge-rc2.bin' and digest.lower()!=V['rc2']['bin_sha256']:
        raise ValueError('RC2 基线文件哈希不符，已停止。')
    for board in BOARDS:
        if name in (board['image'].lower(),board.get('legacy_image','').lower()):
            if digest.lower()!=board['bin_sha256']:
                raise ValueError(f"{board['hardware']} 固件哈希不符，已停止。")
