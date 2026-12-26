"""Random edits to a three-module project: every cached build must equal a clean one."""
import random,subprocess,os,tempfile,shutil,sys
R=random.Random(int(sys.argv[1])); d=tempfile.mkdtemp(); L=d+'/l'; shutil.copy(sys.argv[2],L); os.chmod(L,0o755); os.chdir(d); os.mkdir('c'); os.mkdir('g')
O=dict(
 a=['export const K=3\n','export const K=4\n','export const K:u8=3\n','const K=3\n'],
 s=['export struct S { x:i32, y:u8 }\n','export struct S { y:u8, x:i32 }\n','export struct S { x:i32, y:u16 }\n'],
 e=['export enum E { A, B(i32) }\n','export enum E { B(i32), A }\n','export enum E { A, B(i32), C }\n'],
 h=['comptime fn sq(n:i32)->i32 { return n*n }\n','comptime fn sq(n:i32)->i32 { return n+n }\n'],
 f=['export area32 fn f(s:S,*,k:i32=sq(5))->E { return E.B(s.x+i32(s.y)*k) }\n','export area32 fn f(s:S,k:i32=sq(6))->E { return E.B(s.x+i32(s.y)*k) }\n','export area32 fn f(s:S,*,m:i32=sq(5))->E { if m>30 { return E.A }; return E.B(s.x-m) }\n'],
 m=['export area32 fn g(n:i32)->i32 { return match p.f(p.mk(n)) { A=>-1, B(v)=>v } }\n','export area32 fn g(n:i32)->i32 { return match p.f(p.mk(n),k=2) { A=>-1, B(v)=>v } }\n','export area32 fn g(n:i32)->i32 { return match p.f(p.mk(n)) { B(v)=>v+i32(p.K), _=>-2 } }\n','export area32 fn g(n:i32)->i32 { return oops }\n'],
 r=['return q.g(n)','return q.g(n)+i32(p.K)','return q.g(n)*2'], v=['0.9','0.9','0.9','0.8'])
c={k:0 for k in O}; st={'ok':0,'fail':0,'bad':0}; last=None
H='edition 0.9\n'; F='frames area32 auto\n'
for step in range(160):
    for k in R.sample(list(O),R.randint(1,2)): c[k]=R.randrange(len(O[k])) if R.random()<.6 else 0
    g=lambda k:O[k][c[k]]
    open('g/p.tw','w').write(H+F+g('a')+g('s')+g('e')+g('h')+g('f')+'export area32 fn mk(n:i32)->S { return S{'+('y:7,x:n' if c['s']==1 else 'x:n,y:7')+'} }\n')
    open('q.tw','w').write(H+F+'import g.p as p\n'+g('m')); open('main.tw','w').write(f"edition {g('v')}\n"+F+'import q\nimport g.p as p\nexport fn run(n:i32)->i32 { '+g('r')+' }\n')
    x=subprocess.run([L,'--make','clean','main.tw'],capture_output=True); y=subprocess.run([L,'--make','--cache','c','out','main.tw'],capture_output=True)
    B=lambda f:open(f,'rb').read()
    err=''
    if (x.returncode==0)!=(y.returncode==0): err=f'status {x.returncode} {y.returncode} {y.stderr[:200]}'
    elif x.returncode==0:
        if B('clean')!=B('out'):
            r=[[subprocess.run(['./'+b,a],capture_output=True).stdout for a in ('0','5')] for b in ('clean','out')]; err='bytes differ, results '+('same' if r[0]==r[1] else 'DIFFER '+str(r))
        last=B('out'); st['ok']+=1
    else:
        st['fail']+=1
        if x.stderr!=b'\n'.join(l for l in y.stderr.split(b'\n') if not l.startswith((b'compile ',b'header ',b'link'))): err=f'message {x.stderr[:150]} / {y.stderr[:150]}'
        if last and (not os.path.exists('out') or B('out')!=last): err+=' failed build changed output'
    if err: st['bad']+=1; print(step,c,err)
    if step%40==39:
        for f in os.listdir('c'):
            if R.random()<.5: b=bytearray(B('c/'+f)); b[R.randrange(len(b))]^=1<<R.randrange(8) if b else 0; open('c/'+f,'wb').write(b)
print(st); shutil.rmtree(d)
sys.exit(bool(st['bad']))
