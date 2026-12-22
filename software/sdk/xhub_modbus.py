"""Incremental Modbus RTU / ASCII display. USB chunks do not imply frame boundaries."""
import struct

NAMES={1:'读线圈',2:'读离散输入',3:'读保持寄存器',4:'读输入寄存器',5:'写线圈',6:'写寄存器',15:'写多线圈',16:'写多寄存器'}
def crc(data):
    n=65535
    for x in data:
        n^=x
        for _ in range(8):
            n=(n>>1)^(0xa001 if n&1 else 0)
    return n.to_bytes(2,'little')

def encode(pdu,ascii_mode=False):
    if not 2<=len(pdu)<=254:
        raise ValueError('请输入站号、功能码和参数')
    if ascii_mode:
        return b':'+(pdu+bytes([-sum(pdu)&255])).hex().upper().encode()+b'\r\n'
    return pdu+crc(pdu)

def describe(p):
    if len(p)<2:return '报文过短'
    addr,fc=p[:2]
    out=f'站 {addr}  ·  {fc:02X} {NAMES.get(fc&127,"自定义")}'
    if fc&128:
        return out+(f'  异常 {p[2]:02X}' if len(p)==3 else '  长度异常')
    if len(p)>2 and fc in (1,2,3,4) and len(p)==3+p[2]:
        if fc in (3,4) and not p[2]%2:
            return out+'  响应  '+'  '.join(str(v[0]) for v in struct.iter_unpack('>H',p[3:]))
        if fc in (1,2):return out+'  响应  '+p[3:].hex(' ').upper()
    if fc in NAMES and len(p)>=6:
        start,num=struct.unpack_from('>HH',p,2)
        extra=f'  地址 {start}  '+('值' if fc in (5,6) else '数量')+f' {num}'
        if fc in (15,16) and len(p)>6:extra+='  数据 '+p[7:].hex(' ').upper()
        return out+extra
    return out+'  '+p[2:].hex(' ').upper()

class Decoder:
    def __init__(self,ascii_mode=False):
        self.buf=bytearray()
        self.ascii=ascii_mode

    def feed(self,data,flush=False):
        b=self.buf
        b.extend(data)
        result=[]
        bad=bytearray()
        def report():
            if bad:
                result.append((bytes(bad),'LRC / 格式异常' if self.ascii else 'CRC / 长度异常或未知功能码'))
                bad.clear()
        while b:
            if self.ascii:
                if b[0]!=58:
                    bad.append(b.pop(0))
                    continue
                end=b.find(b'\r\n')
                next_start=b.find(b':',1)
                if next_start>0 and (end<0 or next_start<end):
                    bad.extend(b[:next_start]);del b[:next_start]
                    continue
                if end<0 and len(b)<513 and not flush:break
                size=end+2 if end>=0 else len(b)
                raw=bytes(b[:size]);del b[:size]
                try:p=bytes.fromhex(raw[1:-2].decode('ascii'))
                except ValueError:p=b''
                if end<0 or not 3<=len(p)<=255 or sum(p)&255:
                    bad.extend(raw);continue
                report()
                result.append((raw,describe(p[:-1])+'  ·  LRC ✓'))
                continue
            if len(b)<3:
                if flush:bad.extend(b);b.clear()
                break
            fc=b[1]
            lengths=[]
            if fc&128 and (fc&127) in NAMES:lengths=[5]
            elif fc in NAMES:
                lengths=[8]
                if fc in (1,2,3,4) and 1<=b[2]<=250 and (fc<3 or b[2]%2==0):
                    lengths.append(5+b[2])
                if fc in (15,16) and len(b)>=7 and 1<=b[6]<=246:
                    lengths.append(9+b[6])
            size=next((n for n in sorted(lengths) if len(b)>=n and crc(b[:n-2])==b[n-2:n]),0)
            if not size:
                if not flush and any(n>len(b) for n in lengths):break
                bad.append(b.pop(0));continue
            report()
            raw=bytes(b[:size]);del b[:size]
            result.append((raw,describe(raw[:-2])+'  ·  CRC ✓'))
        report()
        return result
