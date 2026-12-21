"""XHub USB-only backpressure test. No bus, reset or flash operations."""
import json, time, struct, os
import sys, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
import libusb_package, usb.util, usb.core
from xhub_monitor import Stream
from xhub_probe import frame
from time import perf_counter as now
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
if len(ds)!=1 or ds[0].product!='XHub-Core' or ds[0].manufacturer!='XHub':
    raise SystemExit('Unexpected device')
d=ds[0]
stream=Stream()
def send(cmd,p=b''):
    assert cmd in (1,7)
    raw=frame(cmd,p)
    if d.write(1,raw,timeout=2000)!=len(raw):raise IOError('short OUT')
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

    from threading import Thread
    if d.bcdDevice not in (0x0103,0x0104):raise RuntimeError('expected S1 dev1/dev2')
    for pause in (.01,.05,.1):
        base,crc0=stats()
        data=[struct.pack('<I',i)+os.urandom(252) for i in range(32)]
        sent=[]
        errors=[]
        def writer():
            try:
                for p in data:
                    send(1,p)
                    sent.append(now())
            except Exception as e:errors.append(str(e))
        thread=Thread(target=writer)
        thread.start()
        time.sleep(pause)
        at_pause=len(sent)
        replies=[]
        for cmd,p in receive(2.5):
            if cmd==129:replies.append(p)
            if len(replies)==len(data):break
        thread.join()
        after,crc=stats()
        print('pause_ms',int(pause*1000),'sent_before_read',at_pause,'sent',len(sent),'parsed',after-base-1,'replied',len(replies),'exact',data==replies,'crc_delta',crc-crc0,'errors',errors,flush=True)
        if errors or replies!=data or after-base-1!=len(data) or crc!=crc0 or stream.invalid:raise RuntimeError('failed')
finally:usb.util.dispose_resources(d)
