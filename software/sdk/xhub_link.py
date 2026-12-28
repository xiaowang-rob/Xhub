"""Shared USBFS transport for Xhub-tool and the PC SDK."""
import threading, os, queue, time
from xhub_monitor import Stream
from xhub_probe import frame
from xhub_tap import control_lease, monitor

class Link:
    def __init__(self, *, poll_ms=25, allow_monitor=False):
        self.allow_monitor=allow_monitor
        self.read_only=False
        self.poll_ms=poll_ms
        self.stop=threading.Event()
        self.send=queue.Queue(64)
        self.events=queue.Queue(32768)
        self.error=None
        self.usb_revision=None
        self.protocol=None
        self.online=False
        self.invalid=0
        self.drops=0
        self.rx_high_water=0
        self.tx_usb_completed=0
        self.expired=0
        self.rejected=0
        self.acks=0
    def _publish(self,t,cmd,p):
        if cmd in (0x85,0x86) and p in (b'\x00',b'\x01'):
            self.acks+=1
            self.rejected+=int(p[0]==0)
        try:
            self.events.put_nowait((t,cmd,p))
            self.rx_high_water=max(self.rx_high_water,self.events.qsize())
        except queue.Full:
            self.drops+=1
    def _tx_loop(self, write):
        # Do not wait for a USB IN timeout before servicing OUT. Never replay on error.
        while not self.stop.is_set():
            try:
                packet=self.send.get(timeout=.05)
            except queue.Empty:
                continue
            if self.stop.is_set():
                return
            try:
                if isinstance(packet,tuple):
                    deadline,packet=packet
                    if time.perf_counter() >= deadline:
                        self.expired+=1
                        continue
                write(packet)
                self.tx_usb_completed+=1
            except Exception as exc:
                self.error=str(exc)
                self.online=False
                self.stop.set()
                return

    def worker(self):
        try:
            with control_lease() as owner:
                if owner:
                    self._control_worker()
                elif self.allow_monitor:
                    self.read_only=True
                    monitor(self)
                else:
                    raise RuntimeError("控制接口已被其他进程占用")
        except Exception as exc:
            self.error=str(exc)
        finally:
            self.online=False
            self.stop.set()

    def _control_worker(self):
        dev=None
        tx=None
        try:
            import usb.core,usb.util
            if os.name == 'nt':
                from libusb_package import find
            else:
                find = usb.core.find
            matches=[]
            denied=[]
            for candidate in find(find_all=True,idVendor=0x1209,idProduct=1):
                # PyUSB may report "no langid" when libusb cannot open the node.
                if os.name == "posix" and candidate.bus and candidate.address:
                    node=f"/dev/bus/usb/{candidate.bus:03d}/{candidate.address:03d}"
                    if os.path.exists(node) and not os.access(node,os.R_OK | os.W_OK):
                        denied.append(node)
                        continue
                if candidate.product=="XHub-Core" and candidate.manufacturer=="XHub":
                    matches.append(candidate)
            if not matches and denied:
                raise PermissionError(f"USB 权限不足 {denied[0]}，请按 software/linux.md 安装 70-xhub.rules 后拔插设备")
            if len(matches)!=1: raise RuntimeError('Expected one XHub-Core. Check USB permissions or Windows WinUSB.')
            dev=matches[0]
            self.usb_revision=f"{dev.bcdDevice:04x}"
            it=dev.get_active_configuration()[(0,0)]
            if it.bInterfaceClass!=255 or {e.bEndpointAddress for e in it if e.bmAttributes&3==2}!={1,129}:
                raise RuntimeError('USB 接口不匹配')
            usb.util.claim_interface(dev, 0)
            from contextlib import nullcontext
            tap = nullcontext()
            if os.name == "nt":
                from xhub_pipe import relay
                tap = relay(self.usb_revision, lambda: usb.util.claim_interface(dev, 1),
                            lambda: usb.util.release_interface(dev, 1),
                            lambda: dev.read(0x82, 64, timeout=80), usb.core.USBTimeoutError)
            with tap:
                stream=Stream()
                nonce=os.urandom(8)
                def write(p):
                    if dev.write(1,p,timeout=500)!=len(p): raise IOError('USB 写入不完整')
                write(frame(1,nonce))
                deadline=time.perf_counter()+2
                while not self.stop.is_set():
                    if not self.online and time.perf_counter()>deadline: raise TimeoutError('PING 未响应')
                    try: data=dev.read(129,64,timeout=self.poll_ms)
                    except usb.core.USBTimeoutError: continue
                    for cmd,p in stream.feed(data):
                        if not self.online:
                            if (cmd,p)==(0x81,nonce):
                                tx=threading.Thread(target=self._tx_loop,args=(write,),daemon=True)
                                tx.start()
                                self.online=True
                            continue
                        if cmd==0x82 and len(p)>=2:
                            self.protocol=p[0]
                        self._publish(time.perf_counter(),cmd,p)
                    self.invalid=stream.invalid
        except Exception as e: self.error=str(e)
        finally:
            self.online=False
            self.stop.set()
            if tx is not None:
                tx.join()
            if dev is not None:usb.util.dispose_resources(dev)
