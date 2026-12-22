from xhub_qt import *
app=QApplication([])
w=Window()
w.tick.stop()
b=w.can
t=clock()
def add(ts,i=1):
    b.record_can(ts,'RX',i,b'abc',3,'标准')
for j in range(540):
    add(t+(j//3)/360+(j%3)*.000002)
b.refresh(t+.5)
assert abs(float(b.model.rows[0][7])-1080)<10
b.table.selectRow(0)
add(t+.501)
b.refresh(t+.51)
assert b.table.selectionModel().selectedRows()[0].row()==0
b.pause.setChecked(True)
b.freeze()
add(t+.6,2)
b.refresh(t+.7)
assert len(b.model.rows)==1
b.pause.setChecked(False)
b.freeze()
b.refresh(t+.7)
assert len(b.model.rows)==2
b.refresh(t+3)
assert all(r[7]=='0.0' for r in b.model.rows)
b.filter.setText('002')
b.refresh(t+3)
assert len(b.model.rows)==1
b.filter.clear()
b.mode.setCurrentIndex(1)
b.refresh(t+3)
assert len(b.model.rows)==542
b.mode.setCurrentIndex(0)
b.clear()
add(t)
add(t+4)
b.refresh(t+4.2)
assert b.model.rows[0][6]=='4000.00'
b.clear()
b.refresh(t+5)
assert not b.model.rows
w.close()
print('S10 display checks passed')
