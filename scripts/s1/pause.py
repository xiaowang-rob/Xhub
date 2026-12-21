"""XHub USB-only backpressure test. No bus, reset or flash operations."""
import json, time, struct, os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"Xhub-tool/sdk"))
import usb.util, usb.core
if os.name=="nt":
    from libusb_package import find
else:
    find=usb.core.find
from xhub_monitor import Stream
from xhub_probe import frame
from time import perf_counter as now
ds=list(find(find_all=True,idVendor=0x1209,idProduct=1))
if len(ds)!=1 or ds[0].product!='XHub-Core' or ds[0].manufacturer!='XHub':
    raise SystemExit('Unexpected device')
d=ds[0]
print("bcdDevice",hex(d.bcdDevice))
failed=False
stream=Stream()
def send(cmd,p=b''):
    assert cmd in (1,7)
    raw=frame(cmd,p)
    if d.write(1,raw,timeout=250)!=len(raw):raise IOError('short OUT')
def receive(timeout=.1):
    end=now()+timeout
    while now()<end:
        try: data=d.read(129,64,timeout=15)
        except usb.core.USBTimeoutError:continue
        yield from stream.feed(data)
def stats():
    send(7)
    for c,p in receive(.5):
        if c==0x87:return struct.unpack_from('<II',p)
    raise RuntimeError('GET_STATS timed out')
try:
    usb.util.claim_interface(d,0)
    nonce=os.urandom(8)
    send(1,nonce)
    if not any(c==129 and p==nonce for c,p in receive(.5)):raise RuntimeError('PING failed')
    for size,n in [(256,1),(256,2),(256,3),(256,4),(128,4),(57,8),(57,10)]:
        for repeat in range(3):
            base,crc0=stats()
            payload=[struct.pack('<I',i)+os.urandom(size-4) for i in range(n)]
            sent=0
            for p in payload:
                try:send(1,p)
                except usb.core.USBTimeoutError:break
                sent+=1
            time.sleep(.01)
            replies=[]
            for c,p in receive(.07):
                if c==129:replies.append(p)
                if len(replies)==sent:break
            after,crc=stats()
            print(json.dumps(dict(size=size,n=n,sent=sent,parsed=after-base-1,replies=len(replies),
                prefix_ok=replies==payload[:len(replies)],crc=crc,invalid=stream.invalid)),flush=True)
            if after-base-1!=n or replies!=payload or stream.invalid or crc!=crc0: failed=True
            if sent!=n:raise RuntimeError('USB OUT paused')
finally:usb.util.dispose_resources(d)

if failed: raise SystemExit('Missing or corrupt echo')
