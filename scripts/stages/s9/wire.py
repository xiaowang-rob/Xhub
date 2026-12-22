"""Classical CAN 11-bit data frames, DLC=8. Includes 3-bit intermission."""
import struct
from functools import lru_cache

def bits(ident, data):
    assert 0<=ident<2048 and len(data)==8
    plain=f'0{ident:011b}0001000'+''.join(f'{b:08b}' for b in data)
    crc=0
    for bit in plain:
        tap=(crc>>14)^int(bit)
        crc=(crc<<1)&0x7fff
        if tap:crc^=0x4599
    last=None
    run=stuff=0
    for b in plain+f'{crc:015b}':
        run=run+1 if b==last else 1
        last=b
        if run==5:
            stuff+=1
            last='1' if b=='0' else '0'
            run=1
    return 111+stuff

def load(ident,n):
    mask=0xa5a55a5a if ident==0x321 else 0x51abcdef^ident
    return sum(bits(ident,struct.pack('<II',i,i^mask)) for i in range(n))

if __name__=='__main__':
    import json,sys
    for path in sys.argv[1:]:
        for line in open(path):
            if not line.startswith('{'):continue
            r=json.loads(line)
            if not r['passed']:continue
            n=[r['X']['n'],r['C']['submit'],r['U']['submit']]
            b=sum(load(i,count) for i,count in zip((0x321,0x201,0x202),n))
            print(path,n,round(sum(n)/r['seconds'],2),round(b/r['seconds']/10000,2))
