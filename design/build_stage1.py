#!/usr/bin/env python3
"""Generate reproducible stage-1 placement and layout inputs from raw evidence."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT / name).read_text())

def write(name, obj):
    (ROOT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')

def placements():
    parts = read('stage1-parts.json')['parts']
    catalog = {}
    for name in ('mcu-parts.json', 'mcu-extra-parts.json', 'stage1-header.json'):
        catalog.update({p['lcsc']: p for p in read('evidence/' + name)['result']['components']})
    steps = []
    for p in parts:
        d = catalog[p['lcsc']]
        steps.append({'id': 'place-' + p['ref'], 'run': 'sch place', 'flags': {
            'lib': d['libraryUuid'], 'uuid': d['uuid'], 'designator': p['ref'],
            'x': p['x'], 'y': p['y']}})
    write('stage1-place.json', {'version': 1, 'meta': {'name': 'MCU minimum-system parts for measurement',
          'project': 'XHub', 'doc': 'a8c594c1de3acf6e'},
          'defaults': {'retry': 0, 'continueOnError': False}, 'steps': steps})

def layout(candidate='v3', minimum_distance=40):
    scene = read('evidence/stage1-posed.json')
    parts = [c for c in scene['result']['components'] if c.get('componentType') == 'part']
    texts = {t['parentId']: t['bbox'] for t in read('evidence/stage1-posed-designators.json')['designators']}
    pin_nets = {
        'U7': {'1':'3V3', '5':'MCU_HSE_IN', '6':'MCU_HSE_OUT', '7':'MCU_NRST',
               '12':'GND', '13':'3V3_A', '18':'GND', '19':'3V3', '28':'MCU_BOOT1',
               '31':'GND', '32':'3V3', '46':'MCU_SWDIO', '47':'GND', '48':'3V3',
               '49':'MCU_SWCLK', '60':'MCU_BOOT0', '63':'GND', '64':'3V3'},
        'C1':{'1':'3V3','2':'GND'}, 'C2':{'1':'3V3','2':'GND'},
        'C3':{'1':'3V3','2':'GND'}, 'C4':{'1':'3V3','2':'GND'},
        'C5':{'1':'3V3_A','2':'GND'}, 'C6':{'1':'3V3_A','2':'GND'},
        'C7':{'1':'3V3','2':'GND'}, 'C8':{'1':'MCU_NRST','2':'GND'},
        'C9':{'1':'MCU_HSE_IN','2':'GND'}, 'C10':{'1':'MCU_HSE_OUT','2':'GND'},
        'R1':{'1':'3V3','2':'3V3_A'}, 'R2':{'1':'MCU_BOOT0','2':'GND'},
        'R3':{'1':'MCU_BOOT1','2':'GND'},
        'X1':{'1':'MCU_HSE_IN','2':'MCU_HSE_OUT'},
        'J1':{'1':'3V3','2':'MCU_SWDIO','3':'GND','4':'MCU_SWCLK','5':'GND','9':'GND','10':'MCU_NRST'}}
    nc = {'J1': {'6','7','8'}}
    ir = {'schemaVersion':'1.4', 'projectId':scene['context']['projectUuid'],
          'documentId':scene['context']['documentUuid'], 'components':[], 'nets':[], 'connections':[], 'modules':[]}
    measurements = []
    for c in parts:
        ref = c['designator']
        cp = {'id':'cmp-'+ref,'ref':ref,'device':{'deviceUuid':c['device']['uuid'],
              'libraryUuid':c['device']['libraryUuid'],'name':c['manufacturerId']},
              'uniqueId':c['uniqueId'],'pageId':ir['documentId'],'pins':[]}
        m = {'designator':ref, 'x':c['x'],'y':c['y'],'rotation':c['rotation'],
             'mirror':c['mirror'],'bbox':c['bbox'],'pins':[], 'textBboxes':[texts[c['primitiveId']]]}
        for p in c['pins']:
            n = p['pinNumber']
            net = pin_nets.get(ref,{}).get(n,'')
            pin = {'number':n,'name':p['pinName']}
            if net:
                ir['connections'].append({'componentId':cp['id'],'pinNumber':n,'netId':net,'kind':'pin_net'})
            elif n in nc.get(ref,set()):
                pin['noConnected'] = True
            else:
                pin['connectionState'] = 'unconnected'
            cp['pins'].append(pin)
            m['pins'].append({'number':n,'name':p['pinName'],'net':net,'x':p['x'],'y':p['y'],'rotation':p['rotation']})
        ir['components'].append(cp)
        measurements.append(m)
    net_names = sorted({c['netId'] for c in ir['connections']})
    ir['nets'] = [{'id':n,'name':n} for n in net_names]
    members = [c['id'] for c in ir['components'] if c['ref'] not in ('U2','U4')]
    ir['modules'] = [{'id':'MCU','name':'MCU MINIMUM SYSTEM','coreComponents':['cmp-U7'],
                      'peripheralComponents':[m for m in members if m != 'cmp-U7']},
                     {'id':'CAN','name':'CAN - NEXT STAGE','coreComponents':['cmp-U2']},
                     {'id':'RS485','name':'RS485 - NEXT STAGE','coreComponents':['cmp-U4']}]
    policy = {n: ('local_ground' if n=='GND' else 'local_power' if n=='3V3' else 'direct') for n in net_names}
    attach = [('C1','U7','19'),('C2','U7','48'),('C3','U7','32'),('C4','U7','64'),
              ('C5','U7','13'),('C6','C5','1'),('C7','U7','1'),('R1','U7','13'),
              ('C8','U7','7'),('X1','U7','5'),('C9','X1','1'),('C10','X1','2'),
              ('R2','U7','60'),('R3','U7','28'),('J1','U7','46')]
    layout_modules = [{'id':'MCU','title':'MCU MINIMUM SYSTEM','coreComponentId':'cmp-U7','netPolicies':policy,
                       'peripherals':[{'componentId':'cmp-'+a,
                                       'pinNumber': '2' if a in ('R1','J1') else '1',
                                       'minimumAttachmentDistance':minimum_distance,
                                       'attachTo':{'componentId':'cmp-'+b,'pinNumber':n}}
                                      for a,b,n in attach]},
                      {'id':'CAN','title':'CAN - NEXT STAGE','coreComponentId':'cmp-U2','netPolicies':{}},
                      {'id':'RS485','title':'RS485 - NEXT STAGE','coreComponentId':'cmp-U4','netPolicies':{}}]
    geometry = read('evidence/sheet-before.json')['result']
    data = {'schemaVersion':1,'connectivity':ir,'measurements':measurements,'layoutModules':layout_modules,
            'sheet':geometry['sheet']['bbox'],
            'keepouts':[geometry['titleBlock']['bbox']], 'maxCandidates':500000}
    # lib-layout does not accept sheetBorder; preserve exact paper evidence separately.
    write(f'stage1-candidate-{candidate}.json',data)

def poses():
    scene = read('evidence/stage1-placed.json')
    selected = {*(f'C{i}' for i in range(1,11)), 'R2','R3','X1'}
    steps = [{'id':'rotate-'+c['designator'], 'run':'sch modify',
              'flags':{'id':c['primitiveId'],'rotation':270}}
             for c in scene['result']['components'] if c.get('designator') in selected]
    write('stage1-poses.json',{'version':1,'meta':{'name':'Measured peripheral poses for local wiring',
          'project':'XHub','doc':'a8c594c1de3acf6e'},
          'defaults':{'retry':0,'continueOnError':False},'steps':steps})

if __name__ == '__main__':
    import sys
    if len(sys.argv)>1 and sys.argv[1]=='layout':
        layout(sys.argv[2] if len(sys.argv)>2 else 'v3',
               int(sys.argv[3]) if len(sys.argv)>3 else 40)
    elif len(sys.argv)>1 and sys.argv[1]=='poses':
        poses()
    else:
        placements()
