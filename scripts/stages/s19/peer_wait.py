"""candleLight fixture, 1 Mbit/s, asynchronous IN queue."""
import os
import sys,time,struct,json
import usb1
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated bench only')
clock=time.perf_counter
depth=int(sys.argv[5])
win=8
fps=int(sys.argv[2])
reply=sys.argv[4] in ("reply","lockstep")
requests=[]
delay=int(sys.argv[4][2:])*1e-6 if sys.argv[4].startswith('us') else None
assert delay is None or 0<=delay<=.0002
assert fps==0 or 100<=fps<=4000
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
        rate=int(sys.argv[3])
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
            if stamps[-1][2][:4]==b"\xff"*4:requests.append(struct.unpack_from('<I',stamps[-1][2],12)[0])
            submit(x)
        try:
            for x in pool:
                x.setBulk(0x81,32,callback=callback)
                submit(x)
            print('READY',flush=True)
            start,seconds=map(float,input().split())
            assert 0<seconds<=60
            due=start
            sent=[]
            last_rx=0
            while clock()<start+seconds+(.02 if reply else 0) and not faults:
                if fps and clock()>=due:
                    if sys.argv[4]=='edge' and (not requests or clock()-stamps[-1][1]>.00002 or last_rx==len(requests)) and clock()<due+.0006:
                        ctx.handleEventsTimeout(.005 if not fps else 0)
                        continue
                    if delay is not None and clock()<due+.0006:
                        if not requests or last_rx==len(requests) or clock()-stamps[-1][1]>.00002:
                            ctx.handleEventsTimeout(.005 if not fps else 0)
                            continue
                        until=stamps[-1][1]+delay
                        while clock()<until:pass
                    count=len(sent)
                    seq=requests[count] if reply else count
                    payload=struct.pack('<IIBBBBII',count%win,0x201,8,0,0,0,seq,seq^0x51abcdef)
                    sent.append((seq,clock()))
                    assert d.bulkWrite(2,payload,timeout=300)==20
                    last_rx=len(requests)
                    due=max(due+1/fps,sent[-1][1]+0.75/fps)
                ctx.handleEventsTimeout(.005 if not fps else 0)
            while clock()<start+seconds+.6:ctx.handleEventsTimeout(.002)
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
        echoes=[];echo_times={}
        got=[]
        for ticket,t,b in sorted(stamps):
            echo,i,n=struct.unpack_from('<IIB',b)
            seq,check=struct.unpack_from('<II',b,12)
            if echo==0xffffffff:
                assert i==0x321 and n==8 and seq^check==0xa5a55a5a,b.hex()
                got.append((seq,t))
            else:
                assert echo<win and i==0x201 and n==8 and seq^check==0x51abcdef,b.hex()
                assert echo==seq%win
                echoes.append(seq);echo_times[seq]=t
        print(json.dumps(dict(sent=sent,echoes=echoes,got=got,echo_times=echo_times)))
