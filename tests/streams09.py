"""Random runs of the stream programs, compared with GNU tools on Linux.

    python3 tests/streams09.py TWMAKE [SEED] [SECONDS] [--save FILE]
    python tests/streams09.py TWMAKE --replay FILE

--save keeps the agreed cases, which --replay repeats on any host, such as
Windows. A replay file is a pickle, so only replay files you made. Start
several seeds at once for a longer search. GNU coreutils must be installed
with the prefix gnu, as Ubuntu does.
"""
import argparse,collections,os,pickle,random,subprocess,sys,tempfile,threading,time

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS=['wc','cat','sort','grep','tail','uniq','cut','tee','cp']

def build(tool,names,to):
    """Compile the programs. They must not run from a slow mount."""
    for n in names:
        subprocess.run([os.path.abspath(tool),'--make',f'{to}/{n}'+('.exe' if os.name=='nt' else ''),f'src/{n}.tw'],cwd=ROOT,check=True,timeout=60)

args=argparse.ArgumentParser(); args.add_argument('tool'); args.add_argument('seed',nargs='?',type=int,default=1); args.add_argument('seconds',nargs='?',type=float,default=20)
args.add_argument('--save'); args.add_argument('--replay'); args=args.parse_args()
BIN=tempfile.TemporaryDirectory(); B=BIN.name; build(args.tool,APPS,B)

def replay(path):
    cnt=collections.Counter(); bad=0
    with tempfile.TemporaryDirectory() as T, open(path,'rb') as f:
        os.mkdir(T+'/dir')
        for app,a,files,inp,want,outs in pickle.load(f):
            for n,b in files.items(): open(T+'/'+n,'wb').write(b)
            exe=app[:-1] if app in ('sorto','uniqo') else app
            p=subprocess.run([f'{B}/{exe}'+('.exe' if os.name=='nt' else ''),*a],input=inp,cwd=T,capture_output=True,timeout=60); cnt[app]+=1
            got=(p.returncode,p.stdout,p.stderr); o={n:open(T+'/'+n,'rb').read() for n in outs}
            left=[x for x in os.listdir(T) if x.startswith('.twbox')]
            if got!=want or o!=outs or left:
                bad+=1
                if bad<5: print('DIFF',app,a,got[0],want[0],got[2][:80],want[2][:80],len(got[1]),len(want[1]),left)
            for x in os.listdir(T):
                if x!='dir': os.unlink(T+'/'+x)
    print('replayed',sum(cnt.values()),dict(cnt),'differ',bad)
    return bad

if args.replay: sys.exit(replay(args.replay)!=0)
seed,limit,DUMP=args.seed,args.seconds,args.save
R=random.Random(seed); CASES=[]; env={'PATH':'/usr/bin','LC_ALL':'C'}
EDGE=[0,1,2,3,4,5,63,64,65,4095,4096,4097,8191,8192,8193,12288,65535,65536,65537,65475,65476]
def data():
    k=R.random(); n=R.choice(EDGE) if R.random()<.5 else R.choice([R.randrange(20),R.randrange(300),R.randrange(20000)])
    al=R.choice([b'ab\n',b'a\n',b'\n',b'abc \t\n',bytes(range(256)),b'a\xc3\xa9\xe6\x97\xa5\xf0\x9f\x98\x80\x80\xff\n',b'\0a\n',b'a\r\n',b'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaab\n',b'x:y,\t\n',b'0123 -\n'])
    if k<.2:  # lines whose ends sit on block edges
        d=b''
        while len(d)<n+1: d+=R.choice([b'a',b'b',b'\xc3'])*R.choice([0,1,R.choice(EDGE[9:15]),R.randrange(50)])+b'\n'
        d=d[:max(n,0)]
    else: d=bytes(R.choices(al,k=n))
    if R.random()<.3 and d: d=d[:-1]+b'\n'
    return bytes(b&127 for b in d) if ascii_ else d
