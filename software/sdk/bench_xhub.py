"""Repeatable host-only tests. Does not open any USB device or Linux interface."""
import json, queue, statistics, struct, threading, time
from xhub_link import Link
from xhub_probe import frame
from xhub_monitor import Stream
from xhub_sdk import parse_event, CanFrame
from xhub_bridge import pack_can, CAN


def quantiles(values):
    a=sorted(values)
    return {str(p):round(a[(len(a)-1)*p//100],3) for p in (50,95,99,100)}


def dispatch(poll_ms, split):
    # A synchronized fake read that never receives a response. One packet per iteration.
    link=Link()
    started=threading.Event()
    delay=[]
    def write(stamp):
        delay.append((time.perf_counter_ns()-stamp)/1000)
        started.set()
    def blocking():
        while not link.stop.is_set():
            try:write(link.send.get_nowait())
            except queue.Empty:pass
            time.sleep(poll_ms/1000)
    t=threading.Thread(target=link._tx_loop if split else blocking,args=(write,) if split else ())
    t.start()
    try:
        for i in range(102):
            started.clear()
            link.send.put_nowait(time.perf_counter_ns())
            if not started.wait(1):raise TimeoutError
    finally:
        link.stop.set()
        t.join()
    return quantiles(delay[2:])


def mixed(chunk, encode=False):
    # 10 seconds of synthetic traffic. Sequence number is test payload only.
    can=[frame(0x91,struct.pack('<BIBII',0,0x321,8,i,i^0xffffffff)) for i in range(40000)]
    raw=bytes(range(256))*450
    serial=[frame(0x90,raw[i:i+chunk]) for i in range(0,len(raw),chunk)]
    wire=bytearray()
    for i,c in enumerate(can):
        wire.extend(c)
        for j in range(i*len(serial)//len(can),(i+1)*len(serial)//len(can)):
            wire.extend(serial[j])
    stream=Stream()
    count=0
    decoded=bytearray()
    timings=[]
    start=time.perf_counter_ns()
    for pos in range(0,len(wire),64):
        t=time.perf_counter_ns()
        for cmd,p in stream.feed(wire[pos:pos+64]):
            msg=parse_event(0,cmd,p)
            if isinstance(msg,CanFrame):
                data=CAN.unpack(pack_can(msg))[2] if encode else msg.data
                idx,inv=struct.unpack('<II',data)
                assert idx==count and inv==idx^0xffffffff
                count+=1
            else:
                decoded.extend(msg.data)
        timings.append((time.perf_counter_ns()-t)/1000)
    duration=(time.perf_counter_ns()-start)/1e9
    assert count==len(can) and decoded==raw and not stream.buf and not stream.invalid
    return dict(chunk=chunk,codec='SocketCAN pack+unpack' if encode else 'direct',
                can=count,rs485=len(raw),bytes_per_s=len(wire)//10,
                seconds=round(duration,4),batch_us=quantiles(timings))


if __name__=='__main__':
    results={'scope':'synthetic Windows host only, 64-byte input slices; no USB, kernel, ROS or bus',
             'dispatch_us':{'blocking_25ms':dispatch(25,False),'blocking_3ms':dispatch(3,False),'split':dispatch(25,True)},
             'mixed':[mixed(n,e) for n in (1,16,64) for e in (False,True)]}
    print(json.dumps(results,indent=2))
