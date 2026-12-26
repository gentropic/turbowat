"""Random functions over records, arrays, products, enums and options.
The same body is compiled as comptime and ordinary code; a Python model gives the answer."""
import json,random,sys
R=random.Random(int(sys.argv[1])); N=int(sys.argv[2]); trapping='t' in sys.argv[4:]; BARE='b' in sys.argv[4:]
H='''edition 0.9
frames area32 auto
struct P { x:i32, y:u8 }
struct Q { p:P, a:[3]i32 }
enum E { A, B(i32), C(P), D(?i32) }
'''
class Trap(Exception): pass
w32=lambda v:(v+2**31)%2**32-2**31
TY=['i32','u8','bool','P','Q','E','?i32','(i32,u8)','[3]i32','?P','[2]?i32','(E,i32)','Result(i32,E)','[2]P']
def comp(t):
    return {'P':['i32','u8'],'Q':['P','[3]i32'],'(i32,u8)':['i32','u8'],'(E,i32)':['E','i32']}.get(t)
def elem(t): return {'[3]i32':('i32',3),'[2]?i32':('?i32',2),'[2]P':('P',2)}.get(t)
def cases(t): return {'E':[('A',None),('B','i32'),('C','P'),('D','?i32')],'?i32':[('None',None),('Some','i32')],'?P':[('None',None),('Some','P')],'Result(i32,E)':[('Ok','i32'),('Err','E')]}[t]
# every generator returns (text, thunk(env)->value)
class G:
    def __init__(s): s.k=0; s.call=True
    def new(s): s.k+=1; return f'v{s.k}'
    def ints(s,t,d,env):
        c=R.random()
        if d<=0: return s.leaf(t,env)
        if c<.45:
            a,b=s.ex(t,d-1,env),s.ex(t,d-1,env); o=R.choice('+-*&|^'); W=w32 if t=='i32' else lambda v:v%256
            f={'+':lambda x,y:x+y,'-':lambda x,y:x-y,'*':lambda x,y:x*y,'&':lambda x,y:x&y,'|':lambda x,y:x|y,'^':lambda x,y:x^y}[o]
            return f'({a[0]} {o} {b[0]})',lambda e:(lambda x:W(f(x,b[1](e))))(a[1](e))
        if c<.55 and trapping and t=='i32':
            a,b=s.ex(t,d-1,env),s.ex(t,d-1,env)
            def g(e):
                x=a[1](e); y=b[1](e)
                if y==0 or (x==-2**31 and y==-1): raise Trap
                q=abs(x)//abs(y); return -q if (x<0)!=(y<0) else q
            return f'({a[0]} / {b[0]})',g
        if BARE and c<.62 and s.call:
            q={'x':('i32',None),'y':('u8',7),'z':('E',('B',2))}; w=R.random()
            a=[('x',s.ex('i32',d-1,env))]
            if R.random()<.5: a.append(('y',s.ex('u8',d-1,env)))
            if R.random()<.5: a.append(('z',s.ex('E',d-1,env)))
            pos=0
            if R.random()<.5: R.shuffle(a)
            else: pos=R.randint(0,sum(k!='z' for k,_ in a))
            txt=','.join(b[0] if i<pos else f'{k}={b[0]}' for i,(k,b) in enumerate(a)); j=t=='u8'
            def g(e):
                v={'y':7,'z':('B',2)}
                for k,b in a: v[k]=b[1](e)
                tag,p=v['z']; m=p if tag=='B' else v['x']
                return (v['y']^m)%256 if j else w32(v['x']*3+m)
            return f'KIND_h({txt}).{int(j)}',g
        if c<.65:
            u='u8' if t=='i32' else 'i32'; a=s.ex(u,d-1,env); return f'{t}({a[0]})',lambda e:a[1](e)%256 if t=='u8' else a[1](e)
        if c<.72: a=s.ex('bool',d-1,env); return f'{t}({a[0]})',lambda e:int(a[1](e))
        return s.pick(t,d,env)
    def leaf(s,t,env):
        c=[(n,(lambda n:lambda e:e[n])(n)) for n,q in env.items() if q==t]
        if c and R.random()<.6: return R.choice(c)
        if t=='i32': v=R.choice([0,1,-1,2,3,7,R.randint(-999,999)]); k='' if BARE and R.random()<.8 else 'i32'; return (f'({v}{k})' if v<0 else f'{v}{k}'),lambda e:v
        if t=='u8': v=R.randint(0,255); return f'{v}u8',lambda e:v
        if t=='bool': v=R.random()<.5; return str(v).lower(),lambda e:v
        return s.build(t,0,env)
    def build(s,t,d,env):
        if comp(t):
            q=[s.ex(u,d-1,env) for u in comp(t)]; f=lambda e:tuple(x[1](e) for x in q)
            if t=='P': return f'P{{x:{q[0][0]},y:{q[1][0]}}}',f
            if t=='Q': return f'Q{{p:{q[0][0]},a:{q[1][0]}}}',f
            return f'({q[0][0]},{q[1][0]})',f
        if elem(t):
            u,n=elem(t); q=[s.ex(u,d-1,env) for _ in range(n)]; return '['+','.join(x[0] for x in q)+']',lambda e:tuple(x[1](e) for x in q)
        n,u=R.choice(cases(t)); pre='E.' if t=='E' else ''
        if not u: return pre+n,lambda e:(n,None)
        a=s.ex(u,d-1,env); return f'{pre}{n}({a[0]})',lambda e:(n,a[1](e))
    def pick(s,t,d,env):
        """Get t out of something larger."""
        src=[(q,i,[('.x','.y'),('.p','.a')][0 if q=='P' else 1][i] if q in 'PQ' else f'.{i}') for q in ('P','Q','(i32,u8)','(E,i32)') for i,u in enumerate(comp(q)) if u==t]
        src+=[(q,None,None) for q in ('[3]i32','[2]?i32','[2]P') if elem(q)[0]==t]
        have=[x for x in src if x[0] in env.values()]
        if not have: return s.leaf(t,env)
        q,i,f=R.choice(have); n=R.choice([n for n,u in env.items() if u==q])
        if i is not None: return n+f,lambda e:e[n][i]
        m=elem(q)[1]
        if R.random()<.5: k=R.randrange(m); return f'{n}[{k}]',lambda e:e[n][k]
        a=s.ex('i32',d-1,env); mask=1; return f'{n}[({a[0]})&{mask}]',lambda e:e[n][a[1](e)&mask]
    def match(s,t,d,env):
        q=R.choice(['E','?i32','?P','Result(i32,E)']); a=s.leaf(q,env) if q in env.values() else None
        if not a or a[0] not in env: return s.leaf(t,env)
        arms=[];txt=[]; C=cases(q)[:]; R.shuffle(C); wild=R.random()<.3
        if wild: C=C[:R.randint(1,len(C)-1)]
        for n,u in C:
            if u and R.random()<.85:
                b=s.new(); x=s.ex(t,d-1,{**env,b:u}); txt.append(f'{n}({b})=>{x[0]}'); arms.append((n,b,x[1]))
            else:
                x=s.ex(t,d-1,env); txt.append(f'{n}{"(_)" if u else ""}=>{x[0]}'); arms.append((n,None,x[1]))
        if wild: x=s.ex(t,d-1,env); txt.append(f'_=>{x[0]}'); arms.append((None,None,x[1]))
        def f(e):
            tag,v=a[1](e)
            for n,b,g in arms:
                if n in (tag,None): return g({**e,b:v} if b else e)
        return f'match {a[0]} {{ {", ".join(txt)} }}',f
    def ex(s,t,d,env):
        if d>0 and R.random()<.15:
            m=s.match(t,d,env)
            return m
        if t in('i32','u8'): return s.ints(t,d,env)
        if t=='bool':
            if d<=0: return s.leaf(t,env)
            if R.random()<.5:
                a,b=s.ex('i32',d-1,env),s.ex('i32',d-1,env); o=R.choice(['<','==','!=','>=']); import operator as O; f={'<':O.lt,'==':O.eq,'!=':O.ne,'>=':O.ge}[o]
                return f'({a[0]} {o} {b[0]})',lambda e:(lambda x:f(x,b[1](e)))(a[1](e))
            a,b=s.ex(t,d-1,env),s.ex(t,d-1,env)
            if R.random()<.5: return f'({a[0]} && {b[0]})',lambda e:a[1](e) and b[1](e)
            return f'({a[0]} || {b[0]})',lambda e:a[1](e) or b[1](e)
        c=[n for n,q in env.items() if q==t]
        if c and R.random()<.5: n=R.choice(c); return n,lambda e:e[n]
        if R.random()<.3: return s.pick(t,d,env) if t!='Q' else s.build(t,d,env)
        return s.build(t,d,env)
    def body(s,t,env,d):
        out='';st=[];env=dict(env)
        for _ in range(R.randint(1,4)):
            if R.random()<.7:
                u=R.choice(TY); n=s.new(); x=s.ex(u,2,env); ann='' if BARE and u in ('i32','u8','bool','P','Q','E','(i32,u8)','[3]i32','(E,i32)','[2]P') and R.random()<.7 else ':'+u; out+=f'    const {n}{ann} = {x[0]}\n'; env[n]=u; st.append(('c',n,x[1]))
            else:
                c=s.ex('bool',2,env); b=s.ex(t,2,env); out+=f'    if {c[0]} {{ return {b[0]} }}\n'; st.append(('i',c[1],b[1]))
        x=s.ex(t,3,env); out+=f'    return {x[0]}\n'; st.append(('r',x[1]))
        def f(e):
            e=dict(e)
            for q in st:
                if q[0]=='c': e[q[1]]=q[2](e)
                elif q[0]=='i':
                    if q[1](e): return q[2](e)
                else: return q[1](e)
        return out,f