ascii_=False
def pat(ext):
    at=['a','b','c','.','[ab]','[^a]','[a-c]','[[:alpha:]]','x','\\.','[]a]','[^]a]',' ','\xe9']
    def item(d):
        if d and R.random()<.3:
            s=alt(d-1); a=('('+s+')') if ext else ('\\('+s+'\\)')
        else: a=R.choice(at)
        r=R.random()
        if r<.2: a+='*'
        elif r<.3 and ext: a+=R.choice('+?')
        elif r<.45:
            m=R.randrange(4); q=R.choice([f'{m}',f'{m},',f'{m},{m+R.randrange(3)}'])
            a+=('{%s}'%q) if ext else ('\\{%s\\}'%q)
        return a
    def br(d):
        s=''.join(item(d) for _ in range(R.randrange(1,4)))
        if R.random()<.15: s='^'+s
        if R.random()<.15: s+='$'
        return s
    def alt(d):
        s=br(d)
        if ext:
            while R.random()<.3: s+='|'+br(d)
        return s
    return alt(2)
def run(cmd,inp,cwd,slow=None,**kw):
    if slow is None: p=subprocess.run(cmd,input=inp,cwd=cwd,env=env,stdout=-1,stderr=-1,timeout=30); return p.returncode,p.stdout,p.stderr
    sys.unraisablehook=lambda *a:None; p=subprocess.Popen(cmd,stdin=-1,stdout=-1,stderr=-1,cwd=cwd,env=env)
    def w():
        try:
            i=0
            for s in slow:
                p.stdin.write(inp[i:i+s]); p.stdin.flush(); i+=s; time.sleep(.0005)
            p.stdin.write(inp[i:]); p.stdin.close()
        except (BrokenPipeError,ValueError): pass
    t=threading.Thread(target=w); t.start(); out=p.stdout.read(); err=p.stderr.read(); t.join(); return p.wait(30),out,err
