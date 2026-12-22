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
d=device(0x1d50,0x606f,os.environ['XHUB_CANABLE_SERIAL'])
u=GsUsb(d)
assert u.device_capability.fclk_can==48000000 and u.device_capability.feature&8
def setup(rate):
    u.stop()
    d.ctrl_transfer(0x41,0,0,0,struct.pack('<I',0xbeef))
    tq=15 if rate==800000 else 16
    assert 48000000%(rate*tq)==0
    u.set_timing(6,tq-9,2,1,48000000//(rate*tq))
    d.ctrl_transfer(0x41,2,0,0,struct.pack('<II',1,8))
    u.device_flags=8
def read():
    data=bytes(d.read(129,32,timeout=500))
    assert len(data)>=20,data.hex()
    echo,i,n=struct.unpack_from('<IIB',data)
    return echo,i,data[12:12+n]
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
def stress(direction,window,duration,target=0):
    tx=direction=='TX'
    start=clock()
    arrivals=[]
    sent=[]
    acks=[]
    finish=threading.Event()
    errors=[]
    def reader():
        try:
            while not finish.is_set():
                try:data=bytes(d.read(129,32,timeout=40))
                except usb.core.USBTimeoutError:continue
                echo,i,n=struct.unpack_from('<IIB',data)
                assert i==0x321 and n==8 and (echo==0xffffffff)==tx,(echo,i,n)
                arrivals.append((seq(data[12:20]),clock()))
        except Exception as e:errors.append(repr(e))
    thread=threading.Thread(target=reader)
    thread.start()
    try:
        start=clock()
        due=start
        while clock()-start<duration or len(acks)<len(sent):
            while len(sent)-len(acks)<window and clock()-start<duration:
                if target:
                    while clock()<due:time.sleep(0)
                    due=clock()+1/target
                idx=len(sent)
                sent.append(clock())
                if tx:h.send_can(0x321,pkt(idx))
                else:
                    f=GsUsbFrame(0x321,pkt(idx))
                    f.echo_id=idx%window
                    u.send(f)
            if len(acks)==len(sent):break
            m=h.recv(.35)
            if m is None:break
            if tx:
                assert isinstance(m,Ack) and m.bus=='can',m
                acks.append(len(acks) if m.queued else -1)
            else:
                assert isinstance(m,CanFrame) and m.arbitration_id==0x321 and m.dlc==8,m
                acks.append(seq(m.data))
            assert not errors,errors
        elapsed=clock()-start
        time.sleep(.08)
        while (m:=h.recv(.01)) is not None:
            if tx:acks.append(len(acks) if m.queued else -1)
            else:acks.append(seq(m.data))
    finally:
        finish.set()
        thread.join()
    assert not errors,errors
    wire=[i for i,t in arrivals]
    expected=[i for i in acks if i>=0] if tx else wire
    got=wire if tx else acks
    delays=sorted((t-sent[i])*1000 for i,t in arrivals)
    result=dict(target=target,rate=rate,direction=direction,window=window,submitted=len(sent),echo_or_ack=len(acks) if tx else len(wire),
        reject=acks.count(-1),received=len(got),fps=round(len(got)/elapsed),missing=len(set(expected)-set(got)),
        extra=len(set(got)-set(expected)),duplicate=len(got)-len(set(got)),out_of_order=sum(a>b for a,b in zip(got,got[1:])),
        p99_host_to_adapter_ms=round(delays[int(.99*len(delays))],3) if delays else None)
    print(json.dumps(result),flush=True)
    if tx:assert len(acks)==len(sent)
    assert h.link.drops==0 and h.link.invalid==0
with XHub(allow_tx=True) as h:
    original=configure()
    try:
        for rate in [500000,1000000]:
            configure(rate)
            setup(rate)
            time.sleep(.1)
            for w in (1,2,4):
                stress('TX',w,1.25)
            for n in (2500,3500,4000) if rate==500000 else (4500,6000,7500):
                stress('TX',2,1.5,n)
            for w in (1,2,4):
                stress('RX',w,1.25)
            print('stats',stats(),flush=True)
    finally:
        u.stop()
        usb.util.dispose_resources(d)
        if configure().can_rate!=original.can_rate:configure(original.can_rate)
        print('restored',configure(),h.health(),flush=True)