def put(v,path,x):
    if not path: return x
    i=path[0]; l=list(v); l[i]=put(v[i],path[1:],x); return tuple(l)
def mutate(g,t,env,d):
    '''Statements over writable locals. Returns text and a runner on a dict.'''
    vs=[n for n in env if n[0]=='m']; out='';run=[]
    for _ in range(R.randint(1,5)):
        c=R.random(); n=R.choice(vs); u=env[n]
        if c<.15 and d:
            k=R.randint(0,4); x,f=mutate(g,t,env,d-1); i=g.new(); br=g.ex('bool',1,env) if R.random()<.4 else None; kw=R.choice(['break','continue'])
            out+=f'for {i} in 0..{k} {{\n'+(f'if {br[0]} {{ {kw} }}\n' if br else '')+x+'}\n'
            def loop(e,k=k,f=f,br=br,kw=kw):
                for _ in range(k):
                    if br and br[1](e):
                        if kw=='break': break
                        continue
                    f(e)
            run.append(loop); continue
        if c<.3 and d:
            q=g.ex('bool',2,env); x,f=mutate(g,t,env,d-1); y,h=mutate(g,t,env,d-1); out+=f'if {q[0]} {{\n{x}}} else {{\n{y}}}\n'; run.append(lambda e,q=q,f=f,h=h:(f if q[1](e) else h)(e)); continue
        same=[m for m in vs if env[m]==u and m!=n]
        if c<.45 and same:
            m=R.choice(same); out+=f'{n},{m} = {m},{n}\n'
            def sw(e,n=n,m=m): e[n],e[m]=e[m],e[n]
            run.append(sw); continue
        txt=n; path=[]
        while R.random()<.7 and (comp(u) or elem(u)):
            if comp(u): i=R.randint(0,1); txt+=(['.x','.y'][i] if u=='P' else ['.p','.a'][i] if u=='Q' else f'.{i}'); path.append(lambda e,i=i:i); u=comp(u)[i]
            else: a=g.ex('i32',1,env); txt+=f'[({a[0]})&1]'; path.append(lambda e,a=a:a[1](e)&1); u=elem(u)[0]
        o='';
        if u in('i32','u8') and R.random()<.4: o=R.choice('+-*^')
        x=g.ex(u,2,env); out+=f'{txt} {o}= {x[0]}\n'
        def st(e,n=n,path=path,x=x,o=o,u=u):
            p=[q(e) for q in path]; old=e[n]
            for i in p: old=old[i]
            v=x[1](e)
            if o: v={'+':old+v,'-':old-v,'*':old*v,'^':old^v}[o]; v=w32(v) if u=='i32' else v%256
            e[n]=put(e[n],p,v)
        run.append(st)
    def go(e):
        for f in run: f(e)
    return out,go
