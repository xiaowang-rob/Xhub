import os
from pathlib import Path
import sys,struct
sys.path.append(str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_sdk import XHub,parse_event
from xhub_config import CAN_RATES
from xhub_probe import frame
import libusb_package,usb.util
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated bench only')
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
with XHub(allow_tx=True) as hub:
    assert hub.link.usb_revision=='010b'
    hub.configure()
    old=hub.recv()
    try:
        for rate in CAN_RATES:
            hub.configure('can',rate)
            cfg=hub.recv()
            assert cfg.can_rate==rate and cfg.status==0,cfg
            print(rate,"configured")
            if rate<250000:continue
            data=struct.pack('<II',rate,0xabcdef)
            hub.link.send.put_nowait(frame(8,b'LOOP'+struct.pack('<HB',0x335,8)+data))
            result={}
            for _ in range(2):
                t,cmd,p=hub.link.events.get(timeout=.5)
                result[cmd]=p
                if cmd==0x88 and p!=bytes([0]):break
            assert result.get(0x88)==bytes([0]) and result.get(0x91)==struct.pack('<BIB',0,0x335,8)+data,result
            print(rate,'silent ok')
    finally:
        hub.configure('can',old.can_rate)
        print('restored',hub.recv(),hub.health())
