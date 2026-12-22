import random
rng=random.Random(17)
N=8192
mask=2**32-1
for i in range(100000):
    start=2**32-8192+i if i<20000 else rng.getrandbits(35)
    size=[0,1,N-1,N,N+1,2*N][i] if i<6 else rng.randrange(3*N)
    producer=start+size
    after=producer+(0 if i<6 else rng.randrange(300))
    consumed=start&mask
    available=((producer&mask)-consumed)&mask
    lost=max(0,available-N)
    consumed=(consumed+lost)&mask
    count=min(192,N,available)
    if count:
        gap=max(0,((after-consumed)&mask)-N)
        lost+=gap
        count=max(0,count-gap)
    assert lost==(max(0,after-start-N) if size else 0)
    assert count==max(0,min(start+size,max(start,producer-N)+192)-(start+lost))
    assert after-start-lost-count<=N
print('100000 ring model checks passed')
