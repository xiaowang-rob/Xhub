#!/usr/bin/env python3
"""Stage-2: rebuild the MCU minimum-system page from measured library parts."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOC = 'de1a137695d30ba6'

# ref, lcsc, x, y, rotation
PLAN = [
    ('U7',  'C5137038',   600, 570, 0),
    ('C1',  'C14663',     545, 360, 270),
    ('C2',  'C14663',     760, 645, 0),
    ('C3',  'C14663',     675, 360, 270),
    ('C4',  'C14663',     525, 780, 270),
    ('C5',  'C14663',     440, 525, 0),
    ('C6',  'C15849',     440, 505, 0),
    ('C7',  'C19666',     440, 645, 270),
    ('C8',  'C14663',     430, 585, 0),
    ('C9',  'C1658',      400, 580, 0),
    ('C10', 'C1658',      400, 540, 0),
    ('R1',  'C22859',     390, 505, 0),
    ('R2',  'C25804',     565, 780, 270),
    ('R3',  'C25804',     635, 360, 270),
    ('X1',  'C115962',    450, 560, 270),
    ('J1',  'C9900014843', 900, 620, 0),
]

def read(name):
    return json.loads((ROOT / name).read_text())

def write(name, obj):
    (ROOT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')

def catalog():
    """Library identity of every part, taken from the measured pre-migration page."""
    out = {}
    for c in read('evidence/can-before-migrate.json')['result']['components']:
        if c.get('componentType') != 'part':
            continue
        dev = c['device']
        out[c['designator']] = {'libraryUuid': dev['libraryUuid'], 'uuid': dev['uuid']}
    return out

def place_plan():
    cat = catalog()
    steps = []
    for ref, lcsc, x, y, rot in PLAN:
        d = cat[ref]
        flags = {'lib': d['libraryUuid'], 'uuid': d['uuid'],
                 'designator': ref, 'x': x, 'y': y}
        if rot:
            flags['rotation'] = rot
        steps.append({'id': 'place-' + ref, 'run': 'sch place', 'flags': flags})
    write('mcu-place.json', {'version': 1,
          'meta': {'name': 'MCU minimum system – measured placement',
                   'project': 'XHub', 'doc': DOC},
          'defaults': {'retry': 0, 'continueOnError': False}, 'steps': steps})
    print('wrote mcu-place.json with', len(steps), 'steps')

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'place':
        place_plan()
    else:
        raise SystemExit('usage: build_mcu.py place')
