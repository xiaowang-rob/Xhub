import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
"""Isolated V1.0 + Ucan test fixture. gs_usb 0.3.1, pyusb, libusb-package."""
import os,sys,time,struct
import libusb_package,usb.util,usb.core
from gs_usb.gs_usb import GsUsb
from gs_usb.gs_usb_frame import GsUsbFrame
from xhub_sdk import XHub,CanFrame,Ack,BusConfig
from xhub_probe import frame
from xhub_config import CAN_RATES
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('Only on an isolated fixture')
clock=time.perf_counter
def device(v,p,s):
    ds=list(libusb_package.find(find_all=True,idVendor=v,idProduct=p))
    assert len(ds)==1 and ds[0].serial_number==s
    return ds[0]
usb.util.dispose_resources(device(0x1209,1,os.environ['XHUB_SERIAL']))
def stats():
    h.link.send.put_nowait(frame(7))
    t,c,p=h.link.events.get(timeout=1)
    assert c==135,(c,p)
    return struct.unpack('<III3B',p)
def configure(rate=None):
    if rate:h.configure('can',rate)
    else:h.configure()
    v=h.recv(1)
    assert isinstance(v,BusConfig) and v.status==0 and (not rate or v.can_rate==rate),v
    return v

import threading,queue,statistics,json
def pkt(i):return struct.pack('<II',i,0xa5a55a5a^i)
def seq(b):
    i=int.from_bytes(b[:4],'little')
    assert b==pkt(i),b
    return i

import subprocess
from pathlib import Path
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision in ('0109','010a')
    original=configure()
    try:
        configure(1000000)
        for depth,reads in [(8,1),(8,16),(12,32)]:
            with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('capture.py')),'--isolated',str(reads)],stdout=subprocess.PIPE,text=True) as proc:
                assert proc.stdout.readline().strip()=='READY'
                sent=[]
                h.can_queue()
                base=h.recv()
                start=clock()
                def frames():
                    while clock()-start<6:
                        i=len(sent)
                        sent.append(clock())
                        yield 0x321,pkt(i)
                q=h.send_can_stream(frames(),depth=depth,on_event=print)
                elapsed=clock()-start
                buf=proc.communicate(timeout=5)[0]
                assert not proc.returncode
                got=json.loads(buf)
                ids=[i for i,t in got]
                latency=sorted((t-sent[i])*1000 for i,t in got)
                print(json.dumps(dict(reads=reads,depth=depth,sent=len(sent),completed=q.completed-base.completed,received=len(ids),fps=round(len(ids)/elapsed),rejected=q.rejected-base.rejected,failed=q.failed-base.failed,p99=round(latency[int(len(latency)*.99)],3),exact=ids==list(range(len(sent))),missing=sorted(set(range(len(sent)))-set(ids))[:15])),flush=True)
    finally:
        print('restored',configure(original.can_rate))
