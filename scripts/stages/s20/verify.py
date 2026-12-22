import os
import csv,gzip,json,secrets,sys,subprocess,time
from pathlib import Path
import usb.util,libusb_package
from xhub_sdk import XHub,CanPeriodic,BusConfig
clock=time.perf_counter
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated only')
tag=sys.argv[2]
assert tag.isalnum()
d,=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert d.serial_number==os.environ['XHUB_SERIAL'] and d.bcdDevice==0x10d
usb.util.dispose_resources(d)
def command(op,period=0,ident=0x321,status=0,key=None):
    args=dict(arbitration_id=ident,period_us=period,data=bytes([ident&255])*8) if period else {}
    h.can_periodic(op,0 if not op else (token if key is None else key),**args)
    r=h.recv(.4)
    assert isinstance(r,CanPeriodic) and r.op==op and r.status==status,r
    if op and not status:assert r.token==token,r
    return r
def config(rate=None):
    if rate:h.configure('can',rate)
    else:h.configure()
    r=h.recv()
    assert isinstance(r,BusConfig) and not r.status and (not rate or r.can_rate==rate),r
    return r
def trial(period,sec,mode):
    global token
    token=secrets.randbelow(0xfffffffe)+1
    name=tag+str(period)+mode
    with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('capture.py')),'--isolated',name],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
        assert proc.stdout.readline().strip()=='READY'
        try:
            t0=clock()
            r=command(1,period)
            assert r.active and r.period_us==period,r
            if mode=='update':
                command(1,period,status=2)
                command(3,status=3,key=token+1)
                h.configure('can',500000)
                c=h.recv()
                assert isinstance(c,BusConfig) and c.status==2 and c.can_rate==1000000,c
                time.sleep(.15)
                r=command(2,2000,0x456)
                assert r.active and r.period_us==2000
            if mode=='expire':
                time.sleep(.72)
                r=command(0)
                assert not r.active and r.reason==1,r
                command(3,status=3)
            else:
                while clock()<t0+sec:
                    time.sleep(min(.095,max(0,t0+sec-clock())))
                    assert proc.poll() is None
                    if clock()<t0+sec:
                        r=command(3)
                        assert r.active and r.token==token,r
                r=command(4)
                assert not r.active,r
            end=clock()
            time.sleep(.12)
            r=command(0)
            assert not r.active and not r.pending,r
        finally:
            state=command(0)
            if state.active and state.token==token:
                command(4)
                time.sleep(.05)
            result=proc.communicate('stop\n',timeout=10)
            assert proc.returncode==0,result
    with gzip.open(name+'.csv.gz','rt') as f:rows=list(csv.DictReader(f))
    assert rows
    ids=[int(v['id']) for v in rows]
    assert all(v['data']==('%02x'%(i&255))*8 for i,v in zip(ids,rows))
    if mode=='update':assert set(ids)=={0x321,0x456} and ids==sorted(ids)
    else:assert set(ids)=={0x321}
    ts=[float(v['time']) for v in rows]
    gaps=sorted((b-a)*1e6 for a,b in zip(ts,ts[1:]))
    err=sorted(abs(g-period) for g in gaps)
    print(json.dumps(dict(name=name,period=period,seconds=sec,submitted=r.submitted,completed=r.completed,received=len(rows),skipped=r.skipped,reason=r.reason,hz=round((len(ts)-1)/(ts[-1]-ts[0]),3),gap_us=[round(gaps[int((len(gaps)-1)*p)],2) for p in (.5,.99,1)],jitter99=round(err[int(.99*len(err))],2),last_ms=round(1000*(ts[-1]-t0),3),tail_ms=round(1000*(ts[-1]-end),3),exact=r.submitted==r.completed==len(rows))),flush=True)
    assert ts[-1]<end+.02
    if mode=='expire':assert .45<ts[-1]-t0<.55
profiles={'smoke':[(1000,1,'run'),(1000,.45,'update'),(1000,.72,'expire')],'scan':[(p,4,'run') for p in (10000,2000,1000,500,333,250,200)],'long':[(1000,60,'run')]}
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision=='010d'
    orig=config()
    assert not command(0).active
    try:
        config(1000000)
        for args in profiles[sys.argv[3]]:trial(*args)
    finally:
        time.sleep(.08)
        print('restored',config(orig.can_rate),h.health())
