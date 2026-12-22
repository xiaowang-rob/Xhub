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
def dist(ts):
    a=sorted(v*1000 for v in ts)
    return [round(a[int(len(a)*p)],4) for p in (.5,.99)]+[round(a[-1],4),sum(t>1 for t in a)]

def run(seconds, style):
    def unexpected(event):
        raise RuntimeError(event)
    h.can_rx_stats()
    pre=h.recv()
    h.can_queue()
    base=h.recv()
    assert base.pending==0
    writes.clear()
    begin,rx,end=[],[],[]
    with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('peer8.py')),'--isolated','2000','1000000','lockstep'],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True) as proc:
        assert proc.stdout.readline().strip()=='READY'
        start=clock()+.12
        proc.stdin.write(f'{start} {seconds}\n')
        proc.stdin.flush()
        time.sleep(max(0,start-clock()))
        cpu=time.process_time()
        due=start
        while clock()<start+seconds:
            i=len(begin)
            if i%32==0 and proc.poll() is not None:raise ConnectionError('peer exited')
            expected=struct.pack('<II',i,0x51abcdef^i)
            def match(m):
                return m.arbitration_id==0x201 and not m.extended and not m.remote and m.data==expected
            begin.append(clock())
            m=h.request_can(0x321,pkt(i),match=match,on_event=unexpected,timeout=.05)
            end.append(clock())
            rx.append(m.timestamp)
            if style=='spin':
                due=max(due+.001,begin[-1]+.00075)
                while clock()<due:pass
            if style=='absolute':
                due=max(due+.001,begin[-1]+.00075)
                left=due-clock()
                if left>0:time.sleep(left)
            if style=='paced':
                left=begin[-1]+.001-clock()
                if left>0:time.sleep(left)
        usage=round(100*(time.process_time()-cpu)/(clock()-start),1)
        out=proc.communicate(timeout=5)[0]
        assert proc.returncode==0
        peer=json.loads(out)
    n=len(begin)
    tx=list(writes)
    assert h.recv(.05) is None
    h.can_queue()
    q=h.recv()
    h.can_rx_stats()
    post=h.recv()
    seq=list(range(n))
    assert [i for i,t in peer['got']]==[i for i,t in peer['sent']]==peer['echoes']==seq
    assert len(tx)==n and q.completed-base.completed==n and not q.pending
    assert q.failed==base.failed and q.rejected==base.rejected and not h.link.invalid and not h.link.drops
    assert pre.dropped==post.dropped and pre.hw_overruns==post.hw_overruns
    got=[t for i,t in peer['got']]
    sent=[t for i,t in peer['sent']]
    stamps=[begin,tx,got,sent,rx,end]
    stages={k:dist(y-x for x,y in zip(a,b)) for k,a,b in zip(['dispatch','outbound','peer','inbound','delivery'],stamps,stamps[1:])}
    print(json.dumps(dict(style=style,cpu_core_pct=usage,period=dist(b-a for a,b in zip(begin,begin[1:])),n=n,hz=round(n/(end[-1]-start)),rtt=dist(b-a for a,b in zip(begin,end)),stages=stages)),flush=True)

writes=[]
def trace(write):
    def timed(data):
        writes.append(clock())
        return write(data)
    return original_loop(timed)
seconds=int(sys.argv[2])
assert 1<=seconds<=60
hub=XHub(allow_tx=True)
original_loop=hub.link._tx_loop
hub.link._tx_loop=trace
with hub as h:
    assert h.link.usb_revision=='010a'
    initial=configure()
    try:
        configure(1000000)
        for style in sys.argv[3:] or ('absolute','spin','fast'):run(seconds,style)
    finally:
        print('restored',configure(initial.can_rate),h.health())
