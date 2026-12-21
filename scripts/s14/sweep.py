import os
import sys,time,json,random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ftdi import *
import libusb_package,usb.util
sys.path.append(str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_sdk import XHub,SerialChunk,Ack,BusConfig
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated bench only')
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
clock=time.perf_counter
def read():
    n=U()
    ft('GetQueueStatus',h,ref(n))
    if not n.value:return b''
    block=buf(n.value)
    ft('Read',h,block,len(block),ref(n))
    return block.raw[:n.value]
def write(data):
    n=U()
    ft('Write',h,data,len(data),ref(n))
    assert n.value==len(data)
def collect(duration=.03):
    end=clock()+duration
    a,b=bytearray(),bytearray()
    while clock()<end:
        a.extend(read())
        for e in hub.recv_many(512,timeout=.002):
            assert isinstance(e,SerialChunk),e
            b.extend(e.data)
    return a,b
def configure(rate,fmt='8N1'):
    hub.configure('rs485',rate,fmt)
    until=clock()+1
    while clock()<until:
        v=hub.recv(.15)
        if isinstance(v,BusConfig):
            assert v.status==0 and v.serial_rate==rate and v.serial_format==fmt,v
            return v
    raise TimeoutError('configuration')
def send(data):
    hub.write_rs485(data,ttl=.5)
    ack=hub.recv(.5)
    assert isinstance(ack,Ack) and ack.bus=='rs485' and ack.queued,ack
def probe(rate):
    ft('SetBaudRate',h,rate)
    configure(rate)
    collect()
    a=b'Xhub'+bytes(range(60))
    b=b'FTDI'+bytes(range(60))[::-1]
    send(a)
    got,xe=collect(.15)
    write(b)
    fe,back=collect(.05)
    print(json.dumps(dict(rate=rate,x_to_ft=got==a,ft_to_x=back==b,ft_echo=len(fe),x_echo=len(xe),
        out=len(got),inc=len(back),out_err=got[:24].hex() if got!=a else '',in_err=back[:24].hex() if back!=b else '')),flush=True)
    return got==a and back==b and not xe and not fe

h=connect()
try:
    prev=c.c_ubyte()
    ft('GetLatencyTimer',h,ref(prev))
    ft('SetLatencyTimer',h,1)
    ft('SetDataCharacteristics',h,8,0,0)
    ft('SetFlowControl',h,0,0,0)
    ft('SetTimeouts',h,50,5000)
    ft('SetRts',h)
    ft('ClrDtr',h)
    ft('SetUSBParameters',h,4096,4096)
    time.sleep(.15)
    with XHub(allow_tx=True) as hub:
        hub.configure()
        original=hub.recv()
        assert original.serial_rate==115200 and original.serial_format=='8N1',original
        print(original)
        try:
            for rate in [115200,2000000,3000000,3600000,4000000,4235294,4500000]:
                try:
                    if not probe(rate):probe(rate)
                except OSError as err:print(rate,err)
        finally:
            collect(.08)
            print('restored',configure(original.serial_rate,original.serial_format),hub.health())
finally:
    try:
        ft('SetBaudRate',h,115200)
        if prev.value:ft('SetLatencyTimer',h,prev.value)
    finally:ft('Close',h)
