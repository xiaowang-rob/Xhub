"""RC2 exposes a descriptor revision, not a unique firmware build ID."""
import json
import sys
from pathlib import Path

root=Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[2]
V=json.loads((root/'versions.json').read_text(encoding='utf8'))

def label(revision,protocol):
    fw=V['firmware'] if (revision,protocol)==(V['usb_bcdDevice'],V['protocol']) else '未匹配'
    if protocol==1:
        if revision==V['v12']['usb_bcdDevice']:
            fw=V['v12']['firmware']
        fw={'0102':V['rc2']['firmware'],'0103':'S1-dev1','0104':'S1-dev2','0105':'S2-dev1','0106':'S2-dev2','0107':'S3-dev1','0108':'S3-dev2','0109':'S4-dev1','010a':'S5-dev1','010b':'S14-dev1','010c':'S17-dev1','010d':'S20-dev1'}.get(revision,fw)
    return f"USB {revision}   /   协议 {protocol if protocol is not None else '未知'}   /   版本映射 {fw}"

def check_named_image(path,digest):
    if path.name.lower()=='xhub-v1.0-bridge-rc2.bin' and digest.lower()!=V['rc2']['bin_sha256']:
        raise ValueError('RC2 基线文件哈希不符，已停止。')

    if path.name.lower()==V['v12']['image'].lower() and digest.lower()!=V['v12']['bin_sha256']:
        raise ValueError('V1.2 固件哈希不符，已停止。')
    if path.name.lower()==V['image'].lower() and digest.lower()!=V['bin_sha256']:
        raise ValueError('当前固件哈希不符，已停止。')
