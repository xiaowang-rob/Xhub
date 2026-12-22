import sys,subprocess,os,time,gzip,csv,usb.util,libusb_package
from pathlib import Path
from xhub_qt import QApplication,Window,QDialog,QPushButton,QLineEdit,QTimer
from xhub_sdk import XHub
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated only')
d,=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert d.serial_number==os.environ['XHUB_SERIAL'] and d.bcdDevice==0x10d
usb.util.dispose_resources(d)
app=QApplication([])
w=Window()
def wait_for(pred):
    end=time.perf_counter()+3
    while not pred():
        app.processEvents()
        time.sleep(.005)
        assert time.perf_counter()<end
with subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('capture.py')),'--isolated','live'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
    assert proc.stdout.readline().strip()=='READY'
    try:
        w.connect_device()
        wait_for(lambda:w.connected and not w.waiting and w.can.actual_rate)
        assert w.can.actual_rate==500000 and w.link.usb_revision=='010d'
        w.can.rate.setCurrentIndex(w.can.rates.index(1000000))
        w.configure(w.can)
        wait_for(lambda:not w.waiting and w.can.actual_rate==1000000)
        w.can.ident.setText('321')
        w.can.payload.setText('11 22')
        assert w.can.hardware.isEnabled()
        responses=[]
        def run():
            dialog=app.activeModalWidget()
            original=w.can.hw_reply
            def observe(r):
                responses.append(r)
                original(r)
            w.can.hw_reply=observe
            b={i.text():i for i in dialog.findChildren(QPushButton)}
            b['启动'].click()
            def update():
                edits=dialog.findChildren(QLineEdit)
                next(i for i in edits if i.text()=='11 22').setText('aa bb')
                b['应用更新'].click()
            QTimer.singleShot(750,update)
            QTimer.singleShot(1400,b['停止'].click)
            QTimer.singleShot(1650,dialog.accept)
        QTimer.singleShot(30,run)
        QTimer.singleShot(3500,lambda:app.activeModalWidget() and app.activeModalWidget().reject())
        w.can.hardware_dialog()
        print('ops',[r.op for r in responses])
        assert responses[-1].op==4 and not responses[-1].active and all(r.status==0 for r in responses)
        assert 2 in [r.op for r in responses] and len(responses)>7
    finally:
        w.close()
        time.sleep(.65)
        with XHub(allow_tx=True) as h:
            h.can_periodic(0)
            r=h.recv()
            print('final',r)
            assert not r.active
            h.configure('can',500000)
            cfg=h.recv()
            print('restored',cfg)
            assert cfg.can_rate==500000
        print(proc.communicate('stop\n',timeout=6))
with gzip.open('live.csv.gz','rt') as f:rows=list(csv.DictReader(f))
values=[v['data'] for v in rows]
assert values==sorted(values) and set(values)=={'1122','aabb'}
assert len(rows)==r.completed
print('Live UI verified',len(rows))
