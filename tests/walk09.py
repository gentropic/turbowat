"""Random directory trees for ls and find.

    python tests/walk09.py TWMAKE [SEED] [SECONDS]

On Linux ls is compared with GNU ls (gnuls), elsewhere with a model in this
file. find is compared with a model on every host. See find09.py for whole
find expressions. Links lead only into the test tree or, for Windows
junctions, to a second temporary directory. Nothing is created through one.
"""
import collections,datetime,os,random,shutil,stat,subprocess,subprocess as S,sys,tempfile,time

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def build(tool,names,to):
    """Compile the programs. They must not run from a slow mount."""
    for n in names:
        subprocess.run([os.path.abspath(tool),'--make',f'{to}/{n}'+('.exe' if os.name=='nt' else ''),f'src/{n}.tw'],cwd=ROOT,check=True,timeout=60)

seed=int(sys.argv[2]) if len(sys.argv)>2 else 1; limit=float(sys.argv[3]) if len(sys.argv)>3 else 20
R=random.Random(seed); BIN=tempfile.TemporaryDirectory(); B=BIN.name+os.sep; build(sys.argv[1],['ls','find'],BIN.name)

def chars(b):
    o=[];i=0
    while i<len(b):
        for n in 4,3,2,1:
            c=b[i:i+n]
            try:
                if len(c)==n and len(c.decode())==1: break
            except UnicodeDecodeError: pass
        o.append(b[i:i+n] if n>1 else b[i:i+1]); i+=n
    return o
def parse(g):
    o=[];i=0
    while i<len(g):
        c=g[i]
        if c==b'*': o.append('*'); i+=1; continue
        if c==b'?': o.append('?'); i+=1; continue
        if c==b'\\':
            if i+1==len(g): o.append(None); i+=1; continue
            o.append(g[i+1]); i+=2; continue
        if c==b'[':
            j=i+1; neg=j<len(g) and g[j] in(b'!',b'^'); j+=neg; m=[]; first=True; ok=False
            while j<len(g):
                if g[j]==b']' and not first: ok=True; break
                first=False
                if g[j]==b'\\':
                    j+=1
                    if j>=len(g): break
                lo=g[j]; j+=1; hi=lo
                if j+1<len(g) and g[j]==b'-' and g[j+1]!=b']':
                    j+=1
                    if g[j]==b'\\':
                        j+=1
                        if j>=len(g): break
                    hi=g[j]; j+=1
                m.append((lo,hi))
            if ok: o.append((neg,m)); i=j+1; continue
        o.append(c); i+=1
    return o
def key(c): return int.from_bytes(c,'big')
def match(g,t):
    pat=parse(chars(g)); t=chars(t); cur={0}
    def clo(s):
        s=set(s); st=list(s)
        while st:
            i=st.pop()
            if i<len(pat) and pat[i]=='*' and i+1 not in s: s.add(i+1); st.append(i+1)
        return s
    cur=clo(cur)
    for c in t:
        n=set()
        for i in cur:
            if i==len(pat): continue
            p=pat[i]
            if p=='*': n.add(i)
            elif p=='?': n.add(i+1)
            elif p is None: pass
            elif isinstance(p,tuple):
                if any(key(a)<=key(c)<=key(b) for a,b in p[1])!=p[0]: n.add(i+1)
            elif p==c: n.add(i+1)
        cur=clo(n)
    return len(pat) in cur
G=[b'a',b'b',b'*',b'*',b'?',b'[a-c]',b'[!a]',b'[^\xc3\xa9]',b'\xc3\xa9',b'.',b'\\*',b'[',b'x',b'[]z]',b'\xe6\x97\xa5',b'[a-',b'\\[',b'[z-a]',b'-',b'\\\\',b'[\\]]',b'[a\\-z]',b'\n',b'[a-\xe6\x97\xa5]',b'n',b'[!]]',b'\\',b'/',b'[--/]',b'\xff',b'[\xc3\xa0-\xc3\xaf]']

