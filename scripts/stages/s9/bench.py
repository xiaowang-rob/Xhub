"""Isolated XHub V1.0 and candleLight bench."""
import os
import sys, time, struct, json, subprocess
from pathlib import Path
import libusb_package, usb.util
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_sdk import XHub, CanFrame, BusConfig
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('Only on an isolated fixture')
clock=time.perf_counter
def device(v,p,s):
    ds=list(libusb_package.find(find_all=True,idVendor=v,idProduct=p))
    assert len(ds)==1 and ds[0].serial_number==s
    return ds[0]
usb.util.dispose_resources(device(0x1209,1,os.environ['XHUB_SERIAL']))
def configure(rate=None):
    if rate:h.configure('can',rate)
    else:h.configure()
    v=h.recv(1)
    assert isinstance(v,BusConfig) and v.status==0 and (not rate or v.can_rate==rate),v
    return v

def pkt(i):return struct.pack('<II',i,0xa5a55a5a^i)
def report(sent,expected,received):
    idx=[i for i,t in received]
    delay=sorted((t-sent[i])*1000 for i,t in received if i in sent) if isinstance(sent,dict) else sorted((t-sent[i])*1000 for i,t in received if i<len(sent))
    if not delay:return dict(fps=0,exact=not sent and not received,sent=len(sent),got=len(idx),miss=len(expected),order=0)
    return dict(sent=len(sent),confirmed=len(expected),got=len(idx),fps=round(len(idx)/seconds),
                miss=len(set(expected)-set(idx)),extra=len(set(idx)-set(expected)),
                order=sum(a>b for a,b in zip(idx,idx[1:])),duplicate=len(idx)-len(set(idx)),
                anomaly=[(k,i) for k,i in enumerate(idx) if k!=i][:3],exact=idx==expected,p99=round(delay[int(.99*len(delay))],3),worst=round(max(delay),3))

def run(target,peer,depth):
    received=[]
    sent=[]
    def event(m):
        assert isinstance(m,CanFrame) and m.arbitration_id==0x201 and m.dlc==8,m
        i,check=struct.unpack('<II',m.data)
        assert i^check==0x51abcdef
        received.append((i,m.timestamp))
    def frames():
        if target<0:return
        due=start+(.0005 if mode=="offset" else 0)
        while clock()<start+seconds:
            if clock()<due:
                time.sleep(max(0,due-clock()))
            if clock()>=start+seconds:return
            i=len(sent)
            sent.append(clock())
            if target:due=max(due+1/target,sent[-1]+.75/target)
            yield 0x321,pkt(i)
            if mode=="lockstep":
                deadline=clock()+0.025
                while len(received)<=i:
                    m=h.recv(max(0,deadline-clock()))
                    if m is None:return
                    event(m)
                if received[i][0]!=i:return
    h.can_rx_stats()
    pre=h.recv()
    h.can_queue()
    base=h.recv()
    assert base.pending==0
    with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('peer.py')),'--isolated',str(peer),str(rate),mode,str(inflight)],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True) as proc:
        assert proc.stdout.readline().strip()=='READY'
        start=clock()+.15
        proc.stdin.write(f'{start} {seconds}\n')
        proc.stdin.flush()
        time.sleep(max(0,start-clock()-.02))
        def monitored():
            for index,item in enumerate(frames()):
                if index%32==0 and proc.poll() is not None:
                    raise ConnectionError('peer exited')
                yield item
        q=h.send_can_stream(monitored(),depth=depth,batch_size=1 if target>0 else 8,on_event=event)
        while True:
            m=h.recv(.08)
            if m is None:break
            event(m)
        res=proc.communicate(timeout=5)[0]
        assert proc.returncode==0
        other=json.loads(res)
    h.can_rx_stats()
    after=h.recv()
    tx=report(sent,list(range(len(sent))),other['got'])
    submissions=other['sent']
    expected=list(range(len(sent) if mode in ('reply','lockstep') else len(submissions)))
    stamps=dict(submissions)
    rx=report(stamps,expected,received)
    if len(stamps)!=len(submissions):rx['p99']=rx['worst']=None
    rx['sent']=len(submissions)
    rx['submitted_exact']=sorted(i for i,t in submissions)==expected
    rx['matches_echo']=[i for i,t in received]==other['echoes']
    rx['echo_count']=len(other['echoes'])
    rx['echo_exact']=other['echoes']==expected
    ok=(rx["submitted_exact"] and rx["echo_exact"] and tx['exact'] and rx['exact'] and rx['confirmed']==rx['sent'] and
        tx['sent']==q.completed-base.completed and q.rejected==base.rejected and
        q.failed==base.failed and pre.hw_overruns==after.hw_overruns and
        pre.dropped==after.dropped and not h.link.invalid and not h.link.drops)
    rtt=None
    if mode in ("reply","lockstep"):
        ok=ok and len(sent)==len(received) and sent[-1]>=start+seconds-.025
        if ok:rtt=report(sent,list(range(len(sent))),received)['p99']
    print(json.dumps(dict(backend=backend,board_rx=(after.buffered-pre.buffered)&0xffffffff,inflight=inflight,over_1ms=sum(t-sent[i]>.001 for i,t in received) if rtt else None,rtt_max_ms=round(max((t-sent[i])*1000 for i,t in received),3) if rtt else None,rtt99=rtt,rate=rate,mode=mode,passed=ok,target=target,peer=peer,depth=depth,seconds=seconds,tx=tx,rx=rx,
        combined=tx['fps']+rx['fps'],done=q.completed-base.completed,reject=q.rejected-base.rejected,
        failed=q.failed-base.failed,overrun=after.hw_overruns-pre.hw_overruns,dropped=after.dropped-pre.dropped,
        invalid=h.link.invalid,host_drop=h.link.drops)),flush=True)

seconds=float(sys.argv[2]) if len(sys.argv)>2 else 3
assert 1<=seconds<=60
rate=1000000
inflight=32
profile=sys.argv[3]
cases={
    'solo':[('sync','free',-1,r) for r in (1000,2000,3000,4000)],
    'delay':[('sync','us'+str(x),0,4) for x in (0,20,40,60,80,100,120)],
    'baseline':[('sync',x,0,4) for x in ('free','edge','edge','free')],
    'compare':[(x,'free',0,4) for x in ('sync','async','async','sync')],
    'fixed':[(x,'free',1000,4) for x in ('sync','async','async','sync')],
    'limit':[(x,'free',0,d) for d in (4,8) for x in ('sync','async')],
}
for backend,mode,target,depth in cases[profile]:
    hub=XHub(allow_tx=True)
    if backend=='async':
        from async_link import attach
        attach(hub)
    with hub as h:
        assert h.link.usb_revision=='010a'
        original=configure()
        try:
            configure(rate)
            run(target,depth if target<0 else 1000,4 if target<0 else depth)
        finally:
            print('restored',configure(original.can_rate),h.health(),flush=True)
