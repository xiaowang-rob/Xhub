"""candleLight fixture, 1 Mbit/s, asynchronous IN queue."""
import os
import sys,time,struct,json
import usb1
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated bench only')
clock=time.perf_counter
depth=16
win=8
fps=int(sys.argv[2])
assert 1000<=fps<=9000
assert 1<=win<=12
assert 1<=depth<=64
with usb1.USBContext() as ctx:
    devs=[d for d in ctx.getDeviceList() if (d.getVendorID(),d.getProductID())==(0x1d50,0x606f)]
    assert len(devs)==1
    from contextlib import closing as close_handle
    with close_handle(devs[0].open()) as d:
        assert d.getSerialNumber()==os.environ['XHUB_CANABLE_SERIAL']
        d.claimInterface(0)
        def cmd(key,*args):
            data=struct.pack('<'+'I'*len(args),*args)
            assert d.controlWrite(0x41,key,0,0,data,timeout=500)==len(data)
        cmd(2,0,0)
        cmd(0,0xbeef)
        cmd(1,6,7,2,1,3)
        cmd(2,1,0)
        pool=[d.getTransfer() for _ in range(depth)]
        stamps=[]
        faults=[]
        closing=False
        next_ticket=0
        def submit(x):
            global next_ticket
            x.setUserData(next_ticket)
            next_ticket+=1
            x.submit()
        def callback(x):
            if closing:return
            if x.getStatus()!=usb1.TRANSFER_COMPLETED or x.getActualLength()<20:
                faults.append(x.getStatus())
                return
            stamps.append((x.getUserData(),clock(),bytes(x.getBuffer()[:20])))
            submit(x)
        try:
            for x in pool:
                x.setBulk(0x81,32,callback=callback)
                submit(x)
            count=0
            start=clock()
            last_submit=start
            while clock()-start<1.2 and not faults:
                if clock()-last_submit>=1/fps:
                    payload=struct.pack('<IIBBBBII',count%win,0x321,8,0,0,0,count,count^0xa5a55a5a)
                    last_submit=clock()
                    assert d.bulkWrite(2,payload,timeout=300)==20
                    count+=1
                    ctx.handleEventsTimeout(0)
                else:
                    ctx.handleEventsTimeout(0)
                    if clock()-last_submit>.25:break
            elapsed=clock()-start
            while clock()-last_submit<.15 and len(stamps)<count:ctx.handleEventsTimeout(.002)
        finally:
            closing=True
            for x in pool:
                if x.isSubmitted():
                    try:x.cancel()
                    except usb1.USBErrorNotFound:pass
            while any(x.isSubmitted() for x in pool):ctx.handleEventsTimeout(.05)
            cmd(2,0,0)
            d.releaseInterface(0)
        assert stamps and not faults,faults
        out=[]
        for ticket,t,b in sorted(stamps):
            echo,i,n=struct.unpack_from('<IIB',b)
            assert echo<win and i==0x321 and n==8,(echo,i,n)
            seq,check=struct.unpack_from('<II',b,12)
            assert seq^check==0xa5a55a5a
            out.append((seq,t))
        print(json.dumps(dict(sent=count,elapsed=elapsed,echoes=[i for i,t in out])))
