"""Isolated V1.0 + candleLight test fixture. gs_usb 0.3.1, pyusb, libusb-package."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
import os,sys,time,struct
import libusb_package,usb.util,usb.core
from gs_usb.gs_usb import GsUsb
from gs_usb.gs_usb_frame import GsUsbFrame
from xhub_sdk import XHub,CanFrame,Ack,BusConfig
from xhub_probe import frame
from xhub_config import CAN_RATES
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('Only on an isolated fixture')
clock=time.perf_counter
def device(v,p,s):
    ds=list(libusb_package.find(find_all=True,idVendor=v,idProduct=p))
    assert len(ds)==1 and ds[0].serial_number==s
    return ds[0]
usb.util.dispose_resources(device(0x1209,1,os.environ['XHUB_SERIAL']))
def stats():
    h.link.send.put_nowait(frame(7))
    t,c,p=h.link.events.get(timeout=1)
    assert c==135,(c,p)
    return struct.unpack('<III3B',p)
def configure(rate=None):
    if rate:h.configure('can',rate)
    else:h.configure()
    v=h.recv(1)
    assert isinstance(v,BusConfig) and v.status==0 and (not rate or v.can_rate==rate),v
    return v

import threading,queue,statistics,json
def pkt(i):return struct.pack('<II',i,0xa5a55a5a^i)
def seq(b):
    i=int.from_bytes(b[:4],'little')
    assert b==pkt(i),b
    return i

import subprocess
from pathlib import Path

def report(sent,expected,received):
    idx=[i for i,t in received]
    delay=sorted((t-sent[i])*1000 for i,t in received)
    if not delay and not sent:return dict(fps=0,exact=True,sent=0,got=0)
    return dict(sent=len(sent),confirmed=len(expected),got=len(idx),fps=round(len(idx)/seconds),
                miss=len(set(expected)-set(idx)),extra=len(set(idx)-set(expected)),
                order=sum(a>b for a,b in zip(idx,idx[1:])),duplicate=len(idx)-len(set(idx)),
                exact=idx==expected,p99=round(delay[int(.99*len(delay))],3),worst=round(max(delay),3))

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
        due=start
        while clock()<start+seconds:
            if clock()<due:
                time.sleep(max(0,due-clock()))
            if clock()>=start+seconds:return
            i=len(sent)
            sent.append(clock())
            if target:due=max(due+1/target,sent[-1]+.75/target)
            yield 0x321,pkt(i)
    h.can_rx_stats()
    pre=h.recv()
    h.can_queue()
    base=h.recv()
    assert base.pending==0
    with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('standard_peer.py' if '--one-shot' in sys.argv else 'normal_peer.py')),'--isolated',str(peer)],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True) as proc:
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
        q=h.send_can_stream(monitored(),depth=depth,on_event=event)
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
    rx=report(other['sent'],list(range(len(other['sent']))),received)
    rx['matches_echo']=[i for i,t in received]==other['echoes']
    rx['echo_count']=len(other['echoes'])
    rx['echo_exact']=other['echoes']==list(range(len(other['sent'])))
    ok=(rx["echo_exact"] and tx['exact'] and rx['exact'] and rx['confirmed']==rx['sent'] and
        tx['sent']==q.completed-base.completed and q.rejected==base.rejected and
        q.failed==base.failed and pre.hw_overruns==after.hw_overruns and
        pre.dropped==after.dropped and not h.link.invalid and not h.link.drops)
    print(json.dumps(dict(one_shot="--one-shot" in sys.argv,passed=ok,target=target,peer=peer,depth=depth,seconds=seconds,tx=tx,rx=rx,
        combined=tx['fps']+rx['fps'],done=q.completed-base.completed,reject=q.rejected-base.rejected,
        failed=q.failed-base.failed,overrun=after.hw_overruns-pre.hw_overruns,dropped=after.dropped-pre.dropped,
        invalid=h.link.invalid,host_drop=h.link.drops)),flush=True)

seconds=float(sys.argv[2]) if len(sys.argv)>2 else 3
assert 1<=seconds<=60
with XHub(allow_tx=True) as h:
    assert h.link.usb_revision=='010a'
    original=configure()
    try:
        configure(1000000)
        for args in ([(-1,500,4),(-1,1000,4)] if "--rx-only" in sys.argv else [(0,500,4),(0,1000,4)]):
            run(*args)
    finally:
        print('restored',configure(original.can_rate),h.health())
