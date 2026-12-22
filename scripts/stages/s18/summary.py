from pathlib import Path
import json
def results(p):
 for line in p.read_text(encoding='utf-8-sig').splitlines():
    if line.startswith('{"backend"'):yield json.loads(line)
if __name__=='__main__':
 for p in sorted(Path('.').glob('*.log'),key=lambda p:p.stat().st_mtime):
    for r in results(p):
        a,b=r['rx'],r['tx']
        print(p.stem,r['fps'],r['ok'],round(a['got']/r['sec']),round(b['got']/r['sec']),a['p99'],b['p99'],r['totalBps'],r['cpuCorePct'],a['sent']-r['echoes'])
