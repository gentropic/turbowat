"""Compare standalone find with the host's GNU find on random trees and expressions.

Linux only: python3 tests/find09.py TWMAKE [SEED]
GNU find accepts a name that matches as characters or as bytes, so names here
are ASCII. Paths are compared as sets, since GNU lists in directory order.
"""
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
rng=random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
env={**os.environ,'LC_ALL':'C.UTF-8'}
names=['a','b','.c','D','e f','x.txt','[z]','a*b','ab','-n']
def prim():
    k=rng.randrange(11)
    pat=lambda:''.join(rng.choice(['a','b','*','?','[a-c]','[!a]','[^b]','.','\\*','[','x','[]z]','[a-','\\[','[z-a]','[b-y]','-','D']) for _ in range(rng.randrange(0,4)))
    if k<3: return ['-name',pat()]
    if k==3: return ['-path','*'+pat()+rng.choice(['','/*','*'])]
    if k==4: return ['-type',rng.choice('fdlpcbs')]
    if k<7: return ['-size',rng.choice(['','+','-'])+rng.choice(['0','1','2','3','100','200'])+rng.choice(['','c','k','M'])]
    if k==7: return ['-newer',rng.choice(top)]
    if k==8: return ['-prune']
    return [rng.choice(['-print','-print0'])]
def expr(d):
    r=rng.random()
    if d==0 or r<.4: return prim()
    if r<.55: return ['!',*(['(',*expr(d-1),')'] if rng.random()<.5 else prim())]
    if r<.7: return ['(',*expr(d-1),')']
    return expr(d-1)+rng.choice([[],['-a'],['-o'],['-o']])+expr(d-1)
with tempfile.TemporaryDirectory() as t:
    t=Path(t); subprocess.run([sys.argv[1],'--make',t/'find','src/find.tw'],check=True)
    h=t/'h'; h.mkdir(); (t/'outside/secret').mkdir(parents=True)
    for i in range(130):
        p=h/'/'.join(rng.choice(names) for _ in range(rng.randrange(1,5)))
        # Never create anything through a link or over an earlier entry.
        above = [q for q in p.parents if h in q.parents]
        if os.path.lexists(p) or any(q.is_symlink() or (q.exists() and not q.is_dir()) for q in above): continue
        p.parent.mkdir(parents=True, exist_ok=True)
        k = rng.random()
        if k < .15: p.symlink_to(rng.choice(['..', '.', 'gone', 'a', t/'outside']))
        elif k < .2: os.mkfifo(p)
        else: p.write_bytes(b'x'*rng.choice([0, 1, 2, 511, 512, 513, 1024, 1025, 100000]))
    for p in h.rglob('*'): os.utime(p,ns=(0,rng.choice([0,10**18,10**18+1,1700000000123456789])),follow_symlinks=False)
    top=[p.name for p in h.iterdir() if not p.name.startswith('-')]
    # find passes over a link even with a separator after it, GNU find does not.
    folder = next(p.name for p in h.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('-')) + '/'
    def one(a):
        x=subprocess.run([t/'find',*a],cwd=h,env=env,capture_output=True); y=subprocess.run(['/usr/bin/find',*a],cwd=h,env=env,capture_output=True)
        # GNU lists in directory order, so compare as sets of records.
        f=lambda b:sorted(b.replace(b'\0',b'\0\n').split(b'\n'))
        return a,(x.returncode!=0,f(x.stdout)),(y.returncode!=0,f(y.stdout)),x.stderr,y.stderr
    cases=[]
    for _ in range(4000):
        a=[rng.choice([*top,'./','.',folder,'gone','..//h']) for _ in range(rng.choice([0,1,1,2]))]
        a+=[z for z in rng.choice([[],[],['-maxdepth',str(rng.randrange(4))],['-mindepth',str(rng.randrange(3))]])]
        if rng.random()<.95: a+=expr(rng.randrange(4))
        cases.append(a)
    bad=0; good=0
    with ThreadPoolExecutor(8) as ex:
        for a,x,y,ex_,ey in ex.map(one,cases):
            good+=x[0]==False
            if x!=y:
                bad+=1
                if bad<=8: print('DIFF',a,x[0],y[0],ex_[:80],ey[:150],[z for z in x[1] if z not in y[1]][:3],[z for z in y[1] if z not in x[1]][:3])
    print(len(cases),'compared with GNU find,',good,'succeed,',bad,'differ')
    assert not bad
