"""Private S9 bench backend. One asynchronous OUT plus eight pending IN reads."""
from contextlib import closing
import os
import threading
import time
import usb1
from xhub_link import Link
from xhub_monitor import Stream
from xhub_probe import frame


class AsyncLink(Link):
    def worker(self):
        try:
            with usb1.USBContext() as ctx:
                devs=[d for d in ctx.getDeviceList() if (d.getVendorID(),d.getProductID())==(0x1209,1)]
                if len(devs)!=1:raise RuntimeError('Expected one XHub')
                with closing(devs[0].open()) as d:
                    if d.getSerialNumber()!=os.environ['XHUB_SERIAL']:raise RuntimeError('Wrong board')
                    self.usb_revision=f'{devs[0].getbcdDevice():04x}'
                    if self.usb_revision!='010b':raise RuntimeError('Expected S14')
                    d.claimInterface(0)
                    try:self.exchange(ctx,d)
                    finally:d.releaseInterface(0)
        except Exception as e:
            self.error=str(e)
        finally:
            self.online=False
            self.stop.set()

    def exchange(self,ctx,d):
        pool=[d.getTransfer() for _ in range(8)]
        out=d.getTransfer()
        done=threading.Event()
        stream=Stream()
        nonce=os.urandom(8)
        pending={}
        ticket=next_rx=0
        def submit(x):
            nonlocal ticket
            x.setUserData(ticket)
            ticket+=1
            x.submit()
        def receive(x):
            nonlocal next_rx
            if self.stop.is_set():return
            try:
                if x.getStatus()!=usb1.TRANSFER_COMPLETED:
                    raise IOError(f'IN status {x.getStatus()}')
                pending[x.getUserData()]=bytes(x.getBuffer()[:x.getActualLength()])
                submit(x)
                while next_rx in pending:
                    data=pending.pop(next_rx)
                    next_rx+=1
                    for cmd,p in stream.feed(data):
                        if self.online:self._publish(time.perf_counter(),cmd,p)
                        elif (cmd,p)==(0x81,nonce):self.online=True
                    self.invalid=stream.invalid
            except Exception as e:
                self.error=str(e)
                self.stop.set()
        def write(p):
            done.clear()
            out.setBulk(1,p,callback=lambda x:done.set(),timeout=500)
            out.submit()
            if not done.wait(.8) or out.getStatus()!=usb1.TRANSFER_COMPLETED or out.getActualLength()!=len(p):
                raise IOError('OUT failed')
        tx=threading.Thread(target=self._tx_loop,args=(write,),daemon=True)
        try:
            for x in pool:
                x.setBulk(129,64,callback=receive)
                submit(x)
            tx.start()
            self.send.put_nowait(frame(1,nonce))
            while not self.stop.is_set():ctx.handleEventsTimeout(.01)
        finally:
            self.stop.set()
            self.online=False
            if tx.ident is not None:tx.join()
            for x in pool+[out]:
                if x.isSubmitted():
                    try:x.cancel()
                    except usb1.USBErrorNotFound:pass
            while any(x.isSubmitted() for x in pool+[out]):ctx.handleEventsTimeout(.02)


def attach(hub):
    hub.link=AsyncLink()
    hub.worker=threading.Thread(target=hub.link.worker,daemon=True)
