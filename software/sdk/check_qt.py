from xhub_qt import *
app=QApplication([])
app.setStyle('Fusion')
w=Window()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.show()
w.link=Link()
w.link.online=True
w.supported=True
assert version.V['tool'] in w.windowTitle()
for rev,expected in [('010d','向下兼容'),('0120','版本匹配'),('ffff','兼容性未知')]:
    w.link.usb_revision=rev
    w.ingest(clock(),0x82,bytes([1,0]))
    assert expected in w.details.text()
for rev,enabled in [('010c',False),('010d',True),('0120',True)]:
    w.link.usb_revision=rev
    w.can.enable(True)
    assert w.can.hardware.isEnabled()==enabled
w.link.usb_revision='0121'
w.ingest(clock(),0x8f,bytes([5]))
assert '1.5 A' in w.typec.text() and '已使能' in w.typec.text()
w.ingest(clock(),0x8f,bytes([10]))
assert '默认电流' in w.typec.text() and '故障' in w.typec.text()
w.applied(config_reply(0,bytes.fromhex('00 20 a1 07 00 00 c2 01 00 00')))
for b in w.buses:
    b.enable(True)
w.rs.mode.setCurrentIndex(2)
w.rs.fill()
assert w.rs.build()[2]==bytes.fromhex('010300000001840A')
w.rs.cycle()
assert w.rs.timer.isActive()
w.ingest(clock(),0x85,b'\1')
w.navigate(0)
assert not w.rs.timer.isActive()
w.can.payload.setText('ab cd')
w.can.cycle()
w.ingest(clock(),0x86,b'\0')
assert not w.can.timer.isActive()
w.can.rate.setCurrentIndex(2)
w.configure(w.can)
assert w.waiting and not w.can.once.isEnabled()
w.ingest(clock(),0x8a,struct.pack('<BIIB',0,50000,115200,2))
assert w.can.once.isEnabled() and w.rs.fmt.currentText()=='8O1'
w.rs.mode.setCurrentIndex(1)
parts='中文'.encode()
w.rs.receive(clock(),parts[:2]);w.rs.receive(clock(),parts[2:])
assert ''.join(r[-1] for r in w.rs.history)=='中文'
w.can.clear()
for i in range(10000):w.can.record_can(clock(),'RX',i%8,b'00',2,'标准')
w.can.refresh(clock())
assert len(w.can.model.rows)==8 and len(w.can.history)==5000
w.navigate(1)
w.change_theme()
w.rs.mode.setCurrentIndex(3)
w.rs.fill()
w.rs.cycle()
w.link=None
w.disconnect()
assert not w.rs.timer.isActive() and not w.rs.once.isEnabled()
w.close()
print('GUI test passed')
