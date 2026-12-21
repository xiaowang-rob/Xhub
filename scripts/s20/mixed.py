import os
import sys,time,struct,subprocess,random,json
from contextlib import nullcontext
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ftdi import *
import usb.util,libusb_package
from xhub_sdk import CanPeriodic,XHub,CanFrame,BusConfig,SerialChunk,Ack
from xhub_probe import rs485_tx
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated fixture only')
backend=sys.argv[3]
assert backend in ('sync','async')
wait=int(sys.argv[4])
limit=int(sys.argv[5])
assert wait in (0,1,2) and limit in (249,747,800,996)
clock=time.perf_counter
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
def cfg(bus=None,rate=None):
    x.configure(bus,rate)
    end=clock()+1
    while clock()<end:
        e=x.recv(.1)
        if isinstance(e,BusConfig):
            assert e.status==0 and (not bus or (e.can_rate if bus=='can' else e.serial_rate)==rate),e
            return e
    raise TimeoutError(bus)
def write(b):
    n=U()
    ft('Write',h,b,len(b),ref(n))
    assert n.value==len(b)
def read():
    n=U()
    ft('GetQueueStatus',h,ref(n))
    if not n.value:return b''
    b=buf(n.value)
    ft('Read',h,b,len(b),ref(n))
    return b.raw[:n.value]
def stats(sent,got):
    delay=sorted((t-sent[i])*1000 for i,t in got)
    return dict(sent=len(sent),got=len(got),exact=[i for i,t in got]==list(range(len(sent))),p99=round(delay[int(.99*len(delay))],3) if delay else None,max=round(max(delay),3) if delay else None)
def diag():
    x.rs485_diagnostics()
    d=x.recv()
    assert hasattr(d,'wraps'),d
    print('DMA',d,flush=True)
    return d
def trial(rate,fps,sec,mode='both'):
    if rate:
        ft('SetBaudRate',h,rate)
        cfg('rs485',rate)
    time.sleep(.05)
    assert not read()
    before=diag()
    x.can_queue()
    base=x.recv()
    assert base.pending==0,base
    sent=[];got=[];acks={'can':0,'rs485':0};count=[0,0];dur=[0.,0.]
    rng=random.Random(16)
    size=max(128,int(rate*(.0002 if sys.argv[2] in ('long','scan','stress','compare','fast','check') else .004)))
    rs=bytearray();out=bytearray()
    responses=[]
    import secrets
    key=secrets.randbelow(0xfffffffe)+1
    def pump(t):
        for e in x.recv_many(512,timeout=t):
            if isinstance(e,CanFrame):
                i,v=struct.unpack('<II',e.data)
                assert e.arbitration_id==0x201 and i^v==0x51abcdef,e
                got.append((i,e.timestamp))
            elif isinstance(e,CanPeriodic):
                assert e.token==key and not e.status and (e.active or e.op==4),e
                responses.append(e)
            elif isinstance(e,Ack):
                assert e.queued,e
                acks[e.bus]+=1
            elif isinstance(e,SerialChunk):rs.extend(e.data)
            else:raise ValueError(e)
    with (subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve().parent.parent/'s16/peer16.py'),'--isolated',str(fps),'1000000','free','32'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) if fps else nullcontext()) as p:
        if fps:assert p.stdout.readline().strip()=='READY'
        start=clock()+.1
        if fps:p.stdin.write(f'{start} {sec}\n');p.stdin.flush()
        due=start;issued=0
        time.sleep(.099)
        cpu=time.process_time()
        direction=int(mode=='tx');active=False;blocks=0;peak=0
        while clock()<start+sec or active:
            now=clock()
            if now<start:continue
            assert now<start+sec+1 and (not fps or p.poll() is None),(len(rs),len(out),count)
            if now>=due and now<start+sec and issued==len(responses):
                if not issued:x.can_periodic(1,key,arbitration_id=0x321,data=struct.pack('<II',0,0xa5a55a5a),period_us=1000)
                else:x.can_periodic(3,key)
                issued+=1
                due=now+.1
            if rate and not active and now<start+sec:
                data=rng.randbytes(size)
                begin=clock();active=True;j=0
                if not direction:future=pool.submit(write,data)
            if active and direction and j<size and j==len(out) and blocks==acks['rs485']:
                group=data[j:j+limit]
                blocks+=x.write_rs485_batch(group,ttl=.5)
                j+=len(group)
            pump(.00015 if not direction else (0 if not wait else .00012 if wait==1 else .0004))
            peak=max(peak,len(sent)-acks['can'])
            if active:
                if direction:out.extend(read())
                b=out if direction else rs
                if not direction and future.done():future.result()
                assert clock()-begin<.35,(direction,len(b),size,acks)
                if len(b)>=size:
                    assert b==data,(direction,len(b),size)
                    if not direction:future.result()
                    count[direction]+=size;dur[direction]+=clock()-begin
                    b.clear();active=False
                    if mode=='both':direction^=1
        x.can_periodic(4,key)
        elapsed=clock()-start
        cpu=time.process_time()-cpu
        while clock()<start+sec+.15:pump(.003)
        assert responses[-1].op==4 and not responses[-1].active
        other=json.loads(p.communicate(timeout=4)[0]) if fps else dict(got=[],sent=[],echoes=[])
        assert not fps or not p.returncode
    assert not rs and not read() and blocks==acks['rs485']
    x.can_queue();q=x.recv()
    rx=stats([t for i,t in other['sent']],got)
    x.can_periodic(0)
    r=x.recv()
    print(r,flush=True)
    assert not r.active and not r.pending and r.token==key
    stamps=[t for i,t in other['got'] if i==0]
    assert len(stamps)==len(other['got']) and len(stamps)>0
    import gzip,csv
    with gzip.open('hw'+sys.argv[2]+'.csv.gz','wt',newline='') as f:
        csv.writer(f).writerows(other['got'])
    gaps=sorted((b-a)*1e6 for a,b in zip(stamps,stamps[1:]))
    errors=sorted(abs(g-1000) for g in gaps)
    echoes=other['echoes']
    tx=dict(got=len(stamps),hz=round((len(stamps)-1)/(stamps[-1]-stamps[0]),4),gap99=round(gaps[int(.99*len(gaps))],2),max=round(max(gaps),2),jitter99=round(errors[int(.99*len(errors))],2))
    ok=rx['exact'] and echoes==list(range(rx['sent'])) and r.submitted==r.completed==len(stamps) and not r.skipped and q.pending==0
    after=diag()
    ok=ok and after.overwritten_bytes==before.overwritten_bytes and after.tx_rejected_bytes==before.tx_rejected_bytes
    print(json.dumps(dict(backend=backend,wait=wait,limit=limit,rate=rate,fps=fps,sec=sec,mode=mode,ok=ok,rx=rx,tx=tx,echoes=len(echoes),rxMatchesEcho=[i for i,t in got]==echoes,bytes=count,Bps=[round(a/b) if b else 0 for a,b in zip(count,dur)],totalBps=round(sum(count)/elapsed),elapsed=round(elapsed,4),cpuCorePct=round(cpu/elapsed*100,1),peakAck=peak,done=r.completed,dropped=q.rx_dropped-base.rx_dropped,health=x.health())),flush=True)
