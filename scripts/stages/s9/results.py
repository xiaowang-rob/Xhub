from pathlib import Path
import json
import sys
for name in sys.argv[1:] or ['smoke','swap','three','tx','high','verify','rxmax']:
    path=Path(name+'.log')
    if not path.exists():continue
    for line in path.read_text().splitlines():
        if not line.startswith('{'):continue
        r=json.loads(line)
        x=r['X']
        print(name, r['depth'], x['fps'], x['n'],x['C'],x['U'],x['C_exact'],x['U_exact'],'rx',x['board'],x['received'],x['overrun'],x['drop'], 'pass',r['passed'])
        for k in 'CU':
            b=r[k]
            if b['submit']:print(k,*b.values())
