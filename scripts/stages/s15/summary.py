import json,gzip,statistics,math,sys
from pathlib import Path
def rows(name):
    p=Path(name+'.log')
    if not p.exists():return []
    return [json.loads(x) for x in p.read_text(encoding='utf-8-sig').splitlines() if x.startswith('{')]
def summary(r):
    return [r['ids'],r['event'],r['delay_us'],r['per_id_hz'],*r['round_ms'],r['late'],r['rounds'],round(100*r['late']/r['rounds'],2)]
if __name__=='__main__':
    for mode in ['scan','fault','long']:
        for r in rows(mode):
            print(*summary(r))
            p=Path(f"{mode}-{r['ids']}-{int(r['event'])}-{r['delay_us']}.csv.gz")
            with gzip.open(p,'rt') as f:
                assert len(next(f).strip().split(','))==1+r['ids']
                lines=f.readlines()
            assert len(lines)==r['rounds']
            assert r['valid']==r['rounds']*r['ids']
            assert all(len(l.strip().split(','))==1+r['ids'] for l in lines)
