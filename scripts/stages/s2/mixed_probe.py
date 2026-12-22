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

    import threading
    from queue import Empty
    from time import perf_counter as clock
    dap=list(libusb_package.find(find_all=True,idVendor=0xd28,idProduct=0x204))
    assert len(dap)==1 and dap[0].serial_number==os.environ['XHUB_DAP_SERIAL']
    d=dap[0]
    stop=threading.Event()
    times=[]
    errors=[]
    def query():
        try:
            while not stop.is_set():
                t=clock()
                assert d.write(2,b'\0\xff',timeout=800)==2
                assert bytes(d.read(129,512,timeout=800))[:4]==b'\0\x02\0\x02'
                times.append((clock()-t)*1000)
                time.sleep(.001)
        except Exception as e:errors.append(repr(e))
        finally:usb.util.dispose_resources(d)
    worker=threading.Thread(target=query)
    worker.start()
    count=0
    total=0
    begin=clock()
    try:
        for group in range(160):
            for n in (256,231,243):
                h.write_rs485(os.urandom(n))
                assert get(0x85)==b'\1'
                total+=n
            deadline=clock()+.2
            while True:
                for k in range(12):
                    data=struct.pack('<I',count)+os.urandom(4)
                    ident=(count*13)&0x7ff
                    assert request(8,b'LOOP'+struct.pack('<HB',ident,8)+data)==b'\0'
                    msg=parse_event(0,0x91,get(0x91))
                    assert (msg.arbitration_id,msg.data,msg.remote,msg.extended)==(ident,data,False,False)
                    count+=1
                tx,drops,rx,flags=serial()
                assert drops==start[1] and clock()<deadline and not errors,(group,tx,flags,errors)
                if tx==start[0]+total and flags==0:break
    finally:
        stop.set()
        worker.join()
    duration=clock()-begin
    print('seconds',round(duration,3),'RS485 TC bytes',total,'B/s',round(total/duration),'CAN loopback matches',count)
    print('DAP_Info',len(times),'p99_ms',round(sorted(times)[int(.99*len(times))],3),'max_ms',round(max(times),3),errors)
    print('RS RX events',len(echoes),echoes[:12])
    print('end',stats(),serial(),h.health())
    assert not errors and stats()[1:]==before[1:] and h.link.drops==h.link.invalid==h.link.rejected==0
