from xhub_qt import *
from tempfile import TemporaryDirectory
from xhub_can import match_filter,frame_bits

app=QApplication([])
w=Window()
w.tick.stop()
w.link=Link()
w.link.online=True
w.connected=True
w.supported=True
b=w.can
b.enable(True)
b.actual_rate=1000000
jobs=[(can_tx(i,b'\x01'),i,b'\x01',.01) for i in range(1,9)]
b.start_jobs(jobs)
assert len(b.pending)==8 and w.link.send.get_nowait()[1]==b''.join(j[0] for j in jobs)
for _ in jobs:b.ack(clock(),True)
assert b.tx==8 and not b.pending
w.navigate(1)
assert not b.jobs and not b.timer.isActive()
w.navigate(0)
b.start_jobs(jobs[:1])
b.ack(clock(),False)
assert not b.jobs and b.rejected==1
def fill_dialog():
    dialog=app.activeModalWidget()
    fields=dialog.findChildren(QLineEdit)
    fields=[f for f in fields if not isinstance(f.parent(),QSpinBox)]
    if len(fields)!=16:
        dialog.reject()
        return
    fields[0].setText('321')
    fields[1].setText('AA BB')
    fields[2].setText('322')
    for button in dialog.findChildren(QPushButton):
        if button.text()=='启动发送':
            button.click()
            return
    dialog.reject()
QTimer.singleShot(0,fill_dialog)
b.edit_tasks()
assert len(b.jobs)==2 and len(b.pending)==2
b.multi.click()
assert not b.timer.isActive()
b.ack(clock(),True)
b.ack(clock(),True)
b.clear()
t=clock()
with TemporaryDirectory() as folder:
    path=Path(folder)/'capture.csv'
    log=b.capture=Capture(path)
    try:
        b.filter.setText('RX ID:123,200-2FF AA BB')
        b.pause.setChecked(True)
        for n in range(12000):
            b.record_can(t+n*.0001,'RX',0x123+n%2,b'\xaa\xbb',2,'标准')
            if n==2000:b.clear()
        b.pause.setChecked(False)
        b.refresh(t+1.2)
        assert len(b.model.rows)==1 and len(b.history)==5000
        assert b.load_bits==sum(frame_bits(0x123+n%2,b"\xaa\xbb",2) for n in range(2001,12000))
    finally:
        b.finish_log()
    assert log.count==12000 and not log.error
    with open(path,encoding='utf-8-sig',newline='') as f:
        rows=list(csv.reader(f))
        assert len(rows)==12001 and float(rows[1][0])<=float(rows[-1][0])
    try:Capture(path)
    except FileExistsError:pass
    else:raise AssertionError('overwrote capture')
    b.refresh(t+3)
    assert b.load_bits==0
b.filter.setText('ID:XXX')
b.refresh(t+4)
assert not b.model.rows
assert not match_filter('TX ID:123')(['','RX','123'])
assert match_filter('TX ID:1FF-201')(['','TX','200'])
w.link=None
w.close()
print('S11 checks passed')
