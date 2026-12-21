import csv,gzip
from summary import results
for name,r in results():
    t=r['timing']
    count=missing=missing_both=confirmed_absent=0
    with gzip.open(t['trace']+'.csv.gz','rt') as f:
        for row in csv.DictReader(f):
            assert int(row['seq'])==count
            assert float(row['submit'])<=float(row['write_begin'])<=float(row['write_end'])
            count+=1
            missing+=not row['peer_rx']
    assert count==r['tx']['sent']
    recv=0
    with gzip.open(t['trace']+'peer.csv.gz','rt') as f:
        for row in csv.DictReader(f):
            if not row['xhub_rx']:
                if row['echo']:confirmed_absent+=1
                else:missing_both+=1
            else:recv+=1
    assert recv==r['rx']['got']
    assert missing_both+t['missingReceived']==len(t['missing'])
    assert not r['dropped']
    print(t['trace'],count,missing,len(t['missing']),missing_both,confirmed_absent)
