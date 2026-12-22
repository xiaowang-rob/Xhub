import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
"""Isolated V1.0 + candleLight test fixture. gs_usb 0.3.1, pyusb, libusb-package."""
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

import json
try:
    setup(1000000)
    time.sleep(.1)
    print('READY',flush=True)
    stamps=[]
    while True:
        try:data=bytes(d.read(129,32,timeout=250 if stamps else 3000))
        except usb.core.USBTimeoutError:break
        t=clock()
        echo,i,n=struct.unpack_from('<IIB',data)
        assert i==0x321 and n==8 and echo==0xffffffff
        idx,check=struct.unpack_from('<II',data,12)
        assert idx^check==0xa5a55a5a
        stamps.append((idx,t))
    assert stamps
    print(json.dumps(stamps))
finally:
    u.stop()
    usb.util.dispose_resources(d)
