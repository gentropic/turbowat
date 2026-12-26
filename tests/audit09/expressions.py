"""Random typed expressions, checked against a Python model of chapter 7."""
import json,random,sys
seed=int(sys.argv[1]); R=random.Random(seed); N=int(sys.argv[2])
T={k+str(b):(k=='i',b) for k in 'iu' for b in (8,16,32,64)}
def rng(t): s,b=T[t]; return (-(1<<b-1),(1<<b-1)-1) if s else (0,(1<<b)-1)
def wrap(v,t): s,b=T[t]; v&=(1<<b)-1; return v-(1<<b) if s and v>>b-1 else v
ORDER=['u8','i8','u16','i16','u32','i32','u64','i64']
def common(a,b):
    if a==b: return a
    lo,hi=min(rng(a)[0],rng(b)[0]),max(rng(a)[1],rng(b)[1])
    c=[t for t in ORDER if rng(t)[0]<=lo and rng(t)[1]>=hi]; return min(c,key=lambda t:(T[t][1],)) if c else None
class Trap(Exception): pass
# node: (text const, text runtime, type, value or Trap)
def val(t):
    lo,hi=rng(t); return R.choice([lo,hi,0,1,hi-1,lo+1,R.randint(lo,hi),R.randint(max(lo,-9),9)])
def lit(v,t):
    return (f'({v}{t})' if v<0 else f'{v}{t}')
params=[]
def leaf(t):
    v=val(t); params.append((t,v)); return f'k{len(params)-1}',t,v
def ex(d):
    """Return text, type, value, with 'TRAP' once evaluation has trapped."""
    if d==0 or R.random()<.12: return leaf(R.choice(ORDER))
    c=R.random()
    if c<.12:
        x,t,v=ex(d-1); u=R.choice(ORDER); return f'{u}({x})',u,v if v=='TRAP' else wrap(v,u)
    if c<.2:
        x,t,v=ex(d-1); o=R.choice('-~'); return f'({o}({x}))',t,v if v=='TRAP' else wrap(-v if o=='-' else ~v,t)
    if c<.3:
        x,t,v=ex(d-1); y,u,w=ex(d-1); o=R.choice(['<','<=','>','>=','==','!='])
        if not common(t,u): y=f'{t}({y})'; w=w if w=='TRAP' else wrap(w,t)
        r='TRAP' if 'TRAP' in (v,w) else int(eval(f'{v}{o}{w}')); z=R.choice(ORDER); return f'{z}({x} {o} {y})' if z in('i32',) else f'{z}(i32({x} {o} {y}))',z,r
    if c<.42:
        x,t,v=ex(d-1); y,u,w=ex(d-1); o=R.choice(['<<','>>','>>>']); b=T[t][1]
        if 'TRAP' in (v,w): return f'({x} {o} {y})',t,'TRAP'
        n=w&(b-1); r=wrap(v<<n,t) if o=='<<' else v>>n if o=='>>' else wrap((v&(1<<b)-1)>>n,t); return f'({x} {o} {y})',t,r
    x,t,v=ex(d-1); o=R.choice(['+','-','*','/','%','&','|','^','+','-','*'])
    if R.random()<.25:
        w=max(0,val(t)); y=str(w); u=t
        if R.random()<.3: x,y,v,w=y,x,w,v
    else:
        y,u,w=ex(d-1)
        if not common(t,u): y=f'{t}({y})'; w=w if w=='TRAP' else wrap(w,t); u=t
    m=common(t,u)
    if 'TRAP' in (v,w): r='TRAP'
    elif o in '/%':
        if w==0: r='TRAP'
        else:
            q=abs(v)//abs(w); q=-q if (v<0)!=(w<0) else q
            r=q if o=='/' else v-q*w
            if o=='/' and not rng(m)[0]<=r<=rng(m)[1]: r='TRAP'
    else: r=wrap({'+':v+w,'-':v-w,'*':v*w,'&':v&w,'|':v|w,'^':v^w}[o],m)
    return f'({x} {o} {y})',m,r
P=[]
H='edition 0.9\nframes area32 auto\n'
def emit(cases,name):
    s=H; body=''
    for i,(x,t,r,ps) in enumerate(cases):
        import re
        c=re.sub(r'\bk(\d+)\b',lambda m:lit(ps[int(m[1])][1],ps[int(m[1])][0]),x)
        sig=','.join(f'k{j}:{q}' for j,(q,_) in enumerate(ps)); args=','.join(lit(v,q) for q,v in ps)
        want=lit(r,t)
        s+=f'const C{i}={c}\nfn f{i}({sig})->{t} {{ return {x} }}\ncomptime fn g{i}({sig})->{t} {{ return {x} }}\nconst D{i}=g{i}({args})\n'
        body+=f'if C{i}!={want} {{ return {i*4+1} }}\nif f{i}({args})!={want} {{ return {i*4+2} }}\nif D{i}!={want} {{ return {i*4+3} }}\n'
    P.append(dict(area='expressions',name=name,src=s+'export fn run(n:i32)->i32 {\n'+body+'return 0\n}\n',want={'0':0}))
good=[];tr=0
while len(P)<N:
    params=[]; x,t,r=ex(R.randint(1,4))
    if len(params)>12: continue
    if r=='TRAP':
        if tr<N//3:
            tr+=1; import re; ps=params
            c=re.sub(r'\bk(\d+)\b',lambda m:lit(ps[int(m[1])][1],ps[int(m[1])][0]),x); sig=','.join(f'k{j}:{q}' for j,(q,_) in enumerate(ps)); args=','.join(lit(v,q) for q,v in ps)
            P.append(dict(area='trap const',name=c,src=H+f'const C={c}\nexport fn run(n:i32)->i32 {{ return i32(C) }}\n',want='reject'))
            P.append(dict(area='trap runtime',name=x,src=H+f'fn f({sig})->{t} {{ return {x} }}\nexport fn run(n:i32)->i32 {{ let _=f({args}); return 1 }}\n',want={'0':'trap'}))
        continue
    good.append((x,t,r,params))
    if len(good)==12: emit(good,f'seed {seed} #{len(P)}'); good=[]
json.dump(P,open(sys.argv[3],'w'))