cnt=collections.Counter(); bad=collections.Counter(); t0=time.time()
with tempfile.TemporaryDirectory() as T:
    while time.time()-t0<limit:
        app0=R.choice(['wc','cat','sort','grep','grep','tail','uniq','cut','cut','tee','cp','sorto','uniqo']); dirless=app0 in('wc','grep','tail'); ascii_=app0=='wc'; n=R.choice([0,1,1,2,3]); fs=[]
        for i in range(n):
            nm=R.choice(['f%d'%i,'a b%d'%i,'é%d'%i]); open(f'{T}/{nm}','wb').write(data()); fs.append(nm)
        if n and R.random()<.15: fs.insert(R.randrange(len(fs)+1),'-')
        if R.random()<.08: fs.insert(R.randrange(len(fs)+1),'gone')
        if R.random()<.04 and not dirless: fs.insert(R.randrange(len(fs)+1),'dir'); os.makedirs(T+'/dir',exist_ok=True)
        inp=data(); app=app0
        outs=[]
        cmp=lambda a,b:(a[0]!=0,a[1])==(b[0]!=0,b[1])
        outs=[]
        if app=='wc':
            o=R.choice([[],['-l'],['-w'],['-c'],['-lw'],['-cl'],['-lwc'],['-c','-w']]); a=[f'{B}/wc',*o,*fs]; g=['gnuwc',*o,*fs]
            def cmp(a,b): return (a[0]!=0,[l.split() for l in a[1].split(b'\n')])==(b[0]!=0,[l.split() for l in b[1].split(b'\n')])
        elif app=='cat': a=[f'{B}/cat',*fs]; g=['gnucat',*fs]
        elif app=='sort': o=R.choice([[],['-r'],['-u'],['-ru'],['-u','-r'],['-r','-r']]); a=[f'{B}/sort',*o,*fs]; g=['gnusort',*o,*fs]
        elif app=='grep':
            o=[x for x in ['-v','-n',R.choice(['-c','-q'])] if R.random()<.2]; m=R.choice(['','-E','-F'])
            p=pat(m=='-E') if m!='-F' else R.choice(['a','ab','b',*([] if '-v' in o else ['']),'aab',' ','aaab','\t','\r','.','a\\'])
            if m: o.append(m)
            a=[f'{B}/grep',*o,'--',p,*fs]; g=['grep','-a',*o,'--',p,*fs]
            def cmp(a,b):
                if a[2].endswith(b'pattern\n') : cnt['refused']+=1; return True
                if a[0]!=b[0] : return False
                return a[1]==b[1]
            if not fs: g.append('-')
        elif app=='tail':
            k=R.choice(['n','c']); s=R.choice(['','+','-']); v=R.choice([1,2,3,10,4095,4096,4097,65536,R.randrange(3000),10**17]); arg=f'{s}{v}'
            o=R.choice([[f'-{k}{arg}'],[f'-{k}',arg],[]]); a=[f'{B}/tail',*o,*fs]; g=['gnutail',*o,*fs]
            def cmp(a,b): return (a[0]!=0,a[1].replace(b'==> - <==',b'==> standard input <=='))==(b[0]!=0,b[1])
        elif app in('uniq','uniqo'):
            o=[]
            if R.random()<.4:o.append('-c')
            if R.random()<.3:o.append('-d')
            if R.random()<.3:o.append('-u')
            if R.random()<.3:o+=[R.choice(['-f','-s']),str(R.choice([0,1,2,3,5,4096,10**12]))]
            if R.random()<.2:o+=['-f%d'%R.randrange(3)]
            fs=[f for f in fs][:1]; a=[f'{B}/uniq',*o,*fs]; g=['gnuuniq',*o,*fs]
        elif app=='cut':
            l=','.join(R.choice(['%d'%R.randrange(1,9),'%d-'%R.choice([1,2,5,4096,70000]),'-%d'%R.randrange(1,7),'%d-%d'%((lambda x:(x,x+R.randrange(9)))(R.choice([1,3,4095,4096,9])))]) for _ in range(R.randrange(1,4)))
            k=R.choice('bbff'); o=['-'+k+l] if R.random()<.5 else ['-'+k,l]
            if k=='f':
                if R.random()<.5: o+=['-d',R.choice([' ',':','a','b','\\'])]
                if R.random()<.3: o+=['-s']
            a=[f'{B}/cut',*o,*fs]; g=['gnucut',*o,*fs]
        elif app=='tee':
            pre=data(); o=R.choice([[],['-a']])
            for x in 'xy': open(f'{T}/{x}1','wb').write(pre); open(f'{T}/{x}2','wb').write(pre)
            a=[f'{B}/tee',*o,'x1','x2']; g=['gnutee',*o,'y1','y2']; outs=[('x1','y1'),('x2','y2')]
        elif app=='cp':
            if not fs or fs[0] in('-',): continue
            for x in 'xy': open(f'{T}/{x}1','wb').write(data())
            a=[f'{B}/cp',fs[0],'x1']; g=['gnucp',fs[0],'y1']; outs=[('x1','y1')] if fs[0] not in('gone','dir') else []
        elif app=='sorto':
            for x in 'xy': open(f'{T}/{x}1','wb').write(inp)
            u=R.choice([[],['-u'],['-r']]); a=[f'{B}/sort',*u,'-o','x1','x1',*fs]; g=['gnusort',*u,'-o','y1','y1',*fs]; outs=[('x1','y1')]
        if app=='uniqo':
            if not fs: continue
            a=a[:-1]+['x1','x1']; g=g[:-1]+['y1','y2']
            for x in 'xy': open(f'{T}/{x}1','wb').write(inp)
            outs=[('x1','y2')]
        before={f:open(T+'/'+f,'rb').read() for f in os.listdir(T) if f!='dir'} if DUMP else 0
        slow=[R.randrange(1,5000) for _ in range(R.randrange(1,6))] if R.random()<.15 else None
        try: x=run(a,inp,T,slow); y=run(g,inp,T,None)
        except subprocess.TimeoutExpired as e: x=(-99,b'',b'TIMEOUT'); y=(0,b'',b'')
        cnt[app]+=1
        ok=cmp(x,y) and all(open(f'{T}/{p}','rb').read()==open(f'{T}/{q}','rb').read() for p,q in outs)
        if any(z.startswith('.twbox') for z in os.listdir(T)): ok=False; x=(x[0],x[1],b'LEFTOVER')
        if not ok:
            bad[app]+=1
            if bad[app]<=3: print('DIFF',seed,app,a[1:],'rc',x[0],y[0],'len',len(x[1]),len(y[1]),x[2][:90],y[2][:120],'IN',len(inp),inp[:40],{f:(os.path.getsize(T+'/'+f) if os.path.isfile(T+'/'+f) else None) for f in fs},x[1][:80],y[1][:80])
        if ok and DUMP: CASES.append((app,a[1:],before,inp,x[:3],{p:open(f'{T}/{p}','rb').read() for p,_ in outs}))
        for f in os.listdir(T):
            if f!='dir': os.unlink(T+'/'+f)
print(seed,sum(cnt.values()),'compared with GNU',dict(cnt),'differ',dict(bad))
if DUMP:
    with open(DUMP,'wb') as f: pickle.dump(CASES,f)
sys.exit(bool(bad))
