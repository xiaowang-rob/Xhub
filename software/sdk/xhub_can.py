"""CAN monitor helpers. Classical CAN only."""
import csv
import queue
import re
import threading
import time
from functools import lru_cache


def _step(crc, last, run, value, width):
    extra=0
    for shift in range(width-1,-1,-1):
        b=(value>>shift)&1
        tap=(crc>>14)^b
        crc=((crc<<1)&0x7fff) ^ (0x4599 if tap else 0)
        run=run+1 if b==last else 1
        last=b
        if run==5:
            last^=1
            run=1
            extra+=1
    return crc,last,run,extra


@lru_cache(maxsize=4096)
def _header(ident,extended,remote,dlc):
    if extended:
        # SOF, base ID, SRR, IDE, extended ID, RTR, r1, r0, DLC
        value=((ident>>18)<<27)|(3<<25)|((ident&0x3ffff)<<7)|(remote<<6)|dlc
        return _step(0,-1,0,value,39)
    return _step(0,-1,0,(ident<<7)|(remote<<6)|dlc,19)


_CRC=[_step(0,-1,0,b,8)[0] for b in range(256)]
_RUN={(last,run):[_step(0,last,run,b,8)[1:] for b in range(256)]
      for last in (0,1) for run in range(1,5)}


def frame_bits(ident,data,dlc,extended=False,remote=False):
    """Wire bits including CRC stuffing and 3-bit intermission, excluding errors."""
    crc,last,run,extra=_header(ident,extended,remote,dlc)
    for b in data:
        last,run,stuff=_RUN[last,run][b]
        extra+=stuff
        crc=((crc<<8)&0x7fff)^_CRC[(crc>>7)^b]
    last,run,stuff=_RUN[last,run][crc>>7]
    extra+=stuff+_step(0,last,run,crc&127,7)[3]
    return (67 if extended else 47)+8*len(data)+extra


def match_filter(text):
    direction=None
    ranges=[]
    words=[]
    for word in text.upper().split():
        if word in ('RX','TX'):
            direction=word
        elif word.startswith('ID:'):
            for field in word[3:].split(','):
                if not re.fullmatch(r'(?:0X)?[0-9A-F]+(?:-(?:0X)?[0-9A-F]+)?',field):
                    raise ValueError('ID 示例  ID:123,200-2FF')
                limits=[int(v,16) for v in field.split('-')]
                if not limits[0]<=limits[-1]<=0x1fffffff:raise ValueError('ID 范围无效')
                ranges.append((limits[0],limits[-1]))
        else:words.append(word)
    needle=' '.join(words)
    def matches(row):
        if direction and row[1]!=direction:return False
        if ranges:
            ident=int(row[2],16)
            if not any(a<=ident<=b for a,b in ranges):return False
        return not needle or needle in ' '.join(row[2:]).upper()
    return matches


class Capture:
    """Write in the background. Stop on overflow rather than silently skip rows."""
    def __init__(self,path):
        self.queue=queue.Queue(32768)
        self.error=''
        self.count=0
        self.start=time.perf_counter()
        self.stop=threading.Event()
        self.file=open(path,'x',encoding='utf-8-sig',newline='')
        self.thread=threading.Thread(target=self._write)
        self.thread.start()

    def push(self,t,row):
        if self.stop.is_set():return
        try:self.queue.put_nowait((t,row))
        except queue.Full:
            self.error='写入队列已满，记录已中断'
            self.stop.set()

    def _write(self):
        try:
            with self.file as f:
                out=csv.writer(f)
                out.writerow(['相对时间 s','方向','ID (HEX)','类型','DLC','数据 (HEX)','周期 ms','Hz','累计'])
                last=time.perf_counter()
                while not self.stop.is_set() or not self.queue.empty():
                    try:t,row=self.queue.get(timeout=.1)
                    except queue.Empty:pass
                    else:
                        out.writerow((f'{t-self.start:.6f}',*row[1:]))
                        self.count+=1
                    if time.perf_counter()-last>=1:
                        f.flush()
                        last=time.perf_counter()
        except (OSError,ValueError,csv.Error) as exc:
            self.error=str(exc)
            self.stop.set()

    def close(self):
        self.stop.set()
        self.thread.join()
