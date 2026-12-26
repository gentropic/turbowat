"""One small program per claim about edition 0.9. Writes a list for run.py."""
import json,re,sys
P=[]
HD='edition 0.9\nframes area32 auto\n'
LOG='fn e(x:i32)->i32 { store32(8,load32(8)*10+x); return x }\nfn t(x:i32)->bool { let _ = e(x); return true }\nfn log()->i32 { return load32(8) }\n'
def F(area,name,src,want,**k):
    H=HD
    if src.startswith('memory 3 3\n'): H='edition 0.9\nmemory 3 3\nframes area32 auto\n'; src=src[11:]
    if src.startswith('memory 2 2\n'): H='edition 0.9\nmemory 2 2\nframes area32 auto\n'; src=src[11:]
    P.append(dict(area=area,name=name,src=H+(LOG if re.search(r'\b(e|t|log)\(',src) else '')+src,want=want if want=='reject' else ({str(a):b for a,b in want.items()} if isinstance(want,dict) else {'0':want}),**k))
def B(area,name,body,want,pre='',**k): F(area,name,pre+('\n' if pre and not pre.endswith('\n') else '')+'export fn run(n:i32)->i32 {\n'+body+'\n}\n',want,**k)
def X(area,name,expr,want,pre='',**k): B(area,name,'return '+expr,want,pre,**k)
R='reject'
# ---- Source
a='source'
B(a,'adjacent statements','let x=1 return x',R); B(a,'semicolon','let x=1; return x',1); B(a,'trailing semicolon','let x=1; return x;',1)
B(a,'empty semicolon statement','let x=1;; return x',R); B(a,'leading operator','let x=2\n*3\nreturn x',R); B(a,'trailing operator','let x=2*\n3\nreturn x',6)
B(a,'bare return in value function','return\n1',R); B(a,'return ( wraps','return (\n1\n)',1)
B(a,'else on next line','let x=0\nif n==0 { x=5 }\nelse { x=6 }\nreturn x',{0:5,1:6}); B(a,'detached else','if n==0 { return 5 };\nelse { return 6 }',R)
B(a,'comment then else','let x=0\nif n==0 { x=5 } // why\n// more\nelse { x=6 }\nreturn x',{0:5,1:6}); B(a,'comment after operator','return 2 * // six\n 3',6)
B(a,'CR alone ends a line','let x=1\rreturn x',1); B(a,'CRLF','let x=1\r\nreturn x',1); B(a,'comment ends at CR','let x=1 // c\rreturn x',1)
B(a,'binary, hex, separators','return 0b1010+0xFF+1_000',1265)
for bad in ('1__0','1_','_1','0x','0b2','0x_1','1i7','1u8x','12abc','0o7'): X(a,'bad token '+bad,bad,R)
X(a,'-128i8','i32(-128i8)',-128); X(a,'128i8','i32(128i8)',R); X(a,'256u8','i32(256u8)',R); X(a,'u64 max literal','i32(18446744073709551615u64>>63)',1); X(a,'u64 over','i32(18446744073709551616u64>>63)',R)
X(a,"'A'","i32('A')",65); X(a,"'\\x41'","i32('\\x41')",65); X(a,"two-byte char","i32('é')",R); X(a,'empty char',"i32('')",R); X(a,'bad escape',"i32('\\q')",R)
B(a,'escapes in bytes','let s=b"\\0\\t\\n\\r\\\\\\"\\x7f"\nreturn i32(s.len)*1000+i32(s[6])',7127)
B(a,'bytes literal xFF','let s=b"\\xFF"\nreturn i32(s[0])',255); B(a,'text literal xFF','let s="\\xFF"\nreturn 1',R)
B(a,'raw unicode text','let s="é"\nreturn i32(s.len)',2); B(a,'b must touch','let s=b "x"\nreturn 1',R); B(a,'newline in string','let s="a\nb"\nreturn 1',R)
B(a,'signature','return 1',1); P[-1]['src']='\ufeff'+P[-1]['src']
B(a,'NUL in source','return 1 \0',R); B(a,'form feed is no space','return\f1',R)
B(a,'multi-line params and trailing pieces','return f(\n1,\n2\n)',3,'fn f(\na:i32,\nb:i32\n)->i32 { return a+b }')
B(a,'range next to literal','let s=0\nfor i in 0..3 { s+=i32(i) }\nreturn s',3)
F(a,'edition 0.10','export fn run(n:i32)->i32 { return 1 }',R,code='TW0044'); P[-1]['src']='edition 0.10\nexport fn run(n:i32)->i32 { return 1 }\n'
# ---- Names
a='names'
B(a,'private as identifier','let private=1; let namespace=2; let scan=3\nreturn private+namespace+scan',6); F(a,'private fn','private fn f()->i32 { return 1 }\nexport fn run(n:i32)->i32 { return f() }',R)
B(a,'initializer cannot see itself','let x=x+1\nreturn x',R); B(a,'const local','const x=n+1\nreturn x',{0:1}); B(a,'const local not writable','const x=n+1\nx=2\nreturn x',R)
B(a,'const from call','const x=e(4)\nreturn x',4); B(a,'const record field write','const p=P{x:1}\np.x=2\nreturn p.x',R,'struct P { x:i32 }'); B(a,'const array element write','const q=[1,2]\nq[0]=5\nreturn q[0]',R)
B(a,'shadow','let x=1\nif n==0 { let x=2; return x }\nreturn x',R); B(a,'siblings reuse','if n==0 { let x=2; return x }\nif n==1 { let x=3; return x }\nreturn 0',{0:2,1:3})
B(a,'parameter is writable','n+=1\nreturn n',1); B(a,'loop name immutable','for i in 0..3 { i=5 }\nreturn 0',R); B(a,'match binder immutable?','let o:?i32=Some(1)\nreturn match o { Some(v)=>v, None=>0 }',1)
F(a,'duplicate function','fn f()->i32 { return 1 }\nfn f()->i32 { return 2 }\nexport fn run(n:i32)->i32 { return f() }',R)
F(a,'function and constant share a name','const f=1\nfn f()->i32 { return 2 }\nexport fn run(n:i32)->i32 { return f() }',R)
F(a,'function and record share a name','struct f { x:i32 }\nfn f()->i32 { return 2 }\nexport fn run(n:i32)->i32 { return f() }',R)
F(a,'constant and record share a name','struct f { x:i32 }\nconst f=2\nexport fn run(n:i32)->i32 { return f }',R)
F(a,'enum and record share a name','struct f { x:i32 }\nenum f { A }\nexport fn run(n:i32)->i32 { return 1 }',R)
F(a,'two constants','const c=1\nconst c=2\nexport fn run(n:i32)->i32 { return c }',R)
F(a,'duplicate field','struct P { x:i32, x:i32 }\nexport fn run(n:i32)->i32 { return 1 }',R); F(a,'duplicate case','enum E { A, A }\nexport fn run(n:i32)->i32 { return 1 }',R)
F(a,'duplicate parameter','fn f(a:i32,a:i32)->i32 { return a }\nexport fn run(n:i32)->i32 { return f(1,2) }',R)
F(a,'field and method share a name','struct P { x:i32 }\nfn P.x(p:P)->i32 { return 9 }\nexport fn run(n:i32)->i32 { return 1 }',R)
F(a,'div_u reserved','fn div_u(a:i32,b:i32)->i32 { return 8 }\nexport fn run(n:i32)->i32 { return div_u(6,2) }',R)
for x in ('load32','store8','i32','u8','sizeof','bits'): F(a,'redefine '+x,f'fn {x}(a:i32)->i32 {{ return 8 }}\nexport fn run(n:i32)->i32 {{ return 1 }}',R)
F(a,'forward everything','const A=B+1\nconst B=S*2\nconst S=3\nstruct P { q:[S]Q }\nstruct Q { x:i32 }\nexport fn run(n:i32)->i32 { return g(A) }\nfn g(x:i32)->i32 { return x }',7)
F(a,'constant cycle','const A=B\nconst B=A\nexport fn run(n:i32)->i32 { return A }',R,code='TW0050'); F(a,'type cycle','struct P { q:Q }\nstruct Q { p:P }\nexport fn run(n:i32)->i32 { return 1 }',R,code='TW0050')
F(a,'mutual recursion','fn ev(n:i32)->bool { if n==0 { return true }; return od(n-1) }\nfn od(n:i32)->bool { if n==0 { return false }; return ev(n-1) }\nexport fn run(n:i32)->i32 { return i32(ev(n)) }',{10:1,7:0})
# ---- Arithmetic
a='arithmetic'
for ex,w in [('i32(u8(300))',44),('i32(i8(255))',-1),('2147483647+1+n',-2147483648),('i32(~u8(255))',0),('i32(u8(200)+100)',44),('i32(u8(200)+100u16)',300),('i32(-u8(1))',255),('i32(u8(1)-2)',255),
  ('i32(u8(1)<<9)',2),('i32(i8(-128)>>1)',-64),('i32(i8(-128)>>>1)',64),('i32(u8(255)*u8(255))',1),('-7/2',-3),('-7%2',-1),('7%-2',1),('i32(i8(127)+1)',-128),('i32(i64(u32(-1))>>4)',268435455),
  ('i32(bool(1))',1),('i32(true)',1),('i32(true ^ true)',0),('i32(u8(200)>i8(-1))',1),('i32(u32(-1)>0i32)',1),('i32(-1i32<0u32)',1),('i32(-1)-(-2147483648)',2147483647),('i32(-2147483648)%-1',0)]: X(a,ex,ex,w);