P=[]
while 'm' in sys.argv[4:] and len(P)<N:
    g=G(); g.call=False; env={}; out='';init=[]
    for i in range(R.randint(3,6)):
        u=R.choice(TY[:3]+TY) if i<4 or not env else R.choice(list(env.values())); x=g.ex(u,2,env); out+=f'let m{i}:{u} = {x[0]}\n'; env[f'm{i}']=u; init.append((f'm{i}',x[1]))
    b,f=mutate(g,None,env,2); e={}
    fold=[]
    for t in TY:
        fold.append(t)
    for n,x in init: e[n]=x(e)
    f(e)
    # Reduce every local to one number with ordinary code and with the model.
    def red(v,t):
        if t in('i32','u8','bool'): return int(v)
        if comp(t): return w32(red(v[0],comp(t)[0])*31+red(v[1],comp(t)[1]))
        if elem(t):
            r=1
            for x in v: r=w32(r*31+red(x,elem(t)[0]))
            return r
        i=[c[0] for c in cases(t)].index(v[0]); u=cases(t)[i][1]; return w32((red(v[1],u) if u else 0)*7+i)
    nm={t:f'r{i}' for i,t in enumerate(TY)}; h=''
    for t in TY:
        if t in('i32','u8','bool'): b0='return i32(v)'
        elif comp(t): q=['v.x','v.y'] if t=='P' else ['v.p','v.a'] if t=='Q' else ['v.0','v.1']; b0=f'return {nm[comp(t)[0]]}({q[0]})*31+{nm[comp(t)[1]]}({q[1]})'
        elif elem(t): b0=f'let r=1\nfor x in v {{ r=r*31+{nm[elem(t)[0]]}(x) }}\nreturn r'
        else: b0='return match v { '+', '.join(f'{c}(p)=>{nm[u]}(p)*7+{i}' if u else f'{c}=>{i}' for i,(c,u) in enumerate(cases(t)))+' }'
        h+=f'fn {nm[t]}(v:{t})->i32 {{ {b0} }}\n'
    w=0; s=''
    for n,t in env.items(): w=w32(w*17+red(e[n],t)); s+=f'z=z*17+{nm[t]}({n})\n'
    P.append(dict(area='mutation',name=f'#{len(P)}',src=H+h+'export fn run(n:i32)->i32 {\n'+out+b+'let z=0\n'+s+'return z\n}\n',want={'0':w}))
