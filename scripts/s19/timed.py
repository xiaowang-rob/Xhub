import os
import csv,gzip,math
import sys,time,struct,subprocess,random,json
from contextlib import nullcontext
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ftdi import *
import usb.util,libusb_package
from xhub_sdk import XHub,CanFrame,BusConfig,SerialChunk,Ack
from xhub_probe import rs485_tx
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated fixture only')
backend=sys.argv[3]
assert backend in ('sync','async')
wait=1
limit=800
strategy=sys.argv[4]
assert strategy in ('phase','pair','base','timer')
limit=int(sys.argv[6])
window=int(sys.argv[7])
peermax=int(sys.argv[8])
assert 0<=peermax<=3000
assert window in (1,2,4)
assert limit in (249,400,498,800)
tag=sys.argv[5]
assert tag.isalnum()
writes=[];rtimes=[]
def instrument(link):
    original=link._tx_loop
    def loop(write):
        def timed(packet):
            if packet[2]!=6:
                if packet[2]!=5:return write(packet)
                a=clock()
                write(packet)
                rtimes.append(clock()-a)
                return
            a=clock()
            write(packet)
            b=clock()
            assert len(packet)%18==0
            for off in range(0,len(packet),18):
                writes.append((struct.unpack_from('<I',packet,off+8)[0],a,b))
        original(timed)
    link._tx_loop=loop
def us(v):
    a=sorted(v)
    return [round(a[math.ceil(len(a)*p)-1]*1e6,1) for p in (.5,.99,1)] if a else []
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
    writes.clear();rtimes.clear();acktime=[];plans=[];skipped=0;batched=0
    sent=[];got=[];acks={'can':0,'rs485':0};count=[0,0];dur=[0.,0.]
    rng=random.Random(16)
    size=800
    rs=bytearray();out=bytearray()
    def pump(t):
        for e in x.recv_many(512,timeout=t):
            if isinstance(e,CanFrame):
                i,v=struct.unpack('<II',e.data)
                assert e.arbitration_id==0x201 and i^v==0x51abcdef,e
                got.append((i,e.timestamp))
            elif isinstance(e,Ack):
                assert e.queued,e
                acks[e.bus]+=1
                if e.bus=='can':acktime.append(e.timestamp)
            elif isinstance(e,SerialChunk):rs.extend(e.data)
            else:raise ValueError(e)
    with (subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('peer_wait.py')),'--isolated',str(min(fps,peermax)),'1000000','free','32'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) if fps else nullcontext()) as p:
        if fps:assert p.stdout.readline().strip()=='READY'
        start=clock()+.1
        if fps:p.stdin.write(f'{start} {sec}\n');p.stdin.flush()
        origin=due=start+.45/fps
        time.sleep(.099)
        cpu=time.process_time()
        direction=int(mode=='tx');active=False;blocks=0;peak=0
        while clock()<start+sec or active:
            now=clock()
            if now<start:continue
            assert now<start+sec+1 and (not fps or p.poll() is None),(len(rs),len(out),count)
            if fps and now>=due and now<start+sec and len(sent)-acks['can']<window:
                i=len(sent)
                if strategy!='base' and now-due>=.003:
                    drop=int((now-due)*fps)
                    skipped+=drop;due+=drop/fps
                n=2 if strategy=='pair' and now-due>=1/fps and i-acks['can']<=window-2 else 1
                batched+=int(n>1)
                for k in range(n):
                    plans.append(due+k/fps)
                    sent.append(now)
                if n==1:x.send_can(0x321,struct.pack('<II',i,i^0xa5a55a5a),ttl=.5)
                else:
                    from xhub_probe import can_tx
                    x._enqueue(b''.join(can_tx(0x321,struct.pack('<II',j,j^0xa5a55a5a)) for j in (i,i+1)),.5)
                if strategy=='base':due=max(due+1/fps,now+.75/fps)
                else:due=origin+(len(sent)+skipped)/fps
            if rate and not active and now<start+sec:
                data=rng.randbytes(size)
                begin=clock();active=True;j=0
                if not direction:future=pool.submit(write,data)
            if active and direction and j<size and blocks==acks['rs485']:
                group=data[j:j+limit]
                blocks+=x.write_rs485_batch(group,ttl=.5)
                j+=len(group)
            if strategy=='timer':
                if x.link.events.empty() and due>clock():
                    time.sleep(min(.00010,max(0,due-clock())))
                pump(0)
            else:pump(.00015 if not direction else .00012)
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
        elapsed=clock()-start
        cpu=time.process_time()-cpu
        while clock()<start+sec+.15:pump(.003)
        other=json.loads(p.communicate(timeout=4)[0]) if fps else dict(got=[],sent=[],echoes=[])
        assert not fps or not p.returncode
    assert not rs and not read() and blocks==acks['rs485']
    x.can_queue();q=x.recv()
    rx=stats([t for i,t in other['sent']],got)
    tx=stats(sent,other['got'])
    echoes=other['echoes']
    ok=rx['exact'] and tx['exact'] and echoes==list(range(rx['sent'])) and q.completed-base.completed==len(sent)==acks['can'] and q.pending==0
    assert [i for i,a,b in writes]==list(range(len(sent))) and len(sent)==len(acktime)
    arrival=dict(other['got'])
    et={int(k):v for k,v in other['echo_times'].items()}
    missing=sorted(set(range(len(other['sent'])))-set(echoes))
    rxidx={i for i,t in got}
    reused=[i for i,t in other['sent'] if i>=8 and i-8 in et and et[i-8]>t]
    order=[i for i,t in other['got']]
    reorder=[(k,i) for k,i in enumerate(order) if k!=i]
    intervals=[(arrival[i]-arrival[i-1]) for i in range(1,len(sent)) if i in arrival and i-1 in arrival]
    trace=tag+str(rate)+'x'+str(fps)
    with gzip.open(trace+'.csv.gz','wt',newline='') as f:
        w=csv.writer(f);w.writerow(['seq','planned','submit','write_begin','write_end','ack','peer_rx'])
        for i,a,b in writes:w.writerow([i,plans[i],sent[i],a,b,acktime[i],arrival.get(i)])
    with gzip.open(trace+'peer.csv.gz','wt',newline='') as f:
        w=csv.writer(f);w.writerow(['seq','submit','echo','xhub_rx'])
        rxmap=dict(got)
        for i,t in other['sent']:w.writerow([i,t,et.get(i),rxmap.get(i)])
    timing=dict(peerfps=min(fps,peermax),window=window,wrong_order=len(reorder),examples=reorder[:10],unique=len(arrival),rsusb=us(rtimes),strategy=strategy,trace=trace,skipped=skipped,paired=batched,missing=missing,missingReceived=sum(i in rxidx for i in missing),reuseLate=len(reused),
        scheduler=us([t-p for t,p in zip(sent,plans)]),queue=us([a-sent[i] for i,a,b in writes]),
        usb=us([b-a for i,a,b in writes]),ack=us([acktime[i]-a for i,a,b in writes]),
        end=us([t-sent[i] for i,t in other['got']]),gap=us(intervals),
        jitter=us([abs(t-1/fps) for t in intervals]),echo=us([et[i]-t for i,t in other['sent'] if i in et]))
    after=diag()
    ok=ok and after.overwritten_bytes==before.overwritten_bytes and after.tx_rejected_bytes==before.tx_rejected_bytes
    print(json.dumps(dict(timing=timing,backend=backend,wait=wait,limit=limit,rate=rate,fps=fps,sec=sec,mode=mode,ok=ok,rx=rx,tx=tx,echoes=len(echoes),rxMatchesEcho=[i for i,t in got]==echoes,bytes=count,Bps=[round(a/b) if b else 0 for a,b in zip(count,dur)],totalBps=round(sum(count)/elapsed),elapsed=round(elapsed,4),cpuCorePct=round(cpu/elapsed*100,1),peakAck=peak,done=q.completed-base.completed,dropped=q.rx_dropped-base.rx_dropped,health=x.health())),flush=True)
