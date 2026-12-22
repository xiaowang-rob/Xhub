"""S5 USB loopback only. No CAN writes."""
import os
import sys,time,struct,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_sdk import XHub
from xhub_probe import frame
from async_link import attach
import libusb_package,usb.util
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated fixture only')
devices=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(devices)==1 and devices[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(devices[0])
for backend in ('sync','async'):
    hub=XHub()
    if backend=='async':attach(hub)
    with hub as h:
        assert h.link.usb_revision=='010a'
        for size in (21,64,256):
            def payload(i):return struct.pack('<I',i)+bytes(size-11)
            n=12000 if size<100 else 4000
            start=time.perf_counter()
            pushed=0
            for i in range(n):
                while pushed<min(i+12,n):
                    h.link.send.put_nowait(frame(1,payload(pushed)))
                    pushed+=1
                t,c,p=h.link.events.get(timeout=1)
                assert c==129 and p==payload(i),(c,i)
            elapsed=time.perf_counter()-start
            assert not h.link.invalid and not h.link.drops
            print(json.dumps(dict(backend=backend,bytes=size,count=n,echoes_s=round(n/elapsed),KB_s_each_way=round(n*size/elapsed/1000,2))),flush=True)
