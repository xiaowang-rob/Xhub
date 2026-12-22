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
    def get(cmd):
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
    for p in (b'',b'FAIL'+bytes(3),b'LOOP'+bytes([0,8,0]),b'LOOP'+bytes([0,0,1])):
        assert request(8,p)==b'\1'
    for p in (bytes.fromhex('000800'),bytes.fromhex('000009')+bytes(9),bytes.fromhex('00000801')):
        assert request(6,p)==b'\0'
    print('invalid CAN inputs rejected',flush=True)
    total=0
    for i,n in enumerate([1,7,8,63,64,65,127,128,129,255,256]*4+[256]*32):
        h.write_rs485(os.urandom(n))
        assert get(0x85)==b'\1'
        total+=n
        if n==256 and i>=44:
            state=serial()
            assert state[3]&5==5,state
        time.sleep(n/11520+.005)
        state=serial()
        assert state==(start[0]+total,start[1],start[2],0),(i,state,total)
    print('RS485 TC bytes',total,'DE high checks',32,'idle checks',i+1,flush=True)
    for i in range(270):
        ident=(0,0x7ff,0x321)[(i//9)%3]
        data=os.urandom(i%9)
        answer=request(8,b'LOOP'+struct.pack('<HB',ident,len(data))+data)
        if answer!=b'\0':
            raise RuntimeError(('silent loopback',i,answer.hex(),stats()))
        msg=parse_event(0,0x91,get(0x91))
        assert not msg.extended and not msg.remote and msg.arbitration_id==ident and msg.data==data and msg.dlc==len(data),msg
    print('CAN silent loopback matches',i+1,flush=True)
    print('end',stats(),serial(),h.health())
    assert stats()[1:]==before[1:] and h.link.drops==h.link.invalid==0
