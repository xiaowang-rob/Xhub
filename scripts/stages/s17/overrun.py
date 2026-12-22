import os
import sys,random,time,usb.core,usb.util,libusb_package
from ftdi import *
from xhub_config import config_packet,config_reply,frame
from xhub_monitor import Stream
from xhub_sdk import parse_event
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated fixture only')
d,=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert d.serial_number==os.environ['XHUB_SERIAL'] and d.bcdDevice==0x10c
stream=Stream()
def drain():
    events=[]
    end=time.perf_counter()+1
    while time.perf_counter()<end:
        try:b=d.read(129,64,timeout=40)
        except usb.core.USBTimeoutError:break
        events.extend(stream.feed(b))
    assert not stream.invalid
    return events
def ask(data):
    assert d.write(1,data,timeout=500)==len(data)
    (cmd,p),=drain()
    return parse_event(0,cmd,p)
h=connect()
try:
    usb.util.claim_interface(d,0)
    original=ask(config_packet())
    assert original.serial_rate==115200 and original.serial_format=='8N1'
    ft('SetDataCharacteristics',h,8,0,0);ft('SetFlowControl',h,0,0,0)
    ft('SetTimeouts',h,50,1000);ft('SetRts',h);ft('ClrDtr',h)
    try:
        ft('SetBaudRate',h,4000000)
        assert ask(config_packet('rs485',4000000)).serial_rate==4000000
        for size in [32768,512]:
            before=ask(frame(13))
            data=random.Random(17+size).randbytes(size)
            n=U();ft('Write',h,data,size,ref(n));assert n.value==size
            time.sleep(.13)
            packets=drain()
            assert all(cmd==0x90 for cmd,p in packets)
            got=b''.join(p for cmd,p in packets)
            after=ask(frame(13))
            missing=after.overwritten_bytes-before.overwritten_bytes
            print(size,len(got),missing,before,after,flush=True)
            assert size==len(got)+missing
            if size==512:assert got==data and not missing
            else:assert missing>0 and got[-8192:]==data[-8192:] and got[:-8192]==data[:len(got)-8192]
        print('PASS')
    finally:
        drain()
        print('restored',ask(config_packet('rs485',115200)))
finally:
    usb.util.dispose_resources(d)
    ft('SetBaudRate',h,115200);ft('Close',h)
