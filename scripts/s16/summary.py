import json,glob
for name in sorted(glob.glob("*.log")):
 for l in open(name,encoding='utf-8-sig'):
  if not l.startswith('{"rate"') or 'cpuCorePct' not in l:continue
  r=json.loads(l)
  print(name,r['rate'],r['fps'],r['ok'],*[str(r[d]['got'])+'/'+str(r[d]['sent'])+'@'+str(r[d]['p99']) for d in ('rx','tx')],r['echoes'],r['totalBps'],r['cpuCorePct'],r['health']['rx_high_water'])