profiles={'verify':[(0,1000,2),(4000000,1000,2)],'dual':[(4000000,f,4) for f in (1000,3000)],'probe':[(0,1000,1)],'matrix':[(r,f,4) for r in (0,4000000) for f in (1000,3000)],'stress':[(4000000,3000,8)],'long':[(4000000,3000,60)],'steady':[(4000000,1000,15)]}
cases=profiles[sys.argv[2]]
h=connect()
prev=c.c_ubyte()
try:
    ft('GetLatencyTimer',h,ref(prev));ft('SetLatencyTimer',h,1)
    ft('SetDataCharacteristics',h,8,0,0);ft('SetFlowControl',h,0,0,0)
    ft('SetTimeouts',h,50,1000);ft('SetRts',h);ft('ClrDtr',h);ft('SetUSBParameters',h,4096,4096)
    hub=XHub(allow_tx=True,transport=backend)
    instrument(hub.link)
    with ThreadPoolExecutor(1) as pool,hub as x:
        assert x.link.usb_revision=='010c'
        orig=cfg();print(orig,flush=True)
        assert orig.serial_rate==115200 and orig.serial_format=='8N1'
        try:
            if cases[0][1]:cfg('can',1000000)
            for args in cases:trial(*args)
        finally:
            time.sleep(.15)
            try:cfg('rs485',orig.serial_rate)
            finally:print('restored',cfg('can',orig.can_rate),flush=True)
            diag()
finally:
    ft('SetBaudRate',h,115200);ft('SetLatencyTimer',h,prev.value);ft('Close',h)
