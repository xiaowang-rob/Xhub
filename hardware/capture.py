#!/usr/bin/env python3
"""Capture unmodified EasyEDA CLI evidence for the XHub schematic workflow."""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CLI = ROOT / '.tools/easyeda/bin/easyeda'
ENV = dict(os.environ, EASYEDA_CHECKPOINT_DIR=str(ROOT / 'design/checkpoints'),
           EASYEDA_WORKFLOW_DIR=str(ROOT / 'design/state'))

def capture(name, args):
    result = subprocess.run([str(CLI), *args], env=ENV, capture_output=True, text=True)
    path = ROOT / 'design/evidence' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode:
        raise SystemExit(result.returncode)
    obj = json.loads(result.stdout)
    if obj.get('ok') is False:
        raise RuntimeError(obj)
    print(f'{path.relative_to(ROOT)}: captured')
    return obj

if __name__ == '__main__':
    if sys.argv[1] == 'baseline':
        capture('project-before.json', ['sch', 'connectivity', '--all-pages', '--project', 'XHub'])
        obj = capture('can-before.json', ['sch', 'list', '--project', 'XHub', '--page', 'CAN/485', '--stay', '--include-device-identity', '--include-pins', '--include-bbox', '--include-wires', '--include-page-primitives'])
        capture('sheet-before.json', ['sch', 'sheet-geometry', '--from-svg', str(ROOT / 'design/evidence/can-before.svg'), '--json'])
        for c in obj['result']['components']:
            if c.get('componentType') == 'part':
                print(c['designator'], c['manufacturerId'], c['x'], c['y'])
                print([(p['pinNumber'], p['pinName'], p['x'], p['y'], p.get('rotation')) for p in c['pins']])
    elif sys.argv[1] == 'capture':
        capture(sys.argv[2], sys.argv[3:])
    else:
        raise SystemExit('usage: capture.py baseline | capture NAME CLI_ARGS...')
