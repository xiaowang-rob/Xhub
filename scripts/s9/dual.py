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
    if rate:
        deadline=clock()+1
        while not isinstance(v,BusConfig) and clock()<deadline:v=h.recv(.05)
    assert isinstance(v,BusConfig) and v.status==0 and (not rate or v.can_rate==rate),v
    return v

def pkt(i):return struct.pack('<II',i,0xa5a55a5a^i)
from contextlib import ExitStack
def run(target,c,u,depth):
    bad=[]
    rx={0x201:[],0x202:[]}
    def event(m):
        assert isinstance(m,CanFrame) and m.arbitration_id in rx and m.dlc==8,m
        seq,check=struct.unpack('<II',m.data)
        if seq^check!=0x51abcdef^m.arbitration_id:bad.append((m.arbitration_id,seq,check))
        rx[m.arbitration_id].append(seq)
    h.can_rx_stats()
    pre=h.recv(1)
    h.can_queue()
    base=h.recv(1)
    assert base.pending==0
    with ExitStack() as stack:
        peers={}
        for role,fps in zip('CU',(c,u)):
            proc=stack.enter_context(subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('dual_peer.py')),'--isolated',role,str(fps)],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True))
            peers[role]=proc
            assert proc.stdout.readline().strip()=='READY',role
        start=clock()+.15
        for proc in peers.values():
            proc.stdin.write(f'{start} {seconds}\n')
            proc.stdin.flush()
        time.sleep(max(0,start-clock()-.01))
        sent=0
        def frames():
            nonlocal sent
            due=start
            while target>=0 and clock()<start+seconds:
                if clock()<due:time.sleep(max(0,due-clock()))
                if clock()>=start+seconds:break
                if sent%32==0:assert all(p.poll() is None for p in peers.values())
                i=sent
                sent+=1
                if target:due=max(due+1/target,clock()+.75/target)
                yield 0x321,pkt(i)
        q=h.send_can_stream(frames(),depth=depth,batch_size=1 if target>0 else 8,on_event=event)
        while True:
            m=h.recv(.08)
            if m is None:
                if clock()<start+seconds:continue
                break
            event(m)
        data={}
        for role,p in peers.items():
            result=p.communicate(timeout=6)[0]
            assert p.returncode==0,role
            data[role]=json.loads(result)
    h.can_rx_stats()
    post=h.recv(1)
    expect=list(range(sent))
    x=dict(n=sent,fps=round(sent/seconds),done=q.completed-base.completed,
           overrun=post.hw_overruns-pre.hw_overruns,drop=post.dropped-pre.dropped,
           board=(post.buffered-pre.buffered)&0xffffffff,received=sum(map(len,rx.values())))
    ok=(sent==x['done'] and x['board']==x['received'] and not x['overrun'] and not x['drop']
        and q.failed==base.failed and q.rejected==base.rejected and not h.link.drops and not h.link.invalid)
    for role in 'CU':
        got=data[role]['got']
        x[role]=len(got)
        x[role+'_exact']=got==expect
        ok=ok and got==expect
    report=dict(target=target,c=c,u=u,seconds=seconds,depth=depth,X=x)
    for role,other,i in [('C','U',0x201),('U','C',0x202)]:
        d=data[role]
        e=d['echo']
        a=rx[i]
        b=data[other]['cross']
        expected=list(range(d['n']))
        report[role]=dict(submit=d['n'],echo=len(e),x=len(a),witness=len(b),same=e==a==b,
            only_witness=len(set(b)-set(a)),only_x=len(set(a)-set(b)),missing_all=len(set(expected)-set(a)-set(b)-set(e)),
            exact=e==a==b==expected)
        ok=ok and report[role]['exact']
    errors={'X':bad,'C':data['C']['bad'],'U':data['U']['bad']}
    report['bad']={k:[len(v),v[:3]] for k,v in errors.items()}
    report['passed']=ok and not any(errors.values())
    print(json.dumps(report),flush=True)
    if profile=='smoke':assert report['passed'] and sent and all(rx.values())

seconds=float(sys.argv[2])
profile=sys.argv[3]
assert 1<=seconds<=45
cases={
    'smoke':[(10,10,10,2)],
    'observe':[(0,1000,0,4)],
    'multi':[(0,500,100,4),(0,1000,100,6)],
    'receive':[(-1,5000,0,4),(-1,6500,0,4),(-1,8000,0,4)],
    'rxmax':[(-1,3500,100,4),(-1,4000,100,4)],
    'verify':[(0,0,0,12),(-1,2000,100,4)],
    'tx':[(0,0,0,d) for d in (4,6,8,12)],
}
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision=='010a'
    original=configure()
    try:
        configure(1000000)
        for args in cases[profile]:run(*args)
    finally:print('restored',configure(original.can_rate),h.health())
