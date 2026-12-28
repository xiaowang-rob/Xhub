"""Offline GUI tap regression, including control lock and disconnect."""
from unittest.mock import patch
from xhub_qt import QApplication, Window, Link, clock
from xhub_tap import STATUS, control_lease, controller_busy

app = QApplication([])
window = Window()
with control_lease() as acquired:
    assert acquired and controller_busy()
    with patch("xhub_link.monitor") as monitor, patch.object(Link, "_control_worker") as control:
        link = Link(allow_monitor=True)
        link.worker()
        assert link.read_only and monitor.called and not control.called
        other = Link()
        other.worker()
        assert other.error and not control.called
    window.link = Link()
    window.link.read_only = window.link.online = True
    window.link.usb_revision = "0122"
    window.poll()
    assert "只读" in window.status.text()
    for page in window.buses:
        assert not any(b.isEnabled() for b in (page.once,page.repeat,page.apply,page.rate))
    assert not window.can.hardware.isEnabled() and not window.can.multi.isEnabled()
    assert window.can.log_button.isEnabled()
    window.service.request_version()
    window.service.request_stats()
    window.configure()
    try:
        window.enqueue(b"blocked")
    except RuntimeError:
        pass
    else:
        raise AssertionError("monitor write permitted")
    assert window.link.send.empty()
    window.ingest(clock(),0x98,STATUS.pack(250,4,1000000,4000000,0,7,0,0,1000,0x321,104,3,bytes(8),8))
    assert window.can.actual_rate==1000000 and '4000000' in window.rs.actual.text()
    assert '104' in window.queue_info.text() and '4' in window.errors
    window.ingest(clock(),0x96,bytes([33,3,1,55]))
    window.ingest(clock(),0x95,b"test")
    assert window.can.history[-1][1]=="TX" and window.rs.history[-1][1]=="TX"
    window.navigate(2)
    assert not window.write_flash.isEnabled() and not window.service.job
    window.disconnect()
assert not controller_busy()
window.close()
print("Monitor GUI and lock OK")
