import os
import sys
from pathlib import Path
if not __debug__ or sys.argv[1:]!=['--isolated']:raise SystemExit('isolated 485 only')
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from serial7 import *
from xhub_sdk import XHub,SerialChunk,Ack
import libusb_package,usb.util,winreg,sys
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Enum\USB\VID_1A86&PID_7523' + chr(92) + os.environ['XHUB_CH340_INSTANCE'] + r'\Device Parameters') as key:
    assert winreg.QueryValueEx(key,'PortName')[0]=='COM7'
ds=list(libusb_package.find(find_all=True,idVendor=0x1209,idProduct=1))
assert len(ds)==1 and ds[0].serial_number==os.environ['XHUB_SERIAL']
usb.util.dispose_resources(ds[0])
import json,threading,random
from concurrent.futures import ThreadPoolExecutor
from xhub_modbus import encode,crc
clock=time.perf_counter
buf=c.create_string_buffer(8192)

def ioctl(code,data=b'',out=0):
    size=DWORD()
    reply=c.create_string_buffer(out) if out else None
    check('DeviceIoControl',h,0x1b0000|(code<<2),data or None,len(data),reply,out,c.byref(size),None)
    return reply.raw[:size.value] if out else b''
h=port()
try:
    for getter,setter,n in [(20,1,4),(21,3,3)]:
        raw=ioctl(getter,out=n)
        print('read',getter,raw.hex())
        assert len(raw)==n
        try:
            ioctl(setter,raw)
            print('set',setter,'ok')
        except OSError as exc:print('set',setter,exc)
        assert ioctl(getter,out=n)==raw
finally:k.CloseHandle(h)
