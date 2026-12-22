import ctypes as c,struct,time
from ctypes.wintypes import HANDLE,DWORD
k=c.WinDLL('kernel32',use_last_error=True)
k.CreateFileW.restype=HANDLE
def check(fn,*args):
    c.set_last_error(0)
    r=getattr(k,fn)(*args)
    if not r:raise OSError(fn,c.WinError(c.get_last_error()))
def port():
    h=HANDLE(k.CreateFileW(r'\\.\COM7',0xc0000000,0,None,3,0,None))
    if h.value==HANDLE(-1).value:raise c.WinError(c.get_last_error())
    return h
