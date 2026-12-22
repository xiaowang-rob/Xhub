"""Replay 8640 frames/s in virtual 20 ms ticks, no USB connection."""
import sys, json, struct, time
from pathlib import Path
sdk=Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'
if sdk.is_dir():sys.path.insert(0,str(sdk))
from xhub_qt import QApplication,Window,Link,Qt,clock
app=QApplication([])
w=Window()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.show()
w.tick.stop()
w.link=Link()
b=w.can
for ids in (8,2048):
    b.clear()
    resets=[]
    b.model.modelReset.connect(lambda:resets.append(1))
    t0=clock()
    drains=[]
    renders=[]
    for step in range(500):
        for i in range(step*8640//50,(step+1)*8640//50):
            t=t0+(i//24)*24/8640+(i%24)*.000004
            w.link._publish(t,0x91,struct.pack('<BIBII',0,i%ids,8,i,0))
        start=clock()
        w.drain_events()
        drains.append((clock()-start)*1000)
        if step%5==4:
            start=clock()
            b.refresh(t0+(step+1)*.02)
            app.processEvents()
            renders.append((clock()-start)*1000)
    assert b.total==86400 and not w.link.drops and len(b.history)==5000 and len(b.model.rows)==ids
    print(json.dumps(dict(ids=ids,n=b.total,hz=b.model.rows[0][7],expected=8640/ids,
        resets=len(resets),drain_p99_ms=round(sorted(drains)[494],3),refresh_p95_ms=round(sorted(renders)[94],3))))
    b.model.modelReset.disconnect()
w.link=None
w.close()
