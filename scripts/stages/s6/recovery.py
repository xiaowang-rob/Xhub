"""Isolated V1.0 + candleLight test fixture. gs_usb 0.3.1, pyusb, libusb-package."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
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
def forward(i,b):
    u.send(GsUsbFrame(i,b))
    m=h.recv(.5)
    echo=read()
    assert echo==(0,i,b),echo
    assert isinstance(m,CanFrame) and (m.arbitration_id,m.extended,m.remote,m.dlc,m.data)==(i&0x1fffffff,bool(i&0x80000000),False,len(b),b),m
def backward(i,b):
    h.send_can(i,b)
    a=h.recv(.5)
    assert isinstance(a,Ack) and a.bus=='can' and a.queued,a
    got=read()
    assert got==(0xffffffff,i,b),got

def snapshot():
    h.can_queue()
    return h.recv(.5)
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision=='010a'
    original=configure()
    try:
        configure(1000000)
        setup(1000000)
        time.sleep(.05)
        forward(0x201,b'initial')
        backward(0x321,b'initial')
        for batch in (1,16):
            before=snapshot()
            assert not before.pending
            u.stop()
            time.sleep(.05)
            start=clock()
            for j in range(batch):
                h.send_can(0x321,struct.pack('<II',0xdeadaaaa,j))
                ack=h.recv(.25)
                assert isinstance(ack,Ack) and ack.queued,ack
            busy=snapshot()
            while clock()-start<.6:
                q=snapshot()
                if not q.pending:break
                time.sleep(.002)
            print('no_ack',batch,'ms',round((clock()-start)*1e3,2),'pending_max_observed',busy.pending,
                  'failed',q.failed-before.failed,'complete',q.completed-before.completed,'pending',q.pending,flush=True)
            setup(1000000)
            time.sleep(.05)
            assert not q.pending and q.failed-before.failed==batch and q.completed==before.completed
            for i in range(200):
                data=struct.pack('<II',batch,i)
                backward(0x321,data)
                forward(0x201,data)
            after=snapshot()
            assert after.completed-q.completed==200 and not after.pending
            print('recovered',batch,'tx=200 rx=200','stats',stats(),flush=True)
    finally:
        u.stop()
        usb.util.dispose_resources(d)
        if configure().can_rate!=original.can_rate:configure(original.can_rate)
        print('restored',configure(),h.health(),flush=True)
