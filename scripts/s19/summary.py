from pathlib import Path
import json
def results():
 for p in sorted(Path('.').glob('*.log'),key=lambda p:p.stat().st_mtime):
    for l in p.read_text(encoding='utf-8-sig').splitlines():
        if l.startswith('{"timing"'):yield p.stem,json.loads(l)
if __name__=='__main__':
 for name,r in results():
    t=r['timing']
    print(name,r['rate']//1000000,r['fps'],round(r['tx']['got']/r['sec'],1),r['ok'],*[t[k][1] for k in ('scheduler','queue','usb','ack','end','gap','jitter')],t['paired'],len(t['missing']),t['reuseLate'],r['totalBps'])
