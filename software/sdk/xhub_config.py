"""Runtime configuration shared by the Qt frontend and headless clients."""
from dataclasses import dataclass
import struct
from xhub_probe import frame

CAN_RATES=(10000,20000,50000,100000,125000,250000,500000,800000,1000000)
SERIAL_RATES=(1200,2400,4800,9600,19200,38400,57600,115200,230400,460800,921600,1000000,1500000,2000000,3000000,3600000,4000000,4235294,4500000)
FORMATS=('8N1','8E1','8O1','8N2')

@dataclass(frozen=True)
class BusConfig:
    timestamp: float
    status: int
    can_rate: int
    serial_rate: int
    serial_format: str

def config_packet(bus=None,rate=None,fmt='8N1'):
    if bus is None and rate is None:
        return frame(10,b'')
    if bus=='can' and rate in CAN_RATES and fmt=='8N1':
        index=1
    elif bus=='rs485' and rate in SERIAL_RATES and fmt in FORMATS:
        index=2
    else:
        raise ValueError('不支持的接口、速率或格式')
    return frame(10,struct.pack('<BIB',index,rate,FORMATS.index(fmt)))

def config_reply(t,p):
    if len(p)!=10 or p[-1]>=len(FORMATS):
        raise ValueError('配置回复格式错误')
    status,can,serial,fmt=struct.unpack('<BIIB',p)
    return BusConfig(t,status,can,serial,FORMATS[fmt])
