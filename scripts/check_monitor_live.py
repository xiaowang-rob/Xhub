"""Manual USB monitor bench check. Requires an idle bus and both SDK backends."""
import os, sys, subprocess, time, threading
from pathlib import Path
software = Path(__file__).resolve().parents[1] / "software"
sys.path[:0] = [str(software / "sdk"), str(software)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if len(sys.argv) == 1:
    sys.argv.extend(["sync", "async"])
from xhub_sdk import XHub,BusConfig
if sys.argv[1]=='owner':
 with XHub(transport=sys.argv[2]) as h:
  assert h.link.usb_revision in ('010e','0122','010f','0123')
  print(h.link.usb_revision,flush=True)
  stop=threading.Event()
  threading.Thread(target=lambda:(input(),stop.set()),daemon=True).start()
  end=time.monotonic()+22; count=0
  while not stop.is_set() and time.monotonic()<end:
   h.configure()
   e=h.recv(.5)
   assert isinstance(e,BusConfig) and not e.status,e
   count+=1
   time.sleep(.01)
  print(count,h.health(),flush=True)
 sys.exit(0)
from xhub_qt import QApplication,Window
app=QApplication([])
w=Window()
def wait(cond,t=4):
 end=time.monotonic()+t
 while time.monotonic()<end:
  app.processEvents()
  if cond():return
  time.sleep(.01)
 raise RuntimeError((w.status.text(),w.feedback.text(),w.details.text(),w.link and w.link.error))
for transport in sys.argv[1:]:
 p=subprocess.Popen([sys.executable,'-P',__file__,'owner',transport],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
 try:
  ready = p.stdout.readline().strip()
  assert ready in ('010e','0122','010f','0123')
  for j in range(2):
   w.connect_device()
   wait(lambda:w.connected and w.can.actual_rate and (ready in ("010e","010f") or w.typec_seen))
   assert w.service.read_only and not w.can.once.isEnabled() and not w.rs.apply.isEnabled()
   assert w.link.usb_revision == ready
   if ready in ("010e","010f"):
    assert not w.typec_seen and w.typec.isHidden()
    until=time.monotonic()+.65
    wait(lambda:time.monotonic()>=until)
    assert w.connected and not w.typec_seen
   else:
    a=w.typec_seen
    wait(lambda:w.typec_seen>a+.45)
   assert w.link.send.empty() and not w.link.invalid
   print(transport,j,w.status.text(),w.can.actual.text(),w.rs.actual.text(),w.typec.text(),flush=True)
   if j==0:w.disconnect()
 finally:
  print(p.communicate('exit\n',timeout=5)[0],p.returncode,flush=True)
 wait(lambda:w.link is None)
 print('exit',w.feedback.text(),flush=True)
 assert not p.returncode
with XHub() as h:
 h.configure();print('independent SDK restored',h.recv(.5))
w.close()

