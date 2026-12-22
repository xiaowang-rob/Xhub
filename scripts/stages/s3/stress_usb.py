import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from pathlib import Path
import libusb_package,usb.util,threading,time,struct,statistics,json,os
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk') if Path(__file__).parent.name=='s1' else 'C:/X-Projects/Xhub/Xhub-tool/sdk')
from xhub_sdk import XHub
from xhub_probe import frame
from xhub_monitor import describe
from collections import Counter
def metrics(samples):
    a=sorted(samples)
    return dict(n=len(a),p50=round(statistics.median(a),3),p99=round(a[(len(a)-1)*99//100],3),max=round(a[-1],3))
devices=list(libusb_package.find(find_all=True,idVendor=0x0d28,idProduct=0x204))
assert len(devices)==1 and devices[0].serial_number==os.environ['XHUB_DAP_SERIAL']
d=devices[0]
assert {e.bEndpointAddress for e in d.get_active_configuration()[(0,0)]}=={2,129}
stop=threading.Event()
dap_times=[]
errors=[]
clock=time.perf_counter
def dap():
    try:
        while not stop.is_set():
            t=clock()
            assert d.write(2,b'\0\xff',timeout=800)==2
            a=bytes(d.read(129,512,timeout=800))
            assert a[:4]==b'\0\x02\0\x02',a
            dap_times.append((clock()-t)*1000)
            time.sleep(.001)
    except Exception as exc:errors.append(repr(exc))
    finally:usb.util.dispose_resources(d)
rx=Counter()
with XHub() as h:
    if h.link.usb_revision!='0107': raise RuntimeError('Need S3')
    def request(cmd,data=b''):
        assert cmd in (1,7)
        pkt=frame(cmd,data)
        start=clock()
        h.link.send.put_nowait(pkt)
        while clock()-start<1:
            _,c,p=h.link.events.get(timeout=1)
            if c==cmd|128:
                delay=1000*(clock()-start)
                if cmd==1:assert p==data
                return delay,p
            rx[c]+=1
        raise TimeoutError
    print('before',describe(135,request(7)[1]),flush=True)
    thread=threading.Thread(target=dap)
    thread.start()
    stats={}
    try:
        from queue import Empty
        seq=0
        for window in (1,2,4,8):
            for n in (8,14,57,64,128,256):
                before=struct.unpack_from('<I',request(7)[1])[0]
                d0=len(dap_times); cpu=time.process_time()
                start=clock()
                pending={}
                delays=[]
                last=-1
                mismatch=duplicate=order=missing=sent=0
                while clock()-start<2 or pending:
                    while len(pending)<window and clock()-start<2:
                        seq+=1
                        sent+=1
                        data=struct.pack('<Q',seq)+os.urandom(n-8)
                        pending[seq]=(clock(),data)
                        h.link.send.put_nowait(frame(1,data))
                    try:
                        _,cmd,p=h.link.events.get(timeout=.025)
                        if cmd!=0x81:
                            rx[cmd]+=1
                        else:
                            i=int.from_bytes(p[:8],'little')
                            if i not in pending:
                                duplicate+=1
                            else:
                                t,expected=pending.pop(i)
                                delays.append((clock()-t)*1000)
                                mismatch+=int(p!=expected)
                                order+=int(i<last)
                                last=i
                    except Empty:
                        if not h.link.online:raise ConnectionError(h.link.error)
                    now=clock()
                    for i in list(pending):
                        if now-pending[i][0]>.5:
                            missing+=1
                            del pending[i]
                duration=clock()-start
                after=struct.unpack_from('<I',request(7)[1])[0]
                print('cpu',round((time.process_time()-cpu)/duration,2),'DAP',metrics(dap_times[d0:]),flush=True)
                print(json.dumps(dict(window=window,size=n,sent=sent,missing=missing,
                    mismatches=mismatch,unexpected=duplicate,reordered=order,
                    replies_s=round(len(delays)/duration),payload_Bps=round(n*len(delays)/duration),
                    **metrics(delays))),flush=True)
                if after-before-1!=sent or missing or errors or mismatch or duplicate or order:
                    raise RuntimeError('traffic integrity failure')
    finally:
        stop.set()
        thread.join()
    print('DAP >5ms',sum(x>5 for x in dap_times),'>10ms',sum(x>10 for x in dap_times))
    print('after',describe(135,request(7)[1]))
    print('DAP',metrics(dap_times),errors,'passive',dict(rx))
    print('health',h.health())
    assert not errors and h.link.drops==0 and h.link.invalid==0
