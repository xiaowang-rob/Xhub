import os
import sys
from pathlib import Path
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated 485 only')
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from serial7 import *
from xhub_sdk import XHub,SerialChunk,Ack
import libusb_package,usb.util,winreg
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Enum\USB\VID_1A86&PID_7523' + chr(92) + os.environ['XHUB_CH340_INSTANCE'] + r'\Device Parameters') as key:
    assert winreg.QueryValueEx(key,'PortName')[0]=='COM7'
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
import json,random
from concurrent.futures import ThreadPoolExecutor
from xhub_modbus import encode,crc
clock=time.perf_counter
buf=c.create_string_buffer(8192)
def get7():
    n=DWORD()
    check('ReadFile',h,buf,len(buf),c.byref(n),None)
    return buf.raw[:n.value]
def put7(data):
    n=DWORD()
    check('WriteFile',h,data,len(data),c.byref(n),None)
    assert n.value==len(data),n.value
def idle():
    time.sleep(.025)
    data=get7()
    e=hub.recv(.015)
    assert not data and e is None,(len(data),e)
def receive(size,pc):
    data=bytearray()
    end=clock()+size/11520+.6
    while len(data)<size and clock()<end:
        if pc:
            chunk=get7()
            if not chunk:time.sleep(.0002)
            data.extend(chunk)
        else:
            e=hub.recv(.04)
            if e is None:continue
            assert isinstance(e,SerialChunk),e
            data.extend(e.data)
    return bytes(data)
def sendhub(data):
    hub.write_rs485(data,ttl=.3)
    ack=hub.recv(.5)
    assert isinstance(ack,Ack) and ack.bus=='rs485' and ack.queued,ack
def equal(data,expected):
    if data!=expected:
        i=next((j for j,(a,b) in enumerate(zip(data,expected)) if a!=b),min(len(data),len(expected)))
        raise ValueError((len(data),len(expected),i,data[i:i+12].hex(),expected[i:i+12].hex()))
def long_test(size,pc):
    idle()
    data=random.Random(61+size).randbytes(size)
    start=clock()
    if pc:
        with ThreadPoolExecutor(1) as pool:
            future=pool.submit(put7,data)
            got=receive(size,False)
            future.result()
    else:
        got=bytearray()
        pos=0
        while pos<len(data):
            if pos-len(got)<256:
                part=data[pos:pos+256]
                sendhub(part)
                pos+=len(part)
            chunk=get7()
            if not chunk:time.sleep(.0003)
            got.extend(chunk)
            if clock()-start>size/11520+2:break
        got.extend(receive(max(0,size-len(got)),True))
    dt=clock()-start
    equal(got,data)
    idle()
    print(json.dumps(dict(direction='COM7->X' if pc else 'X->COM7',size=size,Bps=round(size/dt),percent=round(size/dt/115.2,2))),flush=True)
def turnaround():
    idle()
    samples=[]
    for i in range(200):
        n=[1,2,7,8,31,32,57,63,64,65,127,128,255,256][i%14]
        req=random.Random(i).randbytes(n)
        answer=bytes(x^0xff for x in req)
        start=clock()
        sendhub(req)
        equal(receive(n,True),req)
        put7(answer)
        equal(receive(n,False),answer)
        samples.append((clock()-start-2*n/11520)*1000)
    idle()
    print(json.dumps(dict(turnaround=len(samples),overhead_median_ms=round(sorted(samples)[99],3),overhead_p99_ms=round(sorted(samples)[197],3),worst_ms=round(max(samples),3))),flush=True)
def ioctl(code,data=b'',out=0):
    size=DWORD()
    reply=c.create_string_buffer(out) if out else None
    check('DeviceIoControl',h,0x1b0000|(code<<2),data or None,len(data),reply,out,c.byref(size),None)
    return reply.raw[:size.value] if out else b''