while len(P)<N:
    g=G(); fs=[]
    ps={'p0':R.choice(TY),'p1':R.choice(TY),'p2':'i32'}; mid=R.choice(TY)
    b1,f1=g.body(mid,ps,2); b2,f2=g.body('i32',{'m':mid,'p2':'i32'},2)
    g.call=False
    a=[g.build(t,2,{}) if t not in('i32','u8','bool') else g.leaf(t,{}) for t in ps.values()]
    try: v=f2({'m':f1({k:x[1]({}) for k,x in zip(ps,a)}),'p2':a[2][1]({})})
    except Trap: v='trap'
    if trapping!=(v=='trap'): continue
    sig=','.join(f'{k}:{t}' for k,t in ps.items()); args=','.join(x[0] for x in a)
    def fn(k,n):
        h=f'{k}fn {n}_h(x:i32,y:u8=7,*,z:E=E.B(2))->(i32,u8) {{ const m = match z {{ B(v)=>v, _=>x }}; if m==x {{ return (x*3+m,u8(i32(y)^m)) }}; return (x*3+m,u8(i32(y)^m)) }}\n' if BARE else ''
        return h+f'{k}fn {n}1({sig})->{mid} {{\n{b1.replace('KIND_h',n+'_h')}}}\n{k}fn {n}2(m:{mid},p2:i32)->i32 {{\n{b2}}}\n'.replace('KIND_h',n+'_h')
    A=lambda k:f'{k}2({k}1({args}),{a[2][0]})'
    if trapping:
        P.append(dict(area='comptime traps',name='const',src=H+fn('comptime ','g')+f'const K={A("g")}\nexport fn run(n:i32)->i32 {{ return K }}\n',want='reject'))
        P.append(dict(area='comptime traps',name='runtime',src=H+fn('','f')+f'export fn run(n:i32)->i32 {{ return {A("f")} }}\n',want={'0':'trap'}))
    else:
        P.append(dict(area='comptime',name='const',src=H+fn('comptime ','g')+f'const K={A("g")}\nexport fn run(n:i32)->i32 {{ return K }}\n',want={'0':v}))
        P.append(dict(area='runtime',name='runtime',src=H+fn('','f')+f'export fn run(n:i32)->i32 {{ return {A("f")} }}\n',want={'0':v}))
json.dump(P,open(sys.argv[3],'w'))
