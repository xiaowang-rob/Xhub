"""Versioned image and ISP preflight. No hardware operation without an explicit subcommand."""
from pathlib import Path
import argparse
import sys
import json

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'software/sdk'))
import xhub_isp as isp

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=['check','identify','verify','flash'],nargs='?',default='check')
    parser.add_argument('--hw',choices=['1.0','1.2'],default='1.0')
    args=parser.parse_args()
    v=json.loads((ROOT/'versions.json').read_text(encoding='utf8'))
    image=ROOT/'build/verified/Xhub.bin'
    if args.hw=='1.2':
        v.update(v['v12'])
        image=ROOT/'build/v1.2/verified/Xhub.bin'
    if not image.exists():
        image=ROOT/'.local/legacy-builds'/v.get('legacy_image',v['image'])
    if not image.is_file():
        sys.exit('Build the firmware first with python scripts/baseline.py --hw ' + args.hw)
    digest=isp.digest(image)
    if digest!=v['bin_sha256']:
        sys.exit('Firmware hash differs from versions.json')
    print(v['hardware'],v['mcu'],v['firmware'],image,digest,sep='\n')
    if args.operation=='check':
        print('Offline check passed. No device access.')
        return
    print('wchisp:',isp.executable())
    uid=isp.inspect_target()
    print('Device UID:',uid)
    if args.operation=='identify':
        return
    if args.operation=='flash':
        print('This replaces the running firmware, verifies and resets the board. Keep power connected.')
        if input('Enter FLASH followed by a space and the full UID to continue: ').strip()!='FLASH '+uid:
            sys.exit('Cancelled before writing')
    print(isp.execute(image,digest,uid,args.operation))

if __name__=='__main__':
    main()
