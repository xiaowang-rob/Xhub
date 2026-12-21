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

read=usb.core.Device.read
stall=0
count=0
actual=0
def delayed(dev,*args,**kwargs):
    global count,actual
    if dev.idVendor==0x1209 and dev.idProduct==1:
        count+=1
        if count==500:
            t=clock()
            time.sleep(stall)
            actual=round(1000*(clock()-t),2)
    return read(dev,*args,**kwargs)
usb.core.Device.read=delayed
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision in ('0109','010a')
    original=configure()
    try:
        configure(1000000)
        for pause in (0,20,50,100,150,200):
            win=3000
            stall=pause/1000
            count=0
            if h.link.usb_revision=='010a':
                h.can_rx_stats()
                pre=h.recv()
            h.can_queue()
            base=h.recv()
            assert base.pending==0
            ids=[]
            with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('short_source.py')),'--isolated',str(win)],stdout=subprocess.PIPE,text=True) as proc:
                res=[]
                waiter=threading.Thread(target=lambda:res.append(proc.communicate(timeout=9)[0]))
                waiter.start()
                while True:
                    m=h.recv(.04)
                    if m is not None:
                        assert isinstance(m,CanFrame) and m.arbitration_id==0x321 and m.dlc==8,m
                        ids.append(seq(m.data))
                    elif not waiter.is_alive():break
                waiter.join()
                assert proc.returncode==0
                source=json.loads(res[0])
            h.can_queue()
            end=h.recv()
            if h.link.usb_revision=='010a':
                h.can_rx_stats()
                post=h.recv()
                print('RX counters',post,'buffered delta',post.buffered-pre.buffered,'overrun delta',post.hw_overruns-pre.hw_overruns,flush=True)
            echoes=source['echoes']
            print(json.dumps(dict(pause_ms=pause,actual_ms=actual,target=win,submitted=source['sent'],echo=len(echoes),rx=len(ids),
                fps=round(len(ids)/source['elapsed']),missing=len(set(echoes)-set(ids)),extra=len(set(ids)-set(echoes)),
                no_echo=source['sent']-len(echoes),order=sum(a>b for a,b in zip(ids,ids[1:])),
                duplicates=len(ids)-len(set(ids)),same=ids==echoes,sw_drop=end.rx_dropped-base.rx_dropped,
                host_drop=h.link.drops,invalid=h.link.invalid,backlog_peak=h.link.rx_high_water)),flush=True)
    finally:print('restored',configure(original.can_rate))