for ex in ['1/n','1%n','i32(bool(n+2))','(n+-2147483648)/-1','i32(i8(-128)/i8(n-1))']: X(a,'trap '+ex,ex,'trap')
for ex in ['i32(u8(200)+300)','i32(1u64+1i64)','i32(true+1)','i32(true&1)','1+true','i32(!n)','i32(n&&true)','1<2<3','i32(-1<0u32)','i32(u8(1)+(-1))','i32(u64(1)>-1)']: X(a,'reject '+ex,ex,R)
B(a,'integer condition','if n { return 1 }\nreturn 0',R); B(a,'while integer','while n { return 1 }\nreturn 0',R)
B(a,'let u8 = 300','let x:u8=300\nreturn i32(x)',R); B(a,'let u8 = i32','let x:u8=n\nreturn i32(x)',R); B(a,'let i32 = u16','let x:i32=u16(7)\nreturn x',7); B(a,'let u16 = i8','let x:u16=i8(1)\nreturn 1',R); B(a,'let i64=u32','let x:i64=u32(-1)\nreturn i32(x>>1)',2147483647)
B(a,'destination does not widen','let k=50000+n\nlet x:i64=k*k\nreturn i32(x>>4)',-112185456); B(a,'compound wraps','let x:u8=200\nx+=100\nreturn i32(x)',44); B(a,'compound wider','let x:u8=200\nx+=300u16\nreturn i32(x)',R)
for op,w in (('-=','100'),('*=','32'),('/=','2'),('%=','0'),('<<=','128'),('>>=','12'),('>>>=','12'),('&=','64'),('|=','236'),('^=','172')): B(a,'compound '+op,f'let x:u8=200\nx{op}100\nreturn i32(x)',int(w))
B(a,'short circuit','let a=false && t(1); let b=true || t(2)\nreturn log()',0); B(a,'eager','let a=false & t(1); let b=true | t(2)\nreturn log()',12)
B(a,'precedence && ||','return i32(true || t(1) && false)*10+log()',10); B(a,'bitwise vs compare','return i32((6 & 3) == 2)',1)
B(a,'compare bools','return i32((n==0)==true)',1); B(a,'typed count shift','return 1<<u8(3)',8); B(a,'shift count i64','return 1<<(i64(3)+i64(n))',8); B(a,'shift count masks','return 1<<(n+33)',2); B(a,'shift bool count','return 1<<true',R)
B(a,'checkedAdd','return match checkedAdd(u8(200),100) { Some(v)=>i32(v), None=>-1 }',-1); B(a,'saturatingSub','return i32(saturatingSub(u8(1),2))',0); B(a,'overflowingMul','let v,o=overflowingMul(u8(200),2)\nreturn i32(v)*10+i32(o)',1441)
B(a,'const vs runtime of i64 mul','return i32(K>>32)+i32(((i64(n)+5000000000i64)*3)>>32)',6,'const K:i64=5000000000i64*3')
# ---- Values
a='values'
B(a,'copy independence','let p=P{x:1,y:[1,2]}\nlet q=p\nq.y[0]=9; q.x=7\nreturn p.y[0]*10+p.x',11,'struct P { x:i32, y:[2]i32 }')
B(a,'swap','let x=1; let y=2\nx,y=y,x\nreturn x*10+y',21); B(a,'x,x = ','let x=1\nx,x=(1,2)\nreturn x',R); B(a,'swap parens','let x=1; let y=2\nx,y=(y,x)\nreturn x*10+y',21)
B(a,'rotate records','let x=P{x:1}; let y=P{x:2}; let z=P{x:3}\nx,y,z=y,z,x\nreturn x.x*100+y.x*10+z.x',231,'struct P { x:i32 }')
B(a,'index once before delta','let q=[1,2]\nq[e(1)]+=e(3)\nreturn log()*10+q[1]',135); B(a,'bounds before delta','let q=[1,2]\nq[n+2]+=e(3)\nreturn log()','trap')
B(a,'zero ?i32','let q:[4]?i32=[]\nreturn match q[n] { Some(v)=>v, None=>7 }',7); B(a,'zero Result','let q:[4]Result(i32,i32)=[]\nreturn 1',R); B(a,'zero enum','let q:[2]E=[]\nreturn 1',R,'enum E { A, B }')
B(a,'zero struct with enum','let q:[2]P=[]\nreturn 1',R,'enum E { A, B }\nstruct P { x:i32, e:E }'); B(a,'zero product with Result','let q:[2](i32,Result(i32,i32))=[]\nreturn 1',R)
B(a,'None alone','let x=None\nreturn 1',R,code='TW0054'); B(a,'[None] alone','let x=[None]\nreturn 1',R,code='TW0054'); B(a,'[None,Some]','let x=[None,Some(7u64)]\nreturn match x[1] { Some(v)=>i32(v), None=>0 }',7)
B(a,'ragged','let x=[[1],[1,2]]\nreturn 1',R); B(a,'mixed array','let x=[1u8,2u16]\nreturn 1',R); B(a,'bare after typed','let x=[1,2u8]\nreturn i32(x[0]+255)',0)
B(a,'match both orders','let m=match n { _=>1 }\nreturn m',R)
for i,(x,y) in enumerate([('[None]','[Some(7u64)]'),('[Some(7u64)]','[None]')]): B(a,f'arm order {i}',f'let m=match e0(n) {{ A=>{x}, B=>{y} }}\nreturn match m[0] {{ Some(v)=>i32(v), None=>-1 }}',{0:[-1,7][i],1:[7,-1][i]},'enum E { A, B }\nfn e0(n:i32)->E { if n==0 { return E.A }; return E.B }')
B(a,'discard twice','let _=e(1); let _=e(2); _=e(3)\nreturn log()',123); B(a,'match in condition','let o:?i32=Some(n)\nif match o { Some(v)=>v==0, None=>false } { return 1 }\nreturn 2',{0:1,5:2})
B(a,'match in arithmetic','let o:?i32=Some(n)\nreturn 2+match o { Some(v)=>v, None=>1 }*3',{5:17}); B(a,'match assigned','let o:?i32=None\nlet x=0\nx=match o { Some(v)=>v, None=>4 }\nreturn x',4)
# ---- Products
a='products'
B(a,'nested projection','let p=((1,2u8),[(3,4)])\nreturn p.0.0*100+i32(p.0.1)*10+p.1[0].1',124); B(a,'assign component','let p=(1,2)\np.0=5\nreturn p.0*10+p.1',52); B(a,'projection out of range','let p=(1,2)\nreturn p.2',R)
B(a,'projection suffix','let p=(1,2)\nreturn p.0u8',R); B(a,'literal projection effects','return (e(1),e(2)).0*100+log()',112); B(a,'exact unpack','let a:i64,b:i32=(1i32,2)\nreturn b',R); B(a,'literal unpack typed','let a:u8,b:i64=(1,2)\nreturn i32(a)+i32(b)',3)
B(a,'arity mismatch','let a,b=(1,2,3)\nreturn a',R); B(a,'product parameter','return f((1,2))',3,'fn f(p:(i32,i32))->i32 { return p.0+p.1 }'); B(a,'products not spread','return f((1,2))',R,'fn f(a:i32,b:i32)->i32 { return a+b }')
B(a,'forward','let p=g()\nlet a,b=g()\nreturn p.0+p.1*10+a*100+b*1000',2121,'fn f()->(i32,i32) { return 1,2 }\nfn g()->(i32,i32) { return f() }')
B(a,'array of products','let q=[(1,2),(3,4)]\nlet s=0\nfor p in q { s=s*10+p.0+p.1 }\nreturn s',37); B(a,'product in record','let r=R2{p:(1,2u8)}\nr.p.1=9\nreturn r.p.0+i32(r.p.1)',10,'struct R2 { p:(i32,u8) }')
B(a,'product in option','let o:?(i32,u8)=Some((4,5))\nreturn match o { Some(p)=>p.0*10+i32(p.1), None=>0 }',45); B(a,'copy independent','let p=(1,[1,2])\nlet q=p\nq.1[0]=9\nreturn p.1[0]',1); B(a,'compare products','return i32((1,2)==(1,2))',R)
B(a,'widening return from literal','let p=f()\nreturn i32(p.0>>32)+p.1',2,'fn f()->(i64,i32) { return 4294967296,1 }'); B(a,'unpack discard','let _,b=(e(1),2)\nreturn b*10+log()',21); B(a,'mixed discards','let _,b,_=(1,2,3)\nreturn b',2)
B(a,'three deep','let p=(1,(2,(3,4)))\nlet a,q=p\nlet b,r=q\nreturn a*1000+b*100+r.0*10+r.1',1234)
# ---- Calls and constants
a='calls'
PA='fn pair(a:i32,b:i32)->(i32,i32) { return a,b }'
B(a,'written order','let p=pair(b=e(1),a=e(2))\nreturn p.0*1000+p.1*100+log()',2112,PA); B(a,'dup label','let p=pair(1,a=2)\nreturn 1',R,PA); B(a,'positional after label','let p=pair(a=1,2)\nreturn 1',R,PA); B(a,'unknown label','let p=pair(1,c=2)\nreturn 1',R,PA); B(a,'missing','let p=pair(1)\nreturn 1',R,PA)
KW='fn f(a:i32,*,t:bool=false)->i32 { return a*10+i32(t) }'
B(a,'kw ok','return f(2,t=true)+f(1)',31,KW); B(a,'kw positional','return f(2,true)',R,KW); F(a,'star last','fn f(a:i32,*)->i32 { return a }\nexport fn run(n:i32)->i32 { return f(1) }',R); F(a,'two stars','fn f(a:i32,*,b:i32,*,c:i32)->i32 { return a }\nexport fn run(n:i32)->i32 { return f(1,b=1,c=1) }',R)
B(a,'default required after optional','return f(b=2)',12,'fn f(a:i32=1,b:i32)->i32 { return a*10+b }'); B(a,'aggregate default fresh','let x=f()\nreturn x*10+f()',11,'fn f(p:[2]i32=[0,1])->i32 { p[0]+=1; return p[0] }'); F(a,'bad default in unused fn','fn f(a:u8=300)->i32 { return 1 }\nexport fn run(n:i32)->i32 { return 1 }',R); F(a,'default traps','fn f(a:i32=1/0)->i32 { return 1 }\nexport fn run(n:i32)->i32 { return 1 }',R)
ME='struct P { x:i32 }\nfn P.add(p:P,d:i32)->i32 { return p.x+d }\nfn mk(x:i32)->P { return P{x:e(x)} }\nfn twice(p:P)->i32 { return p.x*2 }'
B(a,'method, qualified','let p=P{x:1}\nreturn p.add(2)*10+P.add(p,3)',34,ME); B(a,'temporary receiver','return mk(4).add(e(2))*100+log()',642,ME); B(a,'ordinary function as method','return P{x:4}.twice()',8,ME); B(a,'method in statement','let p=P{x:1}\np.add(2)\nreturn 1',1,ME); B(a,'array element receiver','let q=[P{x:1},P{x:5}]\nreturn q[1].add(1)',6,ME)
B(a,'deferred method','let p=P{x:1}\nif true { defer p.note(); p.x=5 }\nreturn log()',1,'struct P { x:i32 }\nfn P.note(p:P) { let _=e(p.x) }')
F(a,'missing return','fn f(n:i32)->i32 { if n==0 { return 1 } }\nexport fn run(n:i32)->i32 { return f(n) }',R); F(a,'both return','fn f(n:i32)->i32 { if n==0 { return 1 } else { return 2 } }\nexport fn run(n:i32)->i32 { return f(n) }',{0:1,1:2}); F(a,'while true needs no return','fn f(n:i32)->i32 { while true { n+=1; if n>5 { return n } } }\nexport fn run(n:i32)->i32 { return f(n) }',6)
F(a,'void value','fn v() {}\nexport fn run(n:i32)->i32 { return v() }',R); F(a,'return value from void','fn v() { return 1 }\nexport fn run(n:i32)->i32 { return 1 }',R)
a='constants'
F(a,'comptime with const local','comptime fn f(n:i32)->i32 { const a=n*2; if a>5 { return a }; return 0 }\nconst K=f(3)\nexport fn run(n:i32)->i32 { return K+f(1) }',6)
F(a,'comptime with runtime arg','comptime fn f(n:i32)->i32 { return n }\nexport fn run(n:i32)->i32 { return f(n) }',R); F(a,'ordinary fn in const','fn f(n:i32)->i32 { return n }\nconst K=f(3)\nexport fn run(n:i32)->i32 { return K }',R)
F(a,'recursion','comptime fn f(n:i32)->i32 { if n==0 { return 0 }; return f(n-1) }\nconst K=f(3)\nexport fn run(n:i32)->i32 { return K }',R); F(a,'unused body checked','comptime fn f(n:i32)->i32 { return true }\nexport fn run(n:i32)->i32 { return 1 }',R)
F(a,'comptime mutation','comptime fn f(n:i32)->i32 { let a=n; a+=1; return a }\nconst K=f(3)\nexport fn run(n:i32)->i32 { return K }',R); F(a,'comptime falls through','comptime fn f(n:i32)->i32 { if n==0 { return 1 } }\nexport fn run(n:i32)->i32 { return 1 }',R)
X(a,'comptime(expr)','comptime(3*4)+n',12); X(a,'comptime(runtime)','comptime(n)',R); X(a,'comptime trap','comptime(1/0)',R); F(a,'skip trap','const K=false && 1/0==1\nexport fn run(n:i32)->i32 { return i32(K) }',0); F(a,'reach trap','const K=true && 1/0==1\nexport fn run(n:i32)->i32 { return i32(K) }',R); F(a,'skip cycle','const A=false && B\nconst B=A\nexport fn run(n:i32)->i32 { return i32(A) }',R)
F(a,'const match','enum E { A, V(i32) }\nconst K=match E.V(4) { A=>1/0, V(x)=>x*x }\nexport fn run(n:i32)->i32 { return K }',16); F(a,'const match missing','enum E { A, V(i32) }\nconst K=match E.A { A=>1 }\nexport fn run(n:i32)->i32 { return K }',R); F(a,'const match wildcard','enum E { A, C, D }\nconst K=match E.D { A=>1, _=>2 }\nexport fn run(n:i32)->i32 { return K }',2)
F(a,'const option','comptime fn f(n:i32)->?i32 { if n==0 { return None }; return Some(n) }\nconst K=f(3)\nexport fn run(n:i32)->i32 { return (K orelse 9)+(f(0) orelse 40) }',43); F(a,'const orelse','const O:?i32=None\nconst K=O orelse 5\nexport fn run(n:i32)->i32 { return K }',5)
F(a,'const array index call','comptime fn f(i:i32)->i32 { const t=[3,5,7]; return t[i] }\nconst K=f(1)\nexport fn run(n:i32)->i32 { return K }',5); F(a,'const index oob','const T=[3,5]\nconst K=T[2]\nexport fn run(n:i32)->i32 { return K }',R); F(a,'array count from comptime','comptime fn f(n:i32)->i32 { return n+1 }\nexport fn run(n:i32)->i32 { let q:[f(2)]i32=[]; return i32(q.len) }',3)
F(a,'const record order','struct P { x:i32, y:i32 }\nconst K=P{x:1,y:2}\nexport fn run(n:i32)->i32 { return K.x*10+K.y }',12); F(a,'sizeof','struct P { x:u8, y:i32 }\nexport fn run(n:i32)->i32 { return i32(sizeof(P)) }',5); F(a,'const len','const T=[1,2,3]\nconst N=T.len\nexport fn run(n:i32)->i32 { return i32(N) }',3)
F(a,'const product','const P=(1,2u8)\nexport fn run(n:i32)->i32 { return P.0+i32(P.1) }',3); F(a,'const u8 wraps','const A=200u8+100\nexport fn run(n:i32)->i32 { return i32(A) }',44); F(a,'typed const range','const A:u8=256\nexport fn run(n:i32)->i32 { return i32(A) }',R); F(a,'const assigned','const A=1\nexport fn run(n:i32)->i32 { A=2; return A }',R)
F(a,'keyword-only comptime','comptime fn f(a:i32,*,b:i32=a0)->i32 { return a*10+b }\nconst a0=4\nconst K=f(1)+f(1,b=2)\nexport fn run(n:i32)->i32 { return K }',26)
# ---- Memory
a='memory'
M='memory 2 2\n'
B(a,'load64 store64','store64(3,0x1122334455667788)\nreturn load32(4)',0x44556677,M); B(a,'store64 end','store64(65529,1)\nreturn 1','trap',M); B(a,'store64 last','store64(65528,1)\nreturn i32(load64(65528))',1,M); B(a,'load64 type','let x:u64=load64(0)\nreturn 1',R,M); B(a,'load64 negative','return i32(load64(-4))','trap',M)
# ---- Errors
a='errors'
ER='fn f(n:i32)->Result(i32,u8) { if n<0 { return Err(u8(-n)) }; return Ok(n) }\nfn o(n:i32)->?i32 { if n<0 { return None }; return Some(n) }'
B(a,'try identical error','return match g(n) { Ok(v)=>v, Err(x)=>-i32(x) }',{3:6,-4:-4},ER+'\nfn g(n:i32)->Result(i32,u8) { return Ok(try f(n)*2) }'); B(a,'try different error','return 1',R,ER+'\nfn g(n:i32)->Result(i32,u16) { return Ok(try f(n)) }'); B(a,'try option in result','return 1',R,ER+'\nfn g(n:i32)->Result(i32,u8) { return Ok(try o(n)) }'); B(a,'try in non-fallible','return try f(n)',R,ER)
B(a,'drop result','f(n)\nreturn 1',R,ER); B(a,'drop option','o(n)\nreturn 1',R,ER); B(a,'orelse lazy','return (o(0) orelse e(1))+log()',0,ER); B(a,'orelse chain','return o(-1) orelse o(-2) orelse 7',7,ER); B(a,'orelse type','return o(0) orelse 1i64',R,ER); B(a,'orelse on result','return f(0) orelse 1',R,ER)
B(a,'catch with locals','let v=f(n) catch x { let k=i32(x); if k>2 { return k } else { return 0 } }\nreturn v+100',{1:101,-2:0,-5:5},ER); B(a,'catch fallthrough','let v=f(n) catch x { let k=1 }\nreturn v',R,ER,code='TW0056'); B(a,'catch break','let s=0\nwhile true { let v=f(2-s) catch x { break }; s+=1; let _=v }\nreturn s',3,ER)
B(a,'catch while true exits','let v=f(n) catch x { while true { } }\nreturn v',{1:1},ER); B(a,'catch match exits','let v=f(n) catch x { return match x { _=>1 } }\nreturn v',R,ER)
B(a,'inline catch in call','return g(f(n) catch x { note(); return 5 },e(2))*10+log()',{1:32,-1:5},ER+'\nfn note() { let _=e(9) }\nfn g(a:i32,b:i32)->i32 { return a+b }'); B(a,'orelse break defers','let s=0\nwhile true { defer e2(3); let v=o(1-s) orelse break; s+=1; let _=v }\nreturn s*1000+log()',2333,ER+'\nfn e2(n:i32) { let _=e(n) }')
B(a,'orelse continue counted','let s=0\nfor i in 0..5 { let v=o(i32(i)-2) orelse continue; s=s*10+v }\nreturn s',12,ER)
SV='fn l(x:i32) { let _=e(x) }\nfn save(x:i32)->?i32 { defer l(1); errdefer l(2); if x==0 { return None }; defer l(3); return Some(x) }'
B(a,'spec save example','let _=save(n)\nreturn log()',{0:21,1:31},SV); B(a,'defer captures now','let x=1\nif true { defer l(x); x=5 }\nreturn log()',1,SV); B(a,'defer block sees later','let x=1\nif true { defer { l(x) }; x=5 }\nreturn log()',5,SV); B(a,'return in defer','defer { return 1 }\nreturn 2',R); B(a,'break in defer','while true { defer { break }; return 1 }\nreturn 2',R); B(a,'try in defer','return 1',R,ER+'\nfn g()->?i32 { defer { let _=try o(1) }; return None }')
B(a,'errdefer inner block','let _=g(n)\nreturn log()',{0:12},SV+'\nfn g(n:i32)->?i32 { if n==0 { errdefer l(9); l(1) }; l(2); return None }'); B(a,'return value staged','return g()*10+log()',15,'fn g()->i32 { let x=1; defer { x=e(5) }; return x }'); B(a,'errdefer on try','let _=g(-1)\nreturn log()',4,SV+'\n'+ER+'\nfn g(n:i32)->?i32 { errdefer l(4); let v=try o(n); return Some(v) }')
B(a,'errdefer on orelse return None','let _=g(-1)\nreturn log()',4,SV+'\n'+ER+'\nfn g(n:i32)->?i32 { errdefer l(4); let v=o(n) orelse return None; return Some(v) }'); B(a,'void result','return match g(n) { Ok=>1, Err(x)=>i32(x) }',{0:1,1:7},'fn g(n:i32)->Result(void,u8) { if n==1 { return Err(7) }; return Ok }'); B(a,'result literal order fail','let x=5\nx=f(-1) catch q { return x }\nreturn x',5,ER)
# ---- Data and matching
a='data'
EN='enum E { A, B(i32), C(P) }\nstruct P { x:i32, y:i32 }\nfn mk(n:i32)->E { if n==0 { return E.A }; if n==1 { return E.B(5) }; return E.C(P{x:1,y:2}) }'
B(a,'match payloads','return match mk(n) { A=>0, B(v)=>v, C(p)=>p.x*10+p.y }',{0:0,1:5,2:12},EN); B(a,'nonexhaustive','return match mk(n) { A=>0, B(v)=>v }',R,EN); B(a,'dup arm','return match mk(n) { A=>0, A=>1, B(v)=>v, C(p)=>1 }',R,EN); B(a,'wildcard last','return match mk(n) { B(v)=>v, _=>9 }',{0:9,1:5},EN); B(a,'wildcard first','return match mk(n) { _=>9, B(v)=>v }',R,EN); B(a,'useless wildcard','return match mk(n) { A=>0, B(v)=>v, C(p)=>1, _=>2 }',R,EN)
B(a,'payload omitted','return match mk(n) { A=>0, B=>1, C(p)=>1 }',R,EN); B(a,'payload wildcard','return match mk(n) { A=>0, B(_)=>1, C(_)=>2 }',{0:0,1:1,2:2},EN); B(a,'subject once','return match o(e(1)) { Some(v)=>v, None=>0 }*10+log()',11,'fn o(n:i32)->?i32 { return Some(n) }'); B(a,'contextual case','let x:E=B(3)\nreturn match x { B(v)=>v, _=>0 }',3,EN); B(a,'record dup field','let p=P{x:1,x:2,y:1}\nreturn 1',R,EN); B(a,'record missing','let p=P{x:1}\nreturn 1',R,EN)
B(a,'table dispatch','return match m(n) { A=>1, B=>2, C=>3, D=>4, F=>5, G(v)=>v }',{0:1,3:4,5:50},'enum M { A, B, C, D, F, G(i32) }\nfn m(n:i32)->M { if n==0 { return M.A }; if n==3 { return M.D }; return M.G(n*10) }'); B(a,'match on integer','return match n { 0=>1, _=>2 }',R)
# ---- Loops
a='loops'
B(a,'reversed range','let s=0\nfor i in 3..2 { s+=1 }\nreturn s',0); B(a,'defer per iteration','for i in 0..3 { defer l(i32(i)+1); if i==1 { continue } }\nreturn log()',123,'fn l(x:i32) { let _=e(x) }'); B(a,'endpoints once','for i in e(0)..e(3) { let _=e(1) }\nreturn log()',3111); B(a,'range at type max','let s=0\nfor i in 253u8..255u8 { s+=1; if s>9 { return -1 } }\nreturn s',2); B(a,'i32 max','let s=0\nfor i in 2147483645..2147483647 { s+=1; if s>9 { return -1 } }\nreturn s',2)
B(a,'endpoint contextual','let s=0\nlet hi:u8=3\nfor i in 0..hi { s+=i32(i) }\nreturn s',3); B(a,'u32 range high','let s=0\nfor i in 4294967290u32..4294967294u32 { s+=1; if s>9 { return -1 } }\nreturn s',4); B(a,'i64 range','let s=0\nfor i in 5000000000i64..5000000003 { s+=i32(i-4999999999) }\nreturn s',6); B(a,'indexed','let s=0\nfor i,x in [5,6] { s=s*10+x+i32(i) }\nreturn s',57); B(a,'mutate during iteration','let q=[1,2]\nfor x in q { q[0]=5 }\nreturn 1',R,code='TW0053'); B(a,'break outside','break\nreturn 1',R)
B(a,'else if','if n==0 { return 1 } else if n==1 { return 2 } else { return 3 }',{0:1,1:2,2:3})
B(a,'element is a copy','let s=0\nlet q=[P{x:1}]\nfor p in q { s+=p.x }\nq[0].x=9\nreturn s*10+q[0].x',19,'struct P { x:i32 }'); B(a,'iterate call once','let s=0\nfor x in f() { s+=x }\nreturn s*10+log()',31,'fn f()->[2]i32 { return [e(1),2] }')
# ---- Arrays and loans
a='loans'
Q='let q=[1,2,3]\n'; SP='struct P { q:[3]i32, z:i32 }\n'
def W(name,body,pre=''): B(a,name,body,R,pre)
W('element','%slet s:[]i32=q[:]\nq[0]=5\nreturn s[0]'%Q); P[-1]['code']='TW0053'
W('compound',Q+'let s:[]i32=q\nq[0]+=1\nreturn s[0]'); W('whole array',Q+'let s:[]i32=q\nq=[4,5,6]\nreturn s[0]'); W('swap',Q+'let r=[4,5,6]\nlet s:[]i32=q\nq,r=r,q\nreturn s[0]'); W('unpack into it',Q+'let s:[]i32=q\nlet k=0\nq,k=([4,5,6],1)\nreturn s[0]')
W('call result',Q+'let s:[]i32=q\nq=f()\nreturn s[0]','fn f()->[3]i32 { return [7,8,9] }'); W('try result',Q+'let s:[]i32=q\nq=f(n) catch x { return x }\nreturn s[0]','fn f(n:i32)->Result([3]i32,i32) { return Ok([7,8,9]) }'); W('orelse',Q+'let s:[]i32=q\nlet o:?[3]i32=Some([7,8,9])\nq=o orelse return 1\nreturn s[0]'); W('match',Q+'let s:[]i32=q\nq=match n==0 { true=>[7,8,9], false=>[1,1,1] }\nreturn s[0]')
W('field of record','let p=P{q:[1,2,3],z:1}\nlet s:[]i32=p.q\np.q[0]=9\nreturn s[0]',SP); W('record replaced','let p=P{q:[1,2,3],z:1}\nlet s:[]i32=p.q[:]\np=P{q:[8,9,9],z:1}\nreturn s[0]',SP); W('field array replaced','let p=P{q:[1,2,3],z:1}\nlet s:[]i32=p.q[:]\np.q=[8,9,9]\nreturn s[0]',SP)
W('row of nested array','let m=[[1,2],[3,4]]\nlet s:[]i32=m[1]\nm[1][0]=9\nreturn s[0]'); W('row replaced','let m=[[1,2],[3,4]]\nlet s:[]i32=m[1]\nm[1]=[8,9]\nreturn s[0]'); W('product component','let p=([1,2,3],1)\nlet s:[]i32=p.0\np.0[0]=9\nreturn s[0]'); W('product replaced','let p=([1,2,3],1)\nlet s:[]i32=p.0\np=([7,8,9],1)\nreturn s[0]')
W('slice of slice',Q+'let s:[]i32=q[1:]\nlet u:[]i32=s[1:]\nq[2]=9\nreturn u[0]'); W('slice of slice from inner scope',Q+'if true { let s:[]i32=q[1:]; let u:[]i32=s[1:]; q[2]=9; return u[0] }\nreturn 0'); W('sibling scope still held',Q+'let s:[]i32=q\nif n==0 { let u:[]i32=q; let _=u[0] }\nq[0]=9\nreturn s[0]')
W('in nested loop',Q+'let s:[]i32=q\nfor i in 0..2 { q[i]=9 }\nreturn s[0]'); W('in defer block',Q+'let s:[]i32=q\nif true { defer { q[0]=9 } }\nreturn s[0]'); W('in catch handler',Q+'let s:[]i32=q\nlet v=f() catch x { q[0]=9; return s[0] }\nreturn v','fn f()->Result(i32,i32) { return Err(1) }')
W('iterate then write element',Q+'for x in q { q[0]=x }\nreturn 1'); W('iterate then replace',Q+'for x in q { q=[9,9,9] }\nreturn 1'); W('iterate field','let p=P{q:[1,2,3],z:1}\nfor x in p.q { p.q[2]=9 }\nreturn 1',SP); W('iterate field, replace record','let p=P{q:[1,2,3],z:1}\nfor x in p.q { p=P{q:[9,9,9],z:1} }\nreturn 1',SP); W('iterate row','let m=[[1,2],[3,4]]\nfor x in m[0] { m[0][1]=9 }\nreturn 1'); W('iterate slice',Q+'for x in q[1:] { q[2]=9 }\nreturn 1'); W('iterate product part','let p=([1,2,3],1)\nfor x in p.0 { p.0[2]=9 }\nreturn 1'); W('iterate, swap',Q+'let r=[4,5,6]\nfor x in q { q,r=r,q }\nreturn 1')
W('reassign slice to inner array',Q+'let s:[]i32=q[:1]\nif true { let r=[7,8]; s=r[:] }\nreturn s[0]'); W('return slice of local','let s:[]i32=f()\nreturn s[0]','fn f()->[]i32 { let q=[1,2]; return q[:] }'); W('return slice of parameter array','let s:[]i32=f([1,2])\nreturn s[0]','fn f(q:[2]i32)->[]i32 { return q[:] }'); W('slice in record','let p=S{s:q}\nreturn 1','struct S { s:[]i32 }'); W('slice of temporary','let s:[]i32=f()\nreturn s[0]','fn f()->[2]i32 { return [1,2] }'); W('write through shared slice',Q+'let s:[]i32=q\ns[0]=1\nreturn 1')
B(a,'write after scope',Q+'if true { let s:[]i32=q; let _=s[0] }\nq[0]=5\nreturn q[0]',5); B(a,'other array writable',Q+'let r=[1]\nlet s:[]i32=q\nr[0]=5\nreturn r[0]+s[0]',6); B(a,'loop reborrow',Q+'let k=0\nfor i in 0..2 { q[0]=i+3; let v:[]i32=q; k+=v[0] }\nreturn k',7); B(a,'break releases',Q+'while true { let v:[]i32=q; break }\nq[0]=6\nreturn q[0]',6); B(a,'write element while iterating a copy',Q+'let r=q\nfor x in r { q[0]+=x }\nreturn q[0]',7)
B(a,'record other field writable','let p=P{q:[1,2,3],z:1}\nlet s:[]i32=p.q\np.z=9\nreturn s[0]+p.z',10,SP)
B(a,'borrowed argument while written','return f(q[:],e(4))',R); B(a,'slice bounds',Q+'let s:[]i32=q[1:n]\nreturn s.len',{3:2,1:0,0:'trap',4:'trap',-1:'trap'}); B(a,'negative index','let q=[1,2]\nreturn q[n]',{-1:'trap',2:'trap',1:2}); B(a,'i64 index','let q=[1,2]\nreturn q[4294967296+i64(n)]',R); B(a,'u32 index','let q=[1,2]\nreturn q[u32(n)]',{1:2,-1:'trap'}); B(a,'u8 index','let q=[1,2]\nreturn q[u8(n)]',{1:2,256:1,-1:'trap'}); B(a,'zero-length array','let q:[0]i32=[]\nreturn 1',R)
B(a,'nested bounds','let m=[[1,2],[3,4]]\nreturn m[n][n]',{1:4,2:'trap',-1:'trap'}); B(a,'slice of slice bounds',Q+'let s:[]i32=q[:2]\nlet u:[]i32=s[1:n]\nreturn u[0]',{2:2,3:'trap',1:'trap'})
# ---- Modules
a='modules'
def MOD(name,main,files,want,**k): F(a,name,main,want,files={f:'edition 0.9\nframes area32 auto\n'+s for f,s in files.items()},**k)
G={'geo/v.tw':'export area32 fn size()->i32 { return 2 }\nexport struct Id { x:i32 }\nstruct Priv { x:i32 }\nexport area32 fn Id.up(i:Id)->i32 { return i.x+1 }\nexport area32 fn mk(x:i32)->Id { return Id{x:x} }\nexport const Bias=7\nconst Secret=9\nexport enum Col { Red, Blue(i32) }\nexport area32 fn d(x:i32=Bias*2)->i32 { return x }\nfn hidden()->i32 { return 3 }\n','w.tw':'export struct Id { x:i32 }\nexport area32 fn take(i:Id)->i32 { return i.x }\n'}
M1='import geo.v as v\nimport w\nexport fn run(n:i32)->i32 { return '
MOD('qualified call',M1+'v.size() }',G,2); MOD('private fn',M1+'v.hidden() }',G,R); MOD('private const',M1+'v.Secret }',G,R); MOD('const',M1+'v.Bias }',G,7); MOD('method',M1+'v.mk(3).up() }',G,4); MOD('same-shape nominal',M1+'w.take(v.mk(3)) }',G,R); MOD('enum',M1+'match v.Col.Blue(4) { Red=>0, Blue(x)=>x } }',G,4); MOD('default from provider const','const Bias=1\n'+M1.replace('import','import',1)+'v.d()+Bias }',G,R); MOD('default',M1+'v.d() }',G,14); MOD('private type',M1+'v.Priv{x:1}.x }',G,R); MOD('unqualified',M1+'size() }',G,R)
MOD('call a constant',M1+'v.Bias() }',G,R); MOD('cycle','import a1\nexport fn run(n:i32)->i32 { return a1.f() }',{'a1.tw':'import b1\nexport fn f()->i32 { return b1.g() }','b1.tw':'import a1\nexport fn g()->i32 { return 1 }'},R); MOD('unexported type exposed','import a1\nexport fn run(n:i32)->i32 { return 1 }',{'a1.tw':'struct S { x:i32 }\nexport area32 fn f()->Result(S,i32) { return Err(1) }'},R,code='TW0051'); MOD('add method to foreign type','import w\nfn w.Id.z(i:w.Id)->i32 { return 1 }\nexport fn run(n:i32)->i32 { return 1 }',G,R); MOD('local hides alias','import w\nexport fn run(n:i32)->i32 { let w=1; return w }',G,R)
MOD('product across modules','import a1\nexport fn run(n:i32)->i32 { let p=a1.f((1,2u8)); return p.0+i32(p.1[1]) }',{'a1.tw':'export area32 fn f(p:(i32,u8))->(i32,[2]i64) { return p.0*10,[0,i64(p.1)] }'},12); MOD('comptime exported','import a1\nconst K=a1.f(2)\nexport fn run(n:i32)->i32 { return K }',{'a1.tw':'export comptime fn f(n:i32)->i32 { return n*n }'},4); MOD('try across modules','import a1\nfn g(n:i32)->Result(i32,a1.E) { return Ok(try a1.f(n)+1) }\nexport fn run(n:i32)->i32 { return match g(n) { Ok(v)=>v, Err(x)=>match x { Bad=>-1, Code(c)=>c } } }',{'a1.tw':'export enum E { Bad, Code(i32) }\nexport area32 fn f(n:i32)->Result(i32,E) { if n==0 { return Err(E.Bad) }; if n==1 { return Err(E.Code(9)) }; return Ok(n) }'},{0:-1,1:9,2:3})
B('memory','one page','return 7+n',7,'memory 1 1\n'); P[-1]['src']='edition 0.9\nmemory 1 1\nframes area32 auto\nexport fn run(n:i32)->i32 { return 7+n }\n'
F('data','nested match in arm','enum E { A, B(i32) }\nfn g(n:i32)->Result(i32,E) { if n==0 { return Err(E.A) }; if n==1 { return Err(E.B(9)) }; return Ok(n) }\nexport fn run(n:i32)->i32 { return match g(n) { Ok(v)=>v, Err(x)=>match x { A=>-1, B(c)=>c } } }',{0:-1,1:9,2:3-1})
MOD('method on bound value','import geo.v as v\nexport fn run(n:i32)->i32 { let i=v.mk(3); return i.up() }',G,4); MOD('method, fully qualified','import geo.v as v\nexport fn run(n:i32)->i32 { return v.Id.up(v.mk(3)) }',G,4); MOD('literal of foreign type','import geo.v as v\nexport fn run(n:i32)->i32 { return v.Id{x:5}.x }',G,5); MOD('add method, call it','import w\nfn w.Id.z(i:w.Id)->i32 { return i.x+1 }\nexport fn run(n:i32)->i32 { let i=w.Id{x:4}; return i.z() }',G,R)
B('loops','i64 range typed both','let s=0\nfor i in 5000000000i64..5000000003i64 { s+=i32(i-4999999999) }\nreturn s',6); B('calls','projection of record literal','return P{x:4}.x',4,'struct P { x:i32 }'); B('memory','store64 last, page 3','store64(131064,1)\nreturn i32(load64(131064))',1,'memory 3 3\n')
B('calls','method in statement, free function','P{x:1}\nreturn 1',R,'struct P { x:i32 }')
# ---- Shapes of literals and matches
D='struct P { x:i32 }\nenum E { A, B(i32) }\nfn o(n:i32)->?i32 { if n==0 { return None }; return Some(n) }\nfn mp(x:i32)->P { return P{x:x} }\n'
def m(n,body,w,pre=''): B('shapes',n,body,w,D+pre)
M='match o(n) { Some(v)=>P{x:v}, None=>P{x:7} }'
m('let from match',f'let a={M}\nreturn a.x',7); m('array, inferred',f'let a=[{M}]\nreturn a[0].x',7); m('array, annotated',f'let a:[1]P=[{M}]\nreturn a[0].x',7); m('array, literal first',f'let a=[P{{x:1}},{M}]\nreturn a[1].x',7)
m('array, calls in arms','let a=[match o(n) { Some(v)=>mp(v), None=>mp(7) }]\nreturn a[0].x',7); m('array of ints','let a=[match o(n) { Some(v)=>v, None=>7 }]\nreturn a[0]',7); m('array, enum arms','let a=[match o(n) { Some(v)=>E.B(v), None=>E.A }]\nreturn match a[0] { A=>7, B(v)=>v }',7)
m('product, inferred',f'let a=({M},1)\nreturn a.0.x',7); m('product, annotated',f'let a:(P,i32)=({M},1)\nreturn a.0.x',7); m('product, enum arms','let a=(match o(n) { Some(v)=>E.B(v), None=>E.A },1)\nreturn match a.0 { A=>7, B(v)=>v }',7); m('product of ints','let a=(match o(n) { Some(v)=>v, None=>7 },1)\nreturn a.0',7)
m('const array',f'const K=[match C {{ Some(v)=>P{{x:v}}, None=>P{{x:7}} }}]\nreturn 1',1,'const C:?i32=None\n'); m('module const array','return K[0].x',7,'const C:?i32=None\nconst K=[match C { Some(v)=>P{x:v}, None=>P{x:7} }]\n'); m('comptime fn','return K',7,'comptime fn f(c:?i32)->i32 { const a=[match c { Some(v)=>P{x:v}, None=>P{x:7} }]; return a[0].x }\nconst K=f(None)\n')
m('argument','return tk('+M+')',7,'fn tk(p:P)->i32 { return p.x }\n'); m('return','return tk(n).x',7,f'fn tk(n:i32)->P {{ return {M} }}\n'); m('for over literal',f'let s=0\nfor p in [{M}] {{ s+=p.x }}\nreturn s',7)
m('literal.x','return P{x:4}.x',4); m('(literal).x','return (P{x:4}).x',4); m('call.x','return mp(4).x',4); m('array literal index','return [4,5][n]',4); m('let literal.x','let k=P{x:4}.x\nreturn k',4)
m('comptime return a,b','return K.1',2,'comptime fn f()->(i32,i32) { return 1,2 }\nconst K=f()\n'); m('comptime return (a,b)','return K.1',2,'comptime fn f()->(i32,i32) { return (1,2) }\nconst K=f()\n')
for t in ('u8','i8','u16','u32','i32','u64','i64'): m('range '+t,f'let s=0\nfor i in {t}(1)..{t}(4) {{ s+=i32(i) }}\nreturn s',6)
m('compound shift by i64','let x=1\nx<<=i64(3)\nreturn x',8); m('fn as method','return mp(3).dbl()',6,'fn dbl(p:P)->i32 { return p.x*2 }\n'); m('fn as method on let','let p=mp(3)\nreturn p.dbl()',6,'fn dbl(p:P)->i32 { return p.x*2 }\n')
m('drop result message','o(1)\nreturn 1','reject')
for body,n in (('if n==0 { return 1 } else { return 2 }','if/else'),('if n==0 { return 1 }\nelse { return 2 }','if newline else'),('while true { return 1 }','while true')): m('completion '+n,'let x='+'g(n)\nreturn x',1,f'fn g(n:i32)->i32 {{ {body} }}\n')
m('else newline, returns after','let x=0\nif n==0 { x=1 }\nelse { x=2 }\nreturn x',1)
# Check the same operations through both native drivers and Wasm.
a='coercion'
B(a,'stored product sign and stride',
  'let a:i8=-2;let p=(a,[44u8,1u8]);let v:(i64,[2]u64)=p;return i32(v.0+i64(v.1[0]))',42)
