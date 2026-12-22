import os
import sys,time,json,random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ftdi import *
import libusb_package,usb.util
sys.path.append(str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_probe import rs485_tx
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

def stream(rate,size,source):
    collect(.03)
    data=random.Random(size+rate).randbytes(size)
    out=bytearray()
    submitted=0
    ack=True
    start=clock()
    deadline=start+size*10/rate+.65
    if source=='FT':
        with ThreadPoolExecutor(1) as pool:
            pending=pool.submit(write,data)
            while len(out)<size and clock()<deadline:
                for event in hub.recv_many(512,timeout=.02):
                    assert isinstance(event,SerialChunk),event
                    out.extend(event.data)
            pending.result()
        submitted=size
    else:
        while len(out)<size and clock()<deadline:
            if submitted<size and submitted-len(out)<window:
                group=data[submitted:submitted+chunk*batch]
                blocks=[group[j:j+chunk] for j in range(0,len(group),chunk)]
                hub._enqueue(b''.join(rs485_tx(block) for block in blocks),.5)
                for block in blocks:
                    e=hub.recv(.5)
                    assert isinstance(e,Ack),e
                    if not e.queued:ack=False
                    else:submitted+=len(block)
                if not ack:break
            out.extend(read())
    dt=clock()-start
    a,b=collect(.06)
    tail,echo=(b,a) if source=='FT' else (a,b)
    out.extend(tail)
    ok=out==data and not echo and ack
    diff=next((i for i,(x,y) in enumerate(zip(data,out)) if x!=y),min(len(data),len(out))) if not ok else None
    print(json.dumps(dict(batch=batch,chunk=chunk,window=window,rate=rate,source=source,size=size,submitted=submitted,received=len(out),tail=len(tail),echo=len(echo),ok=ok,first_diff=diff,Bps=round(size/dt) if ok and not tail else None)),flush=True)
    return ok
def cycle(rate,count):
    samples=[]
    began=clock()
    for i in range(count):
        req=i.to_bytes(4,'little')+b'XHUB'
        resp=b'RESP'+req[:4]
        start=clock()
        send(req)
        got=bytearray()
        while len(got)<8 and clock()<start+.2:got.extend(read())
        if got!=req:break
        write(resp)
        back=bytearray()
        while len(back)<8 and clock()<start+.4:
            e=hub.recv(.04)
            if e is None:break
            assert isinstance(e,SerialChunk),e
            back.extend(e.data)
        if back!=resp:break
        samples.append(clock()-start)
    elapsed=clock()-began
    a,b=collect(.05)
    print(json.dumps(dict(rate=rate,cycles=len(samples),expected=count,hz=round(len(samples)/elapsed) if samples else 0,p99ms=round(sorted(samples)[int(len(samples)*.99)]*1000,3) if samples else None,worst_ms=round(max(samples)*1000,3) if samples else None,extra=len(a)+len(b))),flush=True)
h=connect()
try:
    prev=c.c_ubyte()
    ft('GetLatencyTimer',h,ref(prev))
    ft('SetLatencyTimer',h,1)
    timer=c.c_ubyte()
    ft('GetLatencyTimer',h,ref(timer))
    print('latency',timer.value)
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
            for rate in (4000000,4500000):
                ft('SetBaudRate',h,rate)
                configure(rate)
                chunk,window,batch=249,960,3
                for source in ('FT','X'):
                    for _ in range(3):
                        if not stream(rate,1048576,source):break
                ft('SetChars',h,66,1,0,0)
                cycle(rate,500)
                ft('SetChars',h,0,0,0,0)
        finally:
            collect(.08)
            print('restored',configure(original.serial_rate,original.serial_format),hub.health())
finally:
    try:
        ft('SetChars',h,0,0,0,0)
        ft('SetBaudRate',h,115200)
        if prev.value:ft('SetLatencyTimer',h,prev.value)
    finally:ft('Close',h)
