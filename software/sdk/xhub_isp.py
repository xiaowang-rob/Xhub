"""WCH ISP backend for the x64 bundle. No automatic erase/retry after failures."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

DIGEST='4a38fbb0c8f535e0c0aece610dca18e6fcece3891f6d5ac58c8132e025a28d21'
def executable():
    p=(Path(sys.executable).parent/'wchisp.exe' if getattr(sys,'frozen',False)
       else Path(__file__).resolve().parents[1]/'wchisp.exe')
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=DIGEST:
        raise RuntimeError('请将配套的 wchisp.exe 放在上位机同一目录下，工具缺失或哈希不匹配')
    return p

def run(*args):
    exe=executable()
    r=subprocess.run([str(exe),'-u',*args],cwd=exe.parent,stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,
                     timeout=10 if args[-1] in ('info','probe') else None)
    log=r.stdout.decode('utf8','replace')
    if r.returncode or '[ERROR]' in log:
        raise RuntimeError(log[-450:] or 'ISP 工具执行失败')
    return log

def identify(log):
    uid=re.search(r'Chip UID: ([A-Fa-f0-9-]{23})',log)
    if not uid or 'Chip: CH32V307RCT6[0x7117]' not in log or 'CODE-256KB + RAM-64KB' not in log:
        raise RuntimeError('未识别到内存配置为 256K + 64K 的 CH32V307RCT6')
    if 'Code Flash protected: false' not in log:
        raise RuntimeError('芯片保护状态异常，操作已停止')
    return uid.group(1).upper()

def boot_targets():
    """Return validated USB ISP UIDs and current wchisp indices, merging duplicate ports."""
    probe=run('probe')
    count=re.search(r'Found (\d+) USB devices?',probe)
    if not count:
        raise RuntimeError('无法识别 USB ISP 枚举结果')
    devices={}
    for index in range(int(count[1])):
        log=run('-d',str(index),'info')
        if 'Chip: CH32V307RCT6[0x7117]' not in log:
            continue
        uid=identify(log)
        devices.setdefault(uid,index)
    return devices

def inspect_target():
    probe=run('probe')
    count=re.search(r'Found (\d+) USB devices?',probe)
    if not count or int(count[1]) not in (1,2):
        raise RuntimeError('请仅连接一块 XHub，并按住 BOOT 重新上电')
    ids={identify(run('-d',str(i),'info')) for i in range(int(count[1]))}
    if len(ids)!=1:
        raise RuntimeError('多个不同的芯片 UID，已停止')
    return ids.pop()

def digest(path):
    if not path.is_file() or path.suffix.lower() not in ('.hex','.bin') or path.stat().st_size==0:
        raise ValueError('需要 BIN 或 HEX 固件文件')
    if path.suffix.lower()=='.bin' and path.stat().st_size>262144:
        raise ValueError('固件超过 256 KB')
    return hashlib.sha256(path.read_bytes()).hexdigest()

def result(log,op):
    if 'Verify OK' not in log:
        raise RuntimeError('未确认校验通过  '+log[-220:])
    if op=='flash' and 'Device reset' not in log:
        return '校验通过，未确认复位，请检查枚举'
    return '烧录校验通过，已请求复位' if op=='flash' else '固件校验通过'

def execute(path,sha,uid,op):
    if op not in ('flash','verify') or not uid or digest(path)!=sha:
        raise RuntimeError('设备或文件已变更，停止操作')
    index=boot_targets().get(uid)
    if index is None or identify(run('-d',str(index),'info'))!=uid:
        raise RuntimeError('所选 BOOT 设备已离线或变更，请重新扫描')
    if digest(path)!=sha:
        raise RuntimeError('固件文件已变化，请重新选择')
    return result(run('-d',str(index),op,str(path)),op)