B(a,'array call as wider argument','return sum(make())',42,
  'fn make()->[2]i32{return [40,2]}\nfn sum(v:[2]i64)->i32{return i32(v[0]+v[1])}')
B(a,'inactive payload still checked','let a:Result(i32,i32)=Ok(1);let b:Result(i64,u64)=a;return 0',R)
B(a,'stored unpacking stays exact','let v=[1,2];let a:[2]i64,b:i32=(v,0);return 42',R)
B(a,'computed path in expression','return 2+f()[n+0]',{0:42,1:4,2:'trap'},
  'comptime fn f()->[2]i32{return [40,2]}')
B(a,'call receives projected literal','return plus((4,[40,2]).1[n])',{0:42,1:4,2:'trap'},
  'fn plus(x:i32)->i32{return x+2}')
B(a,'defer freezes aggregate','let _=work();return load32(0)',42,
  'fn mark(x:[1]u8)->i32{store32(0,i32(x[0]));return 0}\n'
  'fn work()->i32{let a=[42u8];defer mark(a);a[0]=0;return 0}')
# judge.js reports when an outstanding case starts working.
KNOWN={'(literal).x',
 'array literal index',
 'both return',
 'catch while true exits',
 'completion if newline else',
 'completion if/else',
 'completion while true',
 'const orelse',
 'contextual case',
 'else if',
 'i64 range',
 'i64 range typed both',
 'let literal.x',
 'literal of foreign type',
 'literal.x',
 'method',
 'ordinary function as method',
 'projection of record literal',
 'range i64',
 'range u64',
 'record other field writable',
 'redefine bits',
 'while true needs no return'}
for p in P: p['known']=p['name'] in KNOWN
json.dump(P,open(sys.argv[1],'w')); print(len(P),'probes')