if os.name=='nt':
    NAMES=['a','b','ab','.h','..x','-r','e f','\u00e9','\u65e5\u672c','\U0001f600z','[z]','A1','n'*60,'!','(','x.txt',"it's",'%A%','a;b','\u0451','#']
    cnt=collections.Counter(); bad=collections.Counter(); t0=time.time(); enc=lambda s:s.encode()
    while time.time()-t0<limit:
        T=tempfile.mkdtemp(prefix='twb'); O=tempfile.mkdtemp(prefix='two'); h=T+'\\h'; os.mkdir(h); dirs=[h]; j=[]; open(O+'\\out','w').close()
        try:
            for _ in range(R.randrange(2,45)):
                p=R.choice(dirs)+'\\'+R.choice(NAMES)
                if os.path.lexists(p) or len(p)>230: continue
                k=R.random()
                if k<.4: os.mkdir(p); dirs.append(p)
                elif k<.46: S.run(['cmd','/c','mklink','/J',p,O],stdout=-3,stderr=-3); j.append(p) if os.path.lexists(p) else 0
                else:
                    open(p,'wb').write(b'x'*R.choice([0,1,511,512,513,1025,70000]))
                    os.utime(p,ns=(0,R.choice([0,-10**18,10**18,951782400*10**9,1700000000123456700])))
                    if R.random()<.2: os.chmod(p,stat.S_IREAD)
            def scan(p): return sorted(os.listdir(p),key=enc)
            link=lambda p:os.path.isjunction(p) or os.path.islink(p); isd=lambda p:os.path.isdir(p) and not link(p)
            rel=[os.path.join(d,x)[len(h)+1:] for d in dirs for x in os.listdir(d)]
            for _ in range(25):
                ops=[R.choice([*rel,*rel,'.','./','.\\','gone']) for _ in range(R.choice([0,1,1,2]))]
                ops=[o for o in ops if not o.startswith(('-','!','(')) ]; full=lambda o:os.path.normpath(os.path.join(h,o))
                if R.random()<.5:
                    l=R.random()<.4; f=[c for c in 'aARrSd' if R.random()<.25]
                    a=['ls',*(['-'+''.join(f)+('l' if l else '')] if f or l else []),'--',*ops]; out=[]; err=0
                    size=lambda p:os.lstat(p).st_size
                    def rows(items):
                        ks=sorted(items,key=lambda t:((-size(t[1]) if 'S' in f else 0),enc(t[0])),reverse=False)
                        return sorted(items,key=lambda t:((-size(t[1]) if 'S' in f else 0),enc(t[0]))) if 'r' not in f else sorted(items,key=lambda t:((-size(t[1]) if 'S' in f else 0),enc(t[0])))[::-1]
                    def show(items,wide):
                        W=max([len(str(size(p))) for _,p in wide] or [1])
                        for n,p in items:
                            if l:
                                s=os.lstat(p); m='l' if link(p) else 'd' if stat.S_ISDIR(s.st_mode) else '-'
                                t=(datetime.datetime(1970,1,1)+datetime.timedelta(seconds=s.st_mtime_ns//10**9)).strftime('%Y-%m-%dT%H:%M:%SZ')
                                out.append(f"{m}r{'-' if s.st_file_attributes&1 else 'w'} {s.st_size:>{W}} {t} {n}")
                            else: out.append(n)
                    good=[(o,full(o)) for o in ops or ['.'] if os.path.lexists(full(o))]; err=len(good)!=len(ops or ['.'])
                    srt=rows(good)
                    if 'd' in f: show(srt,srt); wait=[]
                    else: show([t for t in srt if not isd(t[1])],srt); wait=[t for t in srt if isd(t[1])]
                    many='R' in f or len(ops)>1
                    def lst(n,p):
                        e=[x for x in scan(p) if 'a' in f or 'A' in f or x[0]!='.']; it=[(x,p+'\\'+x) for x in e]
                        if 'a' in f: it+=[('.',p),('..',os.path.dirname(p))]
                        it=rows(it)
                        if many:
                            if out: out.append('')
                            out.append(n+':')
                        show(it,it)
                        if 'R' in f:
                            for x,q in it:
                                if x not in('.','..') and isd(q): lst(n+('' if n[-1] in '/\\' else '/')+x,q)
                    for n,p in wait: lst(n,p)
                    want=''.join(x+'\n' for x in out).encode()
                else:
                    pat=b''.join(R.choice(G) for _ in range(R.randrange(0,6)))
                    try: pat=pat.decode()
                    except UnicodeDecodeError: continue
                    if '\n' in pat: continue
                    w=R.choice(['-name','-path']); pat=('*' if w=='-path' and R.random()<.7 else '')+pat; a=['find',*ops,w,pat]; res=[]; err=0
                    def go(p,leaf,q):
                        if match(enc(pat),enc(leaf if w=='-name' else p)): res.append(p)
                        if isd(q):
                            for c in scan(q): go(p+('' if p[-1] in '/\\' else '/')+c,c,q+'\\'+c)
                    for o in ops or ['.']:
                        if os.path.lexists(full(o)): go(o,(o.rstrip('/\\').replace('\\','/').split('/')[-1]),full(o))
                        else: err=1
                    want=''.join(x+'\n' for x in res).encode()
                p=S.run([B+a[0]+'.exe',*a[1:]],cwd=h,capture_output=True,timeout=20); cnt[a[0]]+=1
                if p.returncode==2: cnt['refused']+=1; continue
                if p.stdout!=want or (p.returncode!=0)!=bool(err):
                    bad[a[0]]+=1
                    if bad[a[0]]<3:
                        X,Y=p.stdout.split(b'\n'),want.split(b'\n'); i=next((i for i,(u,v) in enumerate(zip(X,Y)) if u!=v),min(len(X),len(Y))); print('DIFF',a,p.returncode,err,p.stderr[:150],i,X[i:i+2],Y[i:i+2])
        finally:
            for x in j: os.rmdir(x)
            for d,_,fs in os.walk(T):
                for f_ in fs: os.chmod(d+'\\'+f_,stat.S_IWRITE)
            shutil.rmtree(T); assert os.path.exists(O+'\\out'); shutil.rmtree(O)
else:
    env={'PATH':'/usr/bin','LC_ALL':'C','TZ':'UTC'}
    N=[b'a',b'b',b'ab',b'.h',b'..x',b'...',b'-r',b'-',b'e f',b'\xc3\xa9',b'\xff',b'\xc3',b'\xe6\x97\xa5\xe6\x9c\xac',b'\xf0\x9f\x98\x80z',b'new\nline',b'[z]',b'a*b',b'\\',b'x\\y',b'A',b'n'*255,b'!',b'(',b'z\x01',b'\xe6\x97',b' ']
    ALL=N
    def build(h):
        global N
        N=ALL if R.random()<.5 else [x for x in ALL if b' ' not in x and b'\n' not in x]
        dirs=[h]
        for _ in range(R.randrange(2,60)):
            d=R.choice(dirs); p=d+b'/'+R.choice(N)
            if os.path.lexists(p) or len(p)>3500: continue
            k=R.random()
            if k<.35: os.mkdir(p); dirs.append(p)
            elif k<.45: os.symlink(R.choice([b'..',b'.',b'gone',b'a']),p)
            elif k<.5: os.mkfifo(p)
            else:
                with open(p,'wb') as f: f.truncate(R.choice([0,1,9,10,511,512,513,1023,1024,1025,99999,10**6,2**31-1,2**31,2**32,5*10**9,10**12]))
        al=[]
        for d,ds,fs in os.walk(h,topdown=False):
            for x in ds+fs:
                p=d+b'/'+x; al.append(p)
                os.utime(p,ns=(0,R.choice([0,-10**18,10**18,10**18+1,10**18+999999999,1700000000123456789,951782400*10**9,4107542399*10**9])),follow_symlinks=False)
                if not os.path.islink(p) and R.random()<.3: os.chmod(p,(R.choice([0o755,0o4755,0o2755,0o1777,0o4644,0o2644,0o1644,0o777,0o700]) if not os.path.isdir(p) else R.choice([0o755,0o1777,0o2755,0o1766|0o100,0o700])))
        return al
    cnt=collections.Counter(); bad=collections.Counter(); t0=time.time()
    def ours(a,cwd): p=S.run(a,cwd=cwd,env=env,stdout=-1,stderr=-1,timeout=20); return p.returncode,p.stdout,p.stderr
    while time.time()-t0<limit:
        with tempfile.TemporaryDirectory() as T:
            h=T.encode()+b'/h'; os.mkdir(h); al=build(h); rel=[p[len(h)+1:] for p in al]
            for _ in range(25):
                ops=[R.choice([b'.',b'./',b'..//h',b'gone',*rel,*rel]) for _ in range(R.choice([0,1,1,2,3]))] if rel else []
                ops=[o for o in ops if not (o.startswith(b'-') and o!=b'-') and o not in(b'!',b'(')]
                if R.random()<.55:
                    f=[c for c in 'aAdRrtS' if R.random()<.25]; R.shuffle(f)
                    # GNU follows link operands
                    ops=[o for o in ops if not os.path.islink(h+b'/'+o)]
                    l=R.random()<.35
                    if 'a' in f and 'A' in f: f.remove('A')
                    if 't' in f and 'S' in f: f.remove('S')
                    a=['-'+''.join(f)+('l' if l else '1'),'--',*ops]
                    x=ours([B+'ls',*a],h); g=[*a]
                    if l: g=['-gGN','--time-style=+%Y-%m-%dT%H:%M:%SZ',*a]
                    y=ours(['gnuls','-N',*g],h); X,Y=x[1],y[1]
                    if l:
                        def n(b,gnu):
                            o=[]
                            for q in b.split(b'\n'):
                                s=q.split(None,4 if gnu else 3)
                                if gnu:
                                    if q.startswith(b'total '): continue
                                    if len(s)>=4 and len(s[0])==10: s.pop(1)
                                if s and len(s)>3 and s[0][:1]==b'l': s=s[:3]+[s[3].split(b' -> ')[0]]
                                o.append(b' '.join(z.strip() for z in s))
                            return o
                        X=n(X,False); Y=n(Y,True)
                        if any(b'new' in r or b' ' in r.split(b'/')[-1] for r in rel): cnt['lskip']+=1; continue
                    k='ls'
                    ok=X==Y and (x[0]!=0)==(y[0]!=0)
                else:
                    pat=b''.join(R.choice(G) for _ in range(R.randrange(0,6))); w=R.choice(['-name','-path'])
                    if w=='-path' and R.random()<.7: pat=b'*'+pat
                    a=[*ops,w,pat,'-print0']; x=ours([B+'find',*a],h); k='find'
                    if x[0]==2: cnt['refused']+=1; continue
                    want=[]; err=0
                    def go(p,leaf):
                        global err
                        try: s=os.lstat(h+b'/'+p.rstrip(b'/'))
                        except OSError: err=1; return
                        if match(pat,leaf if w=='-name' else p): want.append(p)
                        if stat.S_ISDIR(s.st_mode):
                            for c in sorted(os.listdir(h+b'/'+p)): go(p+(b'' if p.endswith(b'/') else b'/')+c,c)
                    for o in ops or [b'.']: go(o,o.rstrip(b'/').split(b'/')[-1])
                    y=(err,b''.join(p+b'\0' for p in want),b''); ok=x[1]==y[1] and x[0]==y[0]; X,Y=x[1],y[1]
                cnt[k]+=1
                if not ok:
                    bad[k]+=1
                    if bad[k]<4:
                        if isinstance(X,bytes): X=X.split(b'\n');Y=Y.split(b'\n')
                        i=next((i for i,(p,q) in enumerate(zip(X,Y)) if p!=q),min(len(X),len(Y)))
                        print('DIFF',k,a,x[0],y[0],x[2][:100],y[2][:150],'first',i,[z[:150] for z in X[i:i+2]],[z[:150] for z in Y[i:i+2]])
print(seed,'compared',dict(cnt),'differ',dict(bad))
sys.exit(bool(bad))
