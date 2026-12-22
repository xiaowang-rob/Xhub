import os
from xhub_sdk import XHub,BusConfig
import libusb_package,usb.util
import sys,time
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated only')
d,=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert d.serial_number==os.environ['XHUB_SERIAL'] and d.bcdDevice==0x10c
usb.util.dispose_resources(d)
for i in range(10):
    with XHub(transport='async' if i%2==0 else 'sync') as x:
        x.configure()
        v=x.recv()
        assert isinstance(v,BusConfig) and v.status==0 and v.can_rate==500000 and v.serial_rate==115200,v
    assert not x.worker.is_alive()
    print(i,type(x.link).__name__,v)
