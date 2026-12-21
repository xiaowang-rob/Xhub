"""candleLight fixture, 1 Mbit/s, asynchronous IN queue."""
import os
import sys,time,struct,json
import usb1
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated bench only')
clock=time.perf_counter
depth=32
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
        rate=1000000
        assert rate in (500000,1000000)
        cmd(1,6,7,2,1,3000000//rate)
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
            print('READY',flush=True)
            import threading
            finished=threading.Event()
            def waiter():
                sys.stdin.readline()
                finished.set()
            threading.Thread(target=waiter,daemon=True).start()
            end=clock()+85
            while not finished.is_set() and clock()<end and not faults:ctx.handleEventsTimeout(.004)
        finally:
            closing=True
            for x in pool:
                if x.isSubmitted():
                    try:x.cancel()
                    except usb1.USBErrorNotFound:pass
            while any(x.isSubmitted() for x in pool):ctx.handleEventsTimeout(.05)
            cmd(2,0,0)
            d.releaseInterface(0)
        assert not faults,faults
        rows=[]
        for ticket,t,b in sorted(stamps):
            echo,i,n=struct.unpack_from('<IIB',b)
            assert echo==0xffffffff and n<=8,(echo,i,n)
            rows.append([ticket,t,i,b[12:12+n].hex()])
        import gzip,csv
        with gzip.open(sys.argv[2]+'.csv.gz','wt',newline='') as f:
            w=csv.writer(f)
            w.writerow(['ticket','time','id','data'])
            w.writerows(rows)
        print(len(rows))
