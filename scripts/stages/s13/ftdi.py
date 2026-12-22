import os
import ctypes as c
from ctypes import byref as ref,c_ulong as U,c_void_p,create_string_buffer as buf
dll=c.WinDLL(r'C:\Windows\System32\ftd2xx.dll')
def ft(name,*args):
    r=getattr(dll,'FT_'+name)(*args)
    if r:raise OSError(name,r)
serial=os.environ['XHUB_FTDI_SERIAL'].encode('ascii')
def connect():
    h=c_void_p()
    ft('OpenEx',serial,1,ref(h))
    return h
if __name__=='__main__':
    n=U()
    ft('CreateDeviceInfoList',ref(n))
    print(n.value,'FTDI')
    for i in range(n.value):
        flags,kind,ident,loc=U(),U(),U(),U()
        sn,desc,handle=buf(64),buf(128),c_void_p()
        ft('GetDeviceInfoDetail',i,ref(flags),ref(kind),ref(ident),ref(loc),sn,desc,ref(handle))
        print(sn.value,desc.value,hex(ident.value),kind.value,flags.value)
    h=connect()
    try:
        latency=c.c_ubyte()
        ft('GetLatencyTimer',h,ref(latency))
        print('open OK',latency.value)
    finally:ft('Close',h)
