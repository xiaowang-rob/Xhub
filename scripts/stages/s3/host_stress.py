"""Offline full USB decoder -> host link -> Qt model load and scheduler test."""
import sys,struct,time,statistics,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_qt import *
from xhub_monitor import Stream
app=QApplication([])
app.setStyle('Fusion')
w=Window()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.show()
app.processEvents()
for ids in (8,2048):
    blobs=[frame(17|128,struct.pack('<BIBQ',0,i%ids,8,i)) for i in range(60000)]
    raw=b''.join(blobs)
    stream=Stream()
    link=Link()
    w.can.clear()
    ts=clock()
    start=clock()
    refresh=[]
    threshold=1000
    for offset in range(0,len(raw),64):
        for cmd,p in stream.feed(raw[offset:offset+64]):
            link._publish(ts,cmd,p)
            ts+=.0001
        if link.events.qsize()>=200 or offset+64>=len(raw):
            while not link.events.empty():w.ingest(*link.events.get_nowait())
            if w.can.total>=threshold:
                threshold+=1000
                a=clock()
                w.can.refresh(ts)
                app.processEvents()
                refresh.append((clock()-a)*1000)
    assert w.can.total==60000 and not stream.invalid and not link.drops
    print('host ids',ids,'fps',round(w.can.total/(clock()-start)),'refresh median ms',round(statistics.median(refresh),2),'max',round(max(refresh),2),'rows',len(w.can.model.rows),flush=True)
w.close()
for period in (10,20,50,100):
    w=Window()
    w.link=Link()
    w.link.online=True
    w.can.enable(True)
    w.tick.stop()
    w.can.interval.setValue(period)
    w.can.payload.setText('00 11 22 33 44 55 66 77')
    start=clock()
    w.can.cycle()
    next_poll=start+.020
    sent=0
    while clock()-start<1.01:
        t=clock()
        if not w.link.send.empty():
            w.link.send.get()
            sent+=1
            due=t+.001
        if sent>w.can.tx+w.link.events.qsize() and t>=due:
            w.link._publish(t,0x86,b'\1')
        if t>=next_poll:
            next_poll+=.02
            while not w.link.events.empty():w.ingest(*w.link.events.get())
        app.processEvents()
        time.sleep(.0005)
    print('period ms',period,'sent',sent,'active',w.can.timer.isActive(),'acked',w.can.tx,flush=True)
    w.link=None
    w.close()
