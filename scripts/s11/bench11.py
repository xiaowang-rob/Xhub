"""Original isolated three-node test only. Both adapters observe."""
import os
import sys,subprocess,json,csv,time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
sdk=Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'
if sdk.is_dir():sys.path.insert(0,str(sdk))
import libusb_package,usb.util
from xhub_qt import QApplication,Window,Qt,Capture,clock,can_tx
from xhub_sdk import XHub,BusConfig
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated fixture only')
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
app=QApplication([])
w=Window()
w.tick.stop()
b=w.can
with XHub(allow_tx=True) as h, TemporaryDirectory() as tmp, ExitStack() as stack:
    h.configure()
    cfg=h.recv()
    assert isinstance(cfg,BusConfig) and cfg.can_rate==1000000 and h.link.usb_revision=='010a'
    h.can_queue()
    q=h.recv()
    assert not q.pending
    peers=[]
    for role in 'CU':
        p=stack.enter_context(subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('observer.py')),'--isolated',role,'0'],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True))
        peers.append(p)
        assert p.stdout.readline().strip()=='READY'
    start=clock()+.1
    for p in peers:
        p.stdin.write(f'{start} 5\n')
        p.stdin.flush()
    time.sleep(max(0,start-clock()))
    w.link=h.link
    w.connected=True
    b.enable(True)
    b.actual_rate=cfg.can_rate
    path=Path(tmp)/'test.csv'
    b.capture=Capture(path)
    jobs=[]
    for i,period in zip((0x321,0x322,0x323),(.01,.02,.05)):
        data=bytes([i&255])*8
        jobs.append((can_tx(i,data),i,data,period))
    try:
        b.start_jobs(jobs)
        next_refresh=start
        while clock()<start+4:
            app.processEvents()
            w.drain_events()
            if clock()>=next_refresh:
                b.refresh(clock())
                next_refresh+=.1
            time.sleep(.0005)
        b.stop()
        time.sleep(.08)
        w.drain_events()
    finally:
        b.stop()
        b.finish_log()
        w.link=None
    recorded=[int(r[2],16) for r in list(csv.reader(path.read_text(encoding='utf-8-sig').splitlines()))[1:]]
    observed=[json.loads(p.communicate(timeout=5)[0]) for p in peers]
    h.can_queue()
    after=h.recv()
    assert recorded==observed[0]==observed[1] and len(recorded)==after.completed-q.completed==b.tx
    assert set(recorded)=={0x321,0x322,0x323} and not b.pending and not b.rejected and not after.pending
    print(json.dumps(dict(ids={hex(i):recorded.count(i) for i in sorted(set(recorded))},csv=len(recorded),skipped=b.skipped,load=b.load.text(),health=h.health()),ensure_ascii=False))
w.close()
