import os
from pathlib import Path
import time,sys,csv,gzip,subprocess,usb.util,libusb_package,secrets
from xhub_sdk import XHub,CanPeriodic,Ack
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated only')
d,=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert d.serial_number==os.environ['XHUB_SERIAL'] and d.bcdDevice==0x10d
usb.util.dispose_resources(d)
clock=time.perf_counter
with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('capture.py')),'--isolated','disconnect'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as p:
    assert p.stdout.readline().strip()=='READY'
    try:
        with XHub(allow_tx=True,transport='async') as h:
            h.configure()
            orig=h.recv()
            assert orig.can_rate==500000
            h.configure('can',1000000)
            assert h.recv().can_rate==1000000
            token=secrets.randbelow(2**32-1)+1
            h.can_periodic(1,token,arbitration_id=0x321,data=b'\xAA',period_us=1000)
            assert h.recv().active
            for i in range(100):
                h.send_can(0x322,bytes([i]),ttl=.1)
                a=h.recv(.15)
                assert isinstance(a,Ack) and a.queued,a
            h.can_queue()
            print('normal',h.recv())
            start=clock()
            h.can_periodic(3,token)
            assert h.recv(.15).active
        time.sleep(.75)
    finally:
        time.sleep(.05)
        with XHub(allow_tx=True) as h:
            h.can_periodic(0)
            r=h.recv()
            print('after',r)
            if r.active:
                h.can_periodic(4,token)
                print(h.recv())
            h.configure('can',500000)
            print('restored',h.recv())
        p.communicate('stop\n',timeout=4)
        assert not p.returncode
with gzip.open('disconnect.csv.gz','rt') as f:rows=list(csv.DictReader(f))
normal=[v['data'] for v in rows if int(v['id'])==0x322]
hw=[float(v['time']) for v in rows if int(v['id'])==0x321]
print('normal',len(normal),'timer',len(hw),'last_ms',(hw[-1]-start)*1000)
assert normal==[bytes([n]).hex() for n in range(100)]
assert len(hw)==r.completed and not r.active and r.reason==1 and .45<hw[-1]-start<.55
