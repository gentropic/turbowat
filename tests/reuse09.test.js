// Results, options and records whose storage a compiler may reuse. Each case
// reads or overwrites a value while a call that produced or consumed it is
// in flight, and compares the outcome with a JavaScript model.
const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../compiler');
const modules = c.build();

const prelude = `enum E { A, B }
struct R { a:i32, w:[6]i32, z:i32 }
fn mk(n:i32)->R { let r=R{a:n,w:[],z:n+7}
 for i in 0..6 { r.w[i]=n*10+i }
 return r }
fn sum(r:R)->i32 { let t=r.a*3+r.z*5
 for i in 0..6 { t+=r.w[i]*(i+1) }
 return t }
fn swap(r:R)->R { return R{a:r.z,w:[r.w[5],r.w[4],r.w[3],r.w[2],r.w[1],r.w[0]],z:r.a} }
fn rs(r:R,ok:bool)->Result(R,E) { if !ok { return Err(E.B) }
 return Ok(swap(r)) }
fn op(r:R,ok:bool)->?R { if !ok { return None }
 return Some(swap(r)) }
fn two(a:R,b:R)->R { return R{a:a.a-b.a,w:[a.w[0]-b.w[5],a.w[1]-b.w[4],a.w[2]-b.w[3],a.w[3]-b.w[2],a.w[4]-b.w[1],a.w[5]-b.w[0]],z:a.z-b.z} }
`;

// The same operations on JavaScript values, which never share storage.
const mk=n=>({a:n,w:[0,1,2,3,4,5].map(i=>n*10+i),z:n+7}),sum=r=>r.a*3+r.z*5+r.w.reduce((t,x,i)=>t+x*(i+1),0),swap=r=>({a:r.z,w:[...r.w].reverse(),z:r.a});
const two=(a,b)=>({a:a.a-b.a,w:a.w.map((x,i)=>x-b.w[5-i]),z:a.z-b.z});

// Name, body of run, expected value of run(n), extra declarations.
const cases = [
['self assign call','let r=mk(n)\nr=swap(r)\nreturn sum(r)',n=>sum(swap(mk(n)))],
['self assign catch ok','let r=mk(n)\nr=rs(r,true) catch _ { return -1 }\nreturn sum(r)',n=>sum(swap(mk(n)))],
['self assign catch fail keeps','let r=mk(n)\nwhile true { r=rs(r,false) catch _ { break } }\nreturn sum(r)',n=>sum(mk(n))],
['self orelse','let r=mk(n)\nr=op(r,n>1) orelse r\nreturn sum(r)',n=>sum(n>1?swap(mk(n)):mk(n))],
['orelse fallback call','let r=mk(n)\nr=op(r,n>1) orelse swap(two(r,mk(3)))\nreturn sum(r)',n=>sum(n>1?swap(mk(n)):swap(two(mk(n),mk(3))))],
['binding copy independent','let r=mk(n)\nlet q=r\nr=swap(r)\nq.w[2]=99\nreturn sum(r)*1000+sum(q)',n=>{const q=mk(n);q.w[2]=99;return sum(swap(mk(n)))*1000+sum(q)}],
['array element self','let xs:[3]R=[mk(n),mk(n+1),mk(n+2)]\nxs[1]=two(xs[2],xs[1])\nxs[0]=rs(xs[1],true) catch _ { return -1 }\nreturn sum(xs[0])*7+sum(xs[1])*3+sum(xs[2])',n=>{const x=[mk(n),mk(n+1),mk(n+2)];x[1]=two(x[2],x[1]);x[0]=swap(x[1]);return sum(x[0])*7+sum(x[1])*3+sum(x[2])}],
['nested both args','let r=mk(n)\nr=two(swap(r),two(r,swap(r)))\nreturn sum(r)',n=>{const r=mk(n);return sum(two(swap(r),two(r,swap(r))))}],
['payload kept over later calls','let a=rs(mk(n),true) catch _ { return -1 }\nlet b=op(mk(n+4),true) orelse a\nlet d=mk(50)\nreturn sum(a)*3+sum(b)*2+sum(d)',n=>sum(swap(mk(n)))*3+sum(swap(mk(n+4)))*2+sum(mk(50))],
['whole result kept','let a=rs(mk(n),n!=2)\nlet b=mk(9)\nlet x=a catch _ { return sum(b) }\nreturn sum(x)-sum(b)',n=>n!=2?sum(swap(mk(n)))-sum(mk(9)):sum(mk(9))],
['match self','let r=mk(n)\nr=match op(r,n>1) { Some(q)=>two(q,r), None=>two(r,swap(r)) }\nreturn sum(r)',n=>{const r=mk(n);return sum(n>1?two(swap(r),r):two(r,swap(r)))}],
['loop carry','let r=mk(n)\nfor i in 0..5 { let q=rs(r,i!=3) catch _ { continue }\n r=two(q,mk(i)) }\nreturn sum(r)',n=>{let r=mk(n);for(let i=0;i<5;i++)if(i!=3)r=two(swap(r),mk(i));return sum(r)}],
['multi results','let a,b=pair(mk(n))\na=two(b,a)\nreturn sum(a)*11+sum(b)',n=>{const r=mk(n);return sum(two(swap(r),r))*11+sum(swap(r))},'fn pair(r:R)->(R,R) { return r,swap(r) }\n'],
['handler writes the source','let r=mk(n)\nlet out=mk(1)\nwhile true { out=rs(r,false) catch _ { r=mk(8)\nbreak } }\nreturn sum(out)*3+sum(r)',n=>sum(mk(1))*3+sum(mk(8))],
];