profiles={'compare':[(4000000,f,3) for f in (1000,2500)],'fast':[(4000000,1000,4)],'check':[(4000000,2500,10)],'sustain':[(4000000,1000,60,'rx')],'bulk':[(4000000,1000,5,m) for m in ('rx','tx','both')],'split':[(4000000,1000,2,m) for m in ('rx','tx')],'quick':[(r,1000,1.5) for r in (1000000,2000000,4000000)],'rs':[(4000000,0,4)],'check':[(0,100,.08)],'smoke':[(115200,500,1)],'scan':[(r,1000,4) for r in (0,115200,1000000,2000000,4000000)],'stress':[(4000000,f,4) for f in (1500,2000,2500,3000)],'long':[(4000000,1000,60)]}
cases=profiles[sys.argv[2]]
h=connect()
prev=c.c_ubyte()
try:
    ft('GetLatencyTimer',h,ref(prev));ft('SetLatencyTimer',h,1)
    ft('SetDataCharacteristics',h,8,0,0);ft('SetFlowControl',h,0,0,0)
    ft('SetTimeouts',h,50,1000);ft('SetRts',h);ft('ClrDtr',h);ft('SetUSBParameters',h,4096,4096)
    hub=XHub(allow_tx=True,transport=backend)
    with ThreadPoolExecutor(1) as pool,hub as x:
        assert x.link.usb_revision=='010d'
        orig=cfg();print(orig,flush=True)
        assert orig.serial_rate==115200 and orig.serial_format=='8N1'
        try:
            if cases[0][1]:cfg('can',1000000)
            for args in cases:trial(*args)
        finally:
            if sys.exc_info()[0]:
                time.sleep(.65)
                while x.recv(.04) is not None:pass
            time.sleep(.15)
            try:cfg('rs485',orig.serial_rate)
            finally:print('restored',cfg('can',orig.can_rate),flush=True)
            diag()
finally:
    ft('SetBaudRate',h,115200);ft('SetLatencyTimer',h,prev.value);ft('Close',h)
