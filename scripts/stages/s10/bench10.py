"""Hardware regression. Run only on the isolated S9 three-node bench."""
import os
import time,subprocess,sys,json,struct
from pathlib import Path
from contextlib import ExitStack
import libusb_package,usb.util
base=Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'
if base.is_dir():sys.path.insert(0,str(base))
from xhub_qt import QApplication,Window,Qt
from xhub_sdk import XHub,CanFrame,BusConfig
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated fixture only')
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
clock=time.perf_counter
app=QApplication([])
w=Window()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.tick.stop()
w.show()
with XHub() as h:
    h.configure()
    cfg=h.recv()
    assert isinstance(cfg,BusConfig) and cfg.can_rate==1000000 and h.link.usb_revision=='010a'
    for gui in (False,True):
        h.can_rx_stats()
        pre=h.recv()
        with ExitStack() as stack:
            peers=[]
            for role,fps in [('C',2500),('U',0)]:
                p=stack.enter_context(subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve().parent.parent/'s9/dual_peer.py'),'--isolated',role,str(fps)],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True))
                peers.append(p)
                assert p.stdout.readline().strip()=='READY'
            start=clock()+.15
            for p in peers:
                p.stdin.write(f'{start} 5\n')
                p.stdin.flush()
            received=[]
            if gui:
                w.can.clear()
                w.link=h.link
                original=w.ingest
                def ingest(t,c,p):
                    assert c==0x91 and struct.unpack_from('<BIB',p)==(0,0x201,8)
                    received.append(struct.unpack_from('<II',p,6))
                    original(t,c,p)
                w.ingest=ingest
            next_render=start
            while clock()<start+5.2:
                time.sleep(.02 if gui else .005)
                if gui:
                    w.drain_events()
                    if clock()>=next_render:
                        w.can.refresh(clock())
                        app.processEvents()
                        next_render+=.1
                else:
                    for m in h.recv_many(256,timeout=0):
                        assert isinstance(m,CanFrame) and m.arbitration_id==0x201
                        received.append(struct.unpack('<II',m.data))
            if gui:
                w.link=None
                w.ingest=original
                assert w.can.total==len(received)
            results=[json.loads(p.communicate(timeout=5)[0]) for p in peers]
            assert all(p.returncode==0 for p in peers)
        h.can_rx_stats()
        post=h.recv()
        source,witness=results
        assert received and all((seq^check)==(0x51abcdef^0x201) for seq,check in received)
        assert [seq for seq,check in received]==source['echo']==witness['cross']
        assert post.buffered-pre.buffered==len(received) and pre.hw_overruns==post.hw_overruns and pre.dropped==post.dropped
        assert not h.link.invalid and not h.link.drops
        print(json.dumps(dict(gui=gui,submitted=source['n'],observed=len(received),xhub_loss_vs_echo=0,health=h.health())),flush=True)
w.close()
