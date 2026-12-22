import os
import sys,time,json,random
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'s14'))
from ftdi import *
import libusb_package,usb.util
sys.path.append(str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
import struct,math,gzip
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

def entry(n):
    for _ in range(8):n=(n>>1)^(0x8408 if n&1 else 0)
    return n
table=[entry(i) for i in range(256)]
def crc(data):
    n=0
    for b in data:n=(n>>8)^table[(n^b)&255]
    return n.to_bytes(2,'little')
assert crc(b'123456789')==bytes.fromhex('8921')
def packet(body):return body+crc(body)
def request(i,event):
    for pos in range(65536 if event else 1):
        p=packet(struct.pack('<2sBhhihh',b'\xfe\xee',i,0,0,pos,0,0))
        if not event or (p[-1]==66 and 66 not in p[:-1]):return p
    raise ValueError(i)
def reply(i,n):
    return packet(struct.pack('<2sBhhih',b'\xfd\xee',i,0,0,n,25)+b'\0')
def check(b,i):
    if not b:return 'timeout'
    if len(b)!=16 or b[:2]!=b'\xfd\xee':return 'format'
    if crc(b[:-2])!=b[-2:]:return 'crc'
    if b[2]&15!=i:return 'id'
    return 'ok'
def transact(req,i,n,delay=0,fault=None):
    begin=clock()
    send(req)
    got=bytearray()
    while len(got)<17 and clock()-begin<.05:got.extend(read())
    if got!=req:raise RuntimeError(('outbound',i,got.hex(),req.hex()))
    resp=reply(i if fault!='id' else (i+1)%15,n)
    if fault=='crc':resp=resp[:-1]+bytes([resp[-1]^1])
    if delay:
        until=clock()+delay/1e6
        while clock()<until:pass
    if fault!='timeout':write(resp)
    back=bytearray()
    end=clock()+(.003 if fault=='timeout' else .05)
    while len(back)<16 and clock()<end:
        e=hub.recv(max(0,end-clock()))
        if e is None:break
        assert isinstance(e,SerialChunk),e
        back.extend(e.data)
    status=check(back,i)
    if status=='ok' and back!=resp:status='stale'
    return status,clock()
def stats(a):
    a=sorted(a)
    return [round(a[math.ceil(len(a)*q)-1]*1000,4) for q in (.5,.99,1)]
def run(k,event,seconds,delay=0):
    requests=[request(i,event) for i in range(k)]
    ft('SetChars',h,66,int(event),0,0)
    assert not any(collect())
    samples=[]
    last=[None]*k
    gaps=[[] for _ in range(k)]
    start=clock()
    while clock()-start<seconds:
        t=clock()
        for i,req in enumerate(requests):
            status,done=transact(req,i,len(samples),delay)
            if status!='ok':raise RuntimeError((k,i,status,len(samples)))
            if last[i] is not None:gaps[i].append(done-last[i])
            last[i]=done
        samples.append(done-t)
    elapsed=clock()-start
    assert not any(collect())
    row=dict(ids=k,event=event,delay_us=delay,seconds=round(elapsed,4),rounds=len(samples),valid=k*len(samples),
             per_id_hz=round(len(samples)/elapsed,2),round_ms=stats(samples),late=sum(t>.001 for t in samples),
             interval_ms=[stats(a) for a in gaps],gap_over_ms=[sum(t>.001 for t in a) for a in gaps])
    print(json.dumps(row),flush=True)
    with gzip.open(f'{profile}-{k}-{int(event)}-{delay}.csv.gz','wt') as f:
        f.write('round_us,'+','.join(f'id{i}_gap_us' for i in range(k))+'\n')
        for j,t in enumerate(samples):
            f.write(f'{t*1e6:.1f},'+','.join(f'{a[j-1]*1e6:.1f}' if j else '' for a in gaps)+'\n')
def faults():
    ft('SetChars',h,0,0,0,0)
    for reason in ('id','crc','timeout'):
        for n in range(20):
            i=n%6
            req=request(i,False)
            assert transact(req,i,n,fault=reason)[0]==reason
            assert transact(req,i,n+1)[0]=='ok'
        print(reason,'detected 20 recovered 20',flush=True)
    assert not any(collect())
profile=sys.argv[2]
h=connect()
prev=c.c_ubyte()
try:
    ft('GetLatencyTimer',h,ref(prev))
    ft('SetLatencyTimer',h,1)
    ft('SetDataCharacteristics',h,8,0,0)
    ft('SetFlowControl',h,0,0,0)
    ft('SetTimeouts',h,50,5000)
    ft('SetRts',h)
    ft('ClrDtr',h)
    ft('SetUSBParameters',h,4096,4096)
    ft('SetBaudRate',h,4000000)
    time.sleep(.15)
    with XHub(allow_tx=True) as hub:
        hub.configure()
        original=hub.recv()
        assert hub.link.usb_revision=='010b' and original.serial_rate==115200 and original.serial_format=='8N1'
        try:
            configure(4000000)
            assert not any(collect(.1))
            if profile=='scan':
                for event in (False,True):
                    for k in (1,2,3,4,6,8,12):run(k,event,3)
            elif profile=='fault':
                faults()
                for us in (25,50,100):run(6,True,3,us)
            elif profile=='long':run(6,True,60)
            elif profile=='smoke':
                run(2,False,1)
                run(2,True,1)
            else:raise ValueError(profile)
        finally:
            time.sleep(.05)
            print('restored',configure(original.serial_rate),hub.health())
finally:
    try:
        ft('SetChars',h,0,0,0,0)
        ft('SetBaudRate',h,115200)
        if prev.value:ft('SetLatencyTimer',h,prev.value)
    finally:ft('Close',h)
