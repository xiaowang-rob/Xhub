from xhub_qt import *
from unittest.mock import patch
app=QApplication([])
app.setStyle('Fusion')
w=Window()
w.setAttribute(Qt.WA_DontShowOnScreen)
w.show()
with patch('gui.main_window.controller_busy', return_value=False), patch.object(isp,'boot_targets',return_value={'FE-01-02-03-04-05-06-07':1,'00-00-00-00-00-00-00-00':2}):
    w.navigate(2)
    w.job.join()
    w.poll()
    assert w.boot.count()==2 and w.boot.currentIndex()==-1 and not w.pick.isEnabled()
    w.boot.setCurrentIndex(0)
    assert w.pick.isEnabled()
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(Path(__file__).resolve().parents[2]/'build/verified/Xhub.bin'),'')):
        w.choose()
        assert w.write_flash.isEnabled()
        w.boot.setCurrentIndex(1)
        assert not w.write_flash.isEnabled() and not w.image.text()
        w.choose()
        with patch.object(isp,'execute',return_value='ok') as run:
            w.flash('verify')
            w.job.join()
            w.poll()
            assert run.call_args.args[2]==w.boot.currentData()
w.close()
print('boot page passed')
