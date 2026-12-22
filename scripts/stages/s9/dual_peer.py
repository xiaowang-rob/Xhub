"""candleLight and UCAN fixture, 1 Mbit/s, asynchronous IN queue."""
import os
import sys,time,struct,json
import usb1
if not __debug__ or sys.argv[1:2]!=['--isolated']:raise SystemExit('isolated bench only')
clock=time.perf_counter
role=sys.argv[2]
assert role in ('C','U')
serial={'C':os.environ['XHUB_CANABLE_SERIAL'],'U':os.environ['XHUB_UCAN_SERIAL']}[role]
ident={'C':0x201,'U':0x202}[role]
depth=32
win=8
fps=int(sys.argv[3])
assert 0<=fps<=(100 if role=='U' else 8000)
with usb1.USBContext() as ctx:
    devs=[d for d in ctx.getDeviceList() if (d.getVendorID(),d.getProductID())==(0x1d50,0x606f)]
    assert len(devs)==2
    from contextlib import closing as close_handle
    matches=[]
    for device in devs:
        try:handle=device.open()
        except usb1.USBErrorAccess:continue
        with close_handle(handle) as probe:
            if probe.getSerialNumber()==serial:matches.append(device)
    assert len(matches)==1
    with close_handle(matches[0].open()) as d:
        assert d.getSerialNumber()==serial
        d.claimInterface(0)
        def cmd(key,*args):
            data=struct.pack('<'+'I'*len(args),*args)
            assert d.controlWrite(0x41,key,0,0,data,timeout=500)==len(data)
        cmd(2,0,0)
        cmd(0,0xbeef)
        if role=='C':cmd(1,6,7,2,1,3)
        else:cmd(1,7,9,3,1,3)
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
                x.setBulk(0x81,64 if role=="U" else 32,callback=callback)
                submit(x)
            print('READY',flush=True)
            start,seconds=map(float,input().split())
            assert 0<seconds<=60
            due=start
            sent=[]
            while clock()<start+seconds and not faults:
                if fps and clock()>=due:
                    seq=len(sent)
                    payload=struct.pack('<IIBBBBII',seq%win,ident,8,0,0,0,seq,seq^0x51abcdef^ident)
                    sent.append(clock())
                    assert d.bulkWrite(2,payload,timeout=300)==20
                    due=max(due+1/fps,sent[-1]+.75/fps)
                ctx.handleEventsTimeout(0 if fps else .001)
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
        echoes=[]
        got=[]
        cross=[]
        bad=[]
        for ticket,t,b in sorted(stamps):
            echo,i,n=struct.unpack_from('<IIB',b)
            seq,check=struct.unpack_from('<II',b,12)
            assert n==8,(role,b)
            if i==0x321:
                assert echo==0xffffffff and seq^check==0xa5a55a5a
                got.append(seq)
            else:
                assert i in (0x201,0x202),(role,b)
                if seq^check!=0x51abcdef^i:bad.append((i,seq,check))
                if echo==0xffffffff:
                    assert i!=ident
                    cross.append(seq)
                else:
                    assert i==ident and echo<win
                    echoes.append(seq)
        print(json.dumps(dict(bad=bad,n=len(sent),echo=echoes,got=got,cross=cross)))
