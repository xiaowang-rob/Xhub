from xhub_qt import *
from xhub_probe import decode
app=QApplication([])
w=Window()
w.link=Link()
w.link.online=True
w.link.usb_revision='010d'
w.connected=True
w.supported=True
w.can.actual_rate=1000000
w.can.enable(True)
w.can.ident.setText('321')
w.can.payload.setText('01 02')
assert w.can.hardware.isEnabled()
seen=[]
def step():
    dialog=app.activeModalWidget()
    try:
        buttons={b.text():b for b in dialog.findChildren(QPushButton)}
        for label,op in [('启动',1),('应用更新',2),('停止',4)]:
            assert buttons[label].isEnabled()
            buttons[label].click()
            _,pkt=w.link.send.get_nowait()
            cmd,p=decode(pkt)
            assert cmd==14 and p[0]==op
            tag=struct.unpack_from('<I',p,1)[0]
            w.ingest(clock(),142,struct.pack('<BBH5I',op,0,1000,tag,2,2,0,int(op!=4)))
            seen.append(op)
    finally:dialog.accept()
QTimer.singleShot(10,step)
w.can.hardware_dialog()
assert seen==[1,2,4] and not w.can.hw_reply
w.link.usb_revision='010c'
w.can.enable(True)
assert not w.can.hardware.isEnabled()
w.link=None
w.close()
print('periodic GUI checks passed')
