"""Optional XHub USB FS backend using libusb1. One asynchronous OUT plus eight pending IN reads."""
from contextlib import closing
import os
import threading
import time
import usb1
from xhub_link import Link
from xhub_monitor import Stream
from xhub_probe import frame


class AsyncLink(Link):
    def _control_worker(self):
        try:
            with usb1.USBContext() as ctx:
                devs=[d for d in ctx.getDeviceList() if (d.getVendorID(),d.getProductID())==(0x1209,1)]
                if len(devs)!=1:raise RuntimeError('Expected one XHub')
                with closing(devs[0].open()) as d:
                    if d.getProduct() != 'XHub-Core' or d.getManufacturer() != 'XHub':
                        raise RuntimeError('Unexpected USB identity')
                    settings = [it for it in devs[0].iterSettings()
                                if it.getNumber()==0 and it.getAlternateSetting()==0]
                    if len(settings)!=1 or settings[0].getClass()!=255:
                        raise RuntimeError('Unexpected USB interface')
                    endpoints = {(e.getAddress(), e.getAttributes() & 3, e.getMaxPacketSize())
                                 for e in settings[0].iterEndpoints()}
                    if endpoints != {(1,2,64),(129,2,64)}:
                        raise RuntimeError('Unexpected USB endpoints')
                    self.usb_revision=f'{devs[0].getbcdDevice():04x}'
                    if self.usb_revision not in ('010c','010d','010e','0120','0121','0122'):raise RuntimeError('Expected S17')
                    d.claimInterface(0)
                    try:
                        from contextlib import nullcontext
                        tap = nullcontext()
                        if os.name == "nt":
                            from xhub_pipe import relay
                            tap = relay(self.usb_revision, lambda: d.claimInterface(1),
                                        lambda: d.releaseInterface(1),
                                        lambda: d.bulkRead(0x82, 64, timeout=80), usb1.USBErrorTimeout)
                        with tap:
                            self.exchange(ctx,d)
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
        # Callbacks need not arrive in submission order. Reassemble the stream
        # before CRC checking. Bound storage if a read never completes.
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
                if len(pending)>256:
                    raise IOError('USB read ordering stalled')
                submit(x)
                while next_rx in pending:
                    data=pending.pop(next_rx)
                    next_rx+=1
                    for cmd,p in stream.feed(data):
                        if self.online:
                            if cmd==0x82 and len(p)>=2:self.protocol=p[0]
                            self._publish(time.perf_counter(),cmd,p)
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
            deadline=time.perf_counter()+2
            while not self.stop.is_set():
                ctx.handleEventsTimeout(.01)
                if not self.online and time.perf_counter()>deadline:
                    raise TimeoutError('USB handshake timed out')
        finally:
            self.stop.set()
            self.online=False
            if tx.ident is not None:tx.join()
            for x in pool+[out]:
                if x.isSubmitted():
                    try:x.cancel()
                    except usb1.USBErrorNotFound:pass
            while any(x.isSubmitted() for x in pool+[out]):ctx.handleEventsTimeout(.02)
