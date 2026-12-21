"""Bench only. Change rates on an isolated S3 board, read back, restore initial settings."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Xhub-tool/sdk'))
from xhub_config import CAN_RATES, SERIAL_RATES, FORMATS, BusConfig
from xhub_sdk import XHub
if sys.argv[1:]!=['--isolated'] or not __debug__:
    raise SystemExit('Disconnect both buses and run with --isolated')
with XHub(allow_tx=True) as h:
    def get(*args):
        h.configure(*args)
        reply=h.recv(2)
        assert isinstance(reply,BusConfig) and reply.status==0,reply
        return reply.can_rate,reply.serial_rate,reply.serial_format
    initial=get()
    print('initial', initial)
    try:
        for rate in CAN_RATES:
            assert get('can',rate)==(rate,*initial[1:])==get()
        for rate in SERIAL_RATES:
            for f in FORMATS:
                assert get('rs485',rate,f)==(CAN_RATES[-1],rate,f)==get()
    finally:
        get('can',initial[0])
        get('rs485',*initial[1:])
        assert get()==initial
    print('65 settings acknowledged, restored', initial)
