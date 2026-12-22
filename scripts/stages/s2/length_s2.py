"""V1.0 S2 isolated bench only. Sends RS485 data and synthetic CAN frames."""
import sys,struct,time,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_sdk import XHub,parse_event
from xhub_probe import frame
import libusb_package,usb.util
if not __debug__ or sys.argv[1:]!=['--isolated']:
    raise SystemExit('Disconnect both buses, then run with --isolated and assertions enabled')
devices=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(devices)==1 and devices[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(devices[0])
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision in ('0105','0106')
    print('revision',h.link.usb_revision,flush=True)
    echoes=[]
    group=-1
    def get(cmd):
        t,c,p=h.link.events.get(timeout=1)
        while c==0x90:
            echoes.append((group,p.hex()))
            t,c,p=h.link.events.get(timeout=1)
        assert c==cmd,(hex(c),p.hex())
        return p
    def request(c,p=b''):
        h.link.send.put_nowait(frame(c,p))
        return get(c|128)
    def serial():
        return struct.unpack('<IIIB',request(9))
    def stats():
        return struct.unpack('<III3B',request(7))
    before=stats()
    start=serial()
    print('start',before,start,flush=True)
    time.sleep(.2)
    assert h.link.events.empty() and start[3]==0
    assert before[1:]==(0,0,0,0,0)


    for n in (128,256,288,320,384,448,512,640,730):
        counts=[]
        for i in range(6):
            group=n
            old=serial()
            left=n
            while left:
                size=min(256,left)
                h.write_rs485(b'\x55'*size)
                assert get(0x85)==b'\1'
                left-=size
            time.sleep(n/11520+.006)
            state=serial()
            assert state[0]-old[0]==n and state[1]==old[1] and state[3]==0,state
            counts.append(state[2]-old[2])
        print(n,counts,flush=True)
    print('events',len(echoes),set(p for g,p in echoes))