from xhub_modbus import Decoder
def modbus(ascii_mode):
    dec=Decoder(ascii_mode)
    received=0
    maxsize=0
    for i in range(50):
        count=(1,8,32,64,125)[i%5]
        req=encode(struct.pack('>BBHH',1,3,i,count),ascii_mode)
        ans=encode(struct.pack('BBB',1,3,count*2)+b''.join(struct.pack('>H',i+j) for j in range(count)),ascii_mode)
        maxsize=max(maxsize,len(ans))
        sendhub(req)
        equal(receive(len(req),True),req)
        time.sleep(.002)
        put7(ans)
        raw=bytearray()
        parsed=[]
        end=clock()+.25
        while len(raw)<len(ans) and clock()<end:
            event=hub.recv(.05)
            if event is None:continue
            assert isinstance(event,SerialChunk),event
            raw.extend(event.data)
            parsed.extend(dec.feed(event.data))
        equal(raw,ans)
        assert len(parsed)==1 and parsed[0][0]==ans and '✓' in parsed[0][1],parsed
        received+=len(raw)
        time.sleep(.002)
    idle()
    print(json.dumps(dict(mode='ascii' if ascii_mode else 'rtu',rounds=i+1,received=received,longest=maxsize)),flush=True)
    for j in range(10):
        good=encode(bytes([1,3,2,0,j]),ascii_mode)
        bad=bytearray(good)
        if ascii_mode:bad[-3]=ord('A') if bad[-3]!=65 else 66
        else:bad[-1]^=0x80
        stream=bytes(bad)+good
        put7(stream)
        raw=receive(len(stream),False)
        equal(raw,stream)
        rows=dec.feed(raw,True)
        assert b''.join(a for a,b in rows)==stream and rows[-1][0]==good and '✓' in rows[-1][1] and all('✓' not in b for a,b in rows[:-1]),rows
    idle()
    print('recovery',ascii_mode,j+1,'passed')
def formats():
    initial=ioctl(21,out=3)
    assert initial==bytes((0,0,8))
    def setformat(fmt,params):
        ioctl(3,params)
        assert ioctl(21,out=3)==params
        hub.configure('rs485',115200,fmt)
        cfg=hub.recv()
        assert cfg.status==0 and cfg.serial_format==fmt and cfg.serial_rate==115200,cfg
    try:
        for fmt,params in [('8E1',bytes((0,2,8))),('8O1',bytes((0,1,8))),('8N2',bytes((2,0,8)))]:
            setformat(fmt,params)
            idle()
            for i in range(12):
                data=random.Random(i).randbytes(128)
                sendhub(data)
                equal(receive(128,True),data)
                put7(data[::-1])
                equal(receive(128,False),data[::-1])
            idle()
            print('both ways',fmt,i+1,'passed',flush=True)
    finally:
        ioctl(3,initial)
        hub.configure('rs485',115200,'8N1')
        end=clock()+1
        while clock()<end:
            cfg=hub.recv(.1)
            if hasattr(cfg,'serial_rate'):break
        print('restored',cfg,ioctl(21,out=3).hex())
        assert cfg.serial_rate==115200 and cfg.serial_format=='8N1' and cfg.status==0 and ioctl(21,out=3)==initial

h=port()
try:
    dcb=c.create_string_buffer(28)
    struct.pack_into('<I',dcb,0,28)
    check('GetCommState',h,dcb)
    assert struct.unpack_from('<I',dcb,4)[0]==115200 and dcb.raw[18:21]==bytes((8,0,0))
    old=(DWORD*5)()
    check('GetCommTimeouts',h,old)
    saved=True
    check('SetCommTimeouts',h,(DWORD*5)(0xffffffff,0,0,0,6000))
    with XHub(allow_tx=True) as hub:
        hub.configure()
        cfg=hub.recv()
        assert cfg.serial_rate==115200 and cfg.serial_format=='8N1'
        print(cfg)
        try:
            idle()
            for size in (4096,32768):
                for pc in (True,False):long_test(size,pc)
            turnaround()
            modbus(False)
            modbus(True)
            formats()
            idle()
            health=hub.health()
            assert not any(health[k] for k in ('host_drops','crc_or_length_errors','tx_expired','tx_rejected','rx_backlog','tx_backlog'))
            print('PASS')
        finally:print(hub.health())
finally:
    try:
        if 'saved' in globals():check('SetCommTimeouts',h,old)
    finally:k.CloseHandle(h)