for (const frames of ['area32 auto','auto']) for (const [name,body,expected,extra=''] of cases)
    test(frames+': '+name,()=>{
        const source = `edition 0.9\nmemory 2 2\nframes ${frames}\n${prelude}${extra}export fn run(n:i32)->i32 {\n${body}\n}`;
        const wasm = c.compile(Buffer.from(source),modules,1,undefined,undefined,{file:'reuse.tw'});
        const {run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
        for (const n of [0,1,2,5,-3]) assert.equal(run(n),expected(n)|0,'n='+n);
    });

for (const frames of ['area32 auto','auto']) for (const block of [1,512]) {
    const mode = frames+' refill '+block;
    function compile(body) {
        const source = 'edition 0.9\nmemory 2 2\nframes '+frames+'\n'+prelude+'enum Tag { A, B(i32), C, D, F }\n'+
            'const Table=[5,6]\n'+
            'fn tick(n:i32)->i32 { store32(0,load32(0)*10+n); return n }\n'+
            'fn row(n:i32)->[2]i32 { return [tick(n),tick(n+1)] }\n'+
            'export fn run(n:i32)->i32 {\n'+body+'\n}';
        const wasm = c.compile(Buffer.from(source),modules,block);
        return new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run;
    }
    test(mode+' projected and temporary iteration',()=>{
        assert.equal(compile('let r=mk(n); let t=0\nfor i,x in r.w { if i==1 { continue }\n t+=x }\nr.z+=1; return t+r.z')(3),175);
        assert.equal(compile('let t=0\nfor i,x in row(n)[tick(1):tick(2)] { t+=x+i }\nreturn load32(0)*10+t')(3),34124);
        assert.equal(compile('let t=0\nfor x in mk(n).w { let q=mk(x); t+=q.a }\nreturn t')(2),135);
        assert.equal(compile('let t=0; let a=[[3,4],[5,6]]\nfor x in a[tick(1)] { t+=x }\nreturn load32(0)*100+t')(0),111);
        assert.equal(compile('let t=0\nfor r in [mk(n),mk(n+1)] { for x in r.w[2:4] {t+=x} }\nreturn t')(2),110);
        assert.equal(compile('let t=0; let a=[2,3,4]; let s:[]i32=a[:]\nfor x in s[1:] {t+=x}\nfor y in Table {t+=y}\nreturn t')(0),18);
        assert.equal(compile('let t=0; let a=[2,3,4]\nfor x in (a[1:]) {t+=x}\nreturn t')(0),7);
        assert.equal(compile('let t=0\nfor x in match E.A {A=>[1,2],_=>[5,6]} {t+=x}\nreturn t')(0),3);
        assert.equal(compile('let t=0\nfor x in (match E.B {A=>[1,2],_=>[5,6]})[1:] {t+=x}\nreturn t')(0),6);
        assert.equal(compile('let t=0\nfor x in [1,2,3][3:] {t+=x}\nreturn t')(0),0);
        assert.throws(()=>compile('let t=0\nfor x in row(n)[2:1] {t+=x}\nreturn t')(0),WebAssembly.RuntimeError);
        assert.throws(()=>compile('let r=mk(n)\nfor x in r.w {r.w[0]=x}\nreturn n'),/error 53 /);
        assert.throws(()=>compile('for x in row(n) {x=0}\nreturn n'),/error 12 /);
    });
    test(mode+' staged products, discards, arity and aliases',()=>{
        assert.equal(compile('let a,b=mk(n),mk(8)\na,b=b,a\nreturn sum(a)*11+sum(b)')(2),sum(mk(8))*11+sum(mk(2)));
        assert.equal(compile('let a,b=[1,2],[3,4]\na,b=(b,a)\nreturn a[0]*10+b[1]')(0),32);
        assert.equal(compile('let a,b,c=1,2,3\na,_,b,c=tick(b),tick(4),tick(c),tick(a)\nreturn load32(0)*1000+a*100+b*10+c')(0),2431231);
        assert.equal(compile('let a,b=1u64,2u64\na,b=b,a\nreturn i32(a)*10+i32(b)')(0),21);
        assert.equal(compile('let a,b=(mk(1),mk(2))\na,b=swap(b),swap(a)\nreturn a.a*10+b.a')(0),98);
        for (const [stmt,code] of [['a,a=b,a',10],['a,b=mk(1),b',24],['a,b=1,2,3',24],['a,b=1',24]])
            assert.throws(()=>compile('let a,b=1,2\n'+stmt+'\nreturn a'),new RegExp('error '+code+' '));
        assert.throws(()=>compile('let a,b=1,a\nreturn b'),/error /);
        assert.throws(()=>compile('const a=1; let b=2; a,b=b,a; return a'),/error 12 /);
    });
    test(mode+' final wildcard checks remaining tags in inline and whole matches',()=>{
        assert.equal(compile('let tag=Tag.B(n); return 2+match tag { B(x)=>x,_=>0 }')(3),5);
        assert.equal(compile('let tag=Tag.F; return match tag { B(x)=>tick(3),_=>tick(n) }')(4),4);
        assert.equal(compile('let tag=E.A; return match tag { B=>0,_=>1 }')(0),1);
        assert.equal(compile('return match Tag.C { B(x)=>x, _=>n }')(4),4);
        for (const arms of ['_=>0,A=>1','A=>1,B=>2,_=>0','_=>0,_=>1'])
            assert.throws(()=>compile('return match E.B {'+arms+'}'),/error 33 /);
    });
}
