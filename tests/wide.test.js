const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile,compileUnit} = require('../compiler');
const modules = build();
const compileBody = body=>compile(Buffer.from('export fn run(n:i32)->i32{'+body+'}'),modules);
const run = body=>new WebAssembly.Instance(new WebAssembly.Module(compileBody(body))).exports.run;
const low = n=>Number(BigInt.asIntN(32,n));
const values=[0,1,-1,2,-2,31,32,33,63,64,65,-2147483648,2147483647];
let seed=93;
for (let i=0;i<256;i++) values.push(seed=(Math.imul(seed,1664525)+1013904223)|0);

for (const type of ['i64','u64']) {
    const norm = n=>type==='i64'?BigInt.asIntN(64,n):BigInt.asUintN(64,n);
    const setup = `let a:${type}=(${type}(n)<<32)|u32(n*17)
                   let b=${type}(n*1431655765)<<32|u32(~n) `;
    for (const [expr,expected] of Object.entries({
        'a+b':(a,b)=>a+b,'a-b':(a,b)=>a-b,'a*b':(a,b)=>a*b,
        'a&b':(a,b)=>a&b,'a|b':(a,b)=>a|b,'a^b':(a,b)=>a^b,
        '~a':a=>~a,'-a':a=>-a,'a<<n':(a,b,s)=>a<<s,
        'a>>n':(a,b,s)=>a>>s,'a>>>n':(a,b,s)=>BigInt.asUintN(64,a)>>s,
        'a<b':(a,b)=>a<b,'a>b':(a,b)=>a>b,'a<=b':(a,b)=>a<=b,
        'a>=b':(a,b)=>a>=b,'a==b':(a,b)=>a===b,'a!=b':(a,b)=>a!==b,
        'a+1':a=>a+1n,'1-a':a=>1n-a,'!a':a=>!a,
        '(a+b)*(a-b)':(a,b)=>(a+b)*(a-b)
    })) test(type+' '+expr,()=>{
        const code = setup+'let result='+expr+' ';
        const lo=run(code+'return wrap32(result)');
        const hi=run(code+'return wrap32('+type+'(result)>>>32)');
        for (const n of values) {
            const a=norm(BigInt(n)<<32n|BigInt(n*17>>>0));
            const b=norm(BigInt(Math.imul(n,1431655765))<<32n|BigInt(~n>>>0));
            const v=BigInt(expected(a,b,BigInt(n&63)));
            assert.equal(lo(n),low(v),'lo at '+n);
            assert.equal(hi(n),low(v>>32n),'hi at '+n);
        }
    });
}

test('wide assignments, narrowing checks and layout queries',()=>{
    const check=run('let a:i64=n a=a*2 return i32(a)');
    assert.equal(check(-7),-14);
    assert.throws(()=>check(2147483647),WebAssembly.RuntimeError);
    const unsigned=run('let a:u64=u32(n) return u32(a+1)');
    assert.equal(unsigned(-2),-1);
    assert.throws(()=>unsigned(-1),WebAssembly.RuntimeError);
    assert.equal(run('let a=i64(n) return sizeof(a)+alignof(u64)')(0),16);
    assert.equal(run('let a=i64(n) let b=a a=b+1 return i32(a)')(-1),0);
    for (const bad of ['return i64(n)','let a:i32=i64(n) return a',
        'let a=i64(n) if a {return 1} return 0','return wrap8(i64(n))',
        'let a=i64(n) return a/2'])
        assert.throws(()=>compileBody(bad),/Compiler error/);
});

test('wide decimal and hexadecimal literals respect width and signedness',()=>{
    assert.equal(run('return wrap32(18446744073709551615u64>>32)')(0),-1);
    assert.equal(run('return wrap32(-9223372036854775808i64>>32)')(0),-2147483648);
    assert.equal(run('return wrap32(0xffffffffffffffffi64>>63)')(0),-1);
    assert.equal(run('return wrap32(0xffffffffffffffffu64>>63)')(0),1);
    assert.equal(run('return i32(9223372036854775807i64+1==0x8000000000000000i64)')(0),1);
    assert.throws(()=>run('return i32(0xffffffffffffffffu64)')(0),WebAssembly.RuntimeError);
    for (const s of ['0x10000000000000000u64','18446744073709551616u64',
        '9223372036854775808i64','-9223372036854775809i64','0xu64','1u64x','4294967296'])
        assert.throws(()=>compileBody('return wrap32('+s+')'),{status:4});
});

test('inference after a packed path and wide counts preserve operand widths',()=>{
    assert.equal(run('let a:[2]u8=[] a[0]=9 let t=a[0]+1i64 return i32(t)')(0),10);
    assert.equal(run('let x=1<<33u64 return sizeof(x)+x')(0),6);
    assert.equal(run('return u32(n)>>33i64')(-1),2147483647);
    assert.equal(run('return n>>33u64')(-1),-1);
    assert.equal(run('return i32(i64(n)+i64(n))')(-12),-24);
});

test('word carries, equal high words and signed boundaries',()=>{
    const body = `
        let x = 0x7fffffffffffffffi64
        let y = x+1
        let a = 0x100000000u64
        let b = a+u32(n)
        let ok = (y<x)&(y-1==x)&(a<=b)&(b>=a)&(a==a)&(b!=y)
        return ok+(a<b)+(b>a)
    `;
    const compare=run(body);
    assert.equal(compare(0),1);
    assert.equal(compare(-1),3);
    const square=run('let n64:u64=u32(n) return wrap32(n64*n64>>32)');
    assert.equal(square(-1),-2);
    assert.equal(square(65536),1);
});

test('wide locals survive loops, scope reuse and explicit boundary casts',()=>{
    const f=run(`
        let sum:i64=0
        let i=0
        while i<5 {
            let term = i64(n)<<32
            sum=sum+term
            i=i+1
        }
        let term=9
        return wrap32((sum>>32)+term)
    `);
    for (const n of values) assert.equal(f(n),(5*n+9)|0);
    for (const body of [ 'let a=1u64 return a',
        'const a=0i64 a=1 return 0', 'let a=1i64 let b:u32=a return b'])
        assert.throws(()=>compileBody(body),/Compiler error/);
});

for (const type of ['i64','u64']) {
    test(type+' division and remainder agree with BigInt',()=>{
        const norm = x=>type==='i64'?BigInt.asIntN(64,x):BigInt.asUintN(64,x);
        const setup = `let a:${type}=(${type}(n)<<32)|u32(~n)
                       let b:${type}=n `;
        for (const op of ['/','%']) for (const shift of [0,32]) {
            for (const extra of [0,32]) {
                const f=run(setup+`return wrap32((3i64+(a ${op} (b<<${extra})))>>${shift})`);
                for (const n of values) {
                    if (!n) { assert.throws(()=>f(n),WebAssembly.RuntimeError); continue; }
                    const x=norm(BigInt(n)<<32n|BigInt(~n>>>0));
                    const y=norm(BigInt(n)<<BigInt(extra));
                    const result=norm(3n+(op==='/'?x/y:x%y));
                    assert.equal(f(n),low(result>>BigInt(shift)),'at '+n);
                }
            }
        }
    });
}
test('division traps and signed remainder at the minimum',()=>{
    const min='let x=-9223372036854775808i64 ';
    assert.throws(()=>run(min+'return wrap32(x/-1)')(0),WebAssembly.RuntimeError);
    assert.equal(run(min+'return wrap32(x%-1)')(0),0);
    assert.equal(run(min+'return wrap32(x/1>>32)')(0),-2147483648);
    assert.equal(run('return wrap32(0xffffffffffffffffu64/0x8000000000000000u64)')(0),1);
    assert.equal(run('return wrap32(0xffffffffffffffffu64%0x8000000000000000u64>>32)')(0),2147483647);
});

test('wide constants retain both words, reject overflow and implicit truncation',()=>{
    const make=text=>new WebAssembly.Instance(new WebAssembly.Module(
        compile(Buffer.from(text),modules))).exports.run;
    const code='const M:u64=18446744073709551615u64 const N:i64=-9223372036854775808 ';
    assert.equal(make(code+'export fn run(n:i32)->i32{return wrap32((M+N)>>32)}')(0),2147483647);
    for (const decl of ['const X:i64=9223372036854775808','const X:u64=0x10000000000000000',
        'const X:i64=2u64',code+'const X:i32=N'])
        assert.throws(()=>make(decl+' export fn run(n:i32)->i32{return 0}'),/Compiler error/);
});

test('packed wide arrays cross pages and preserve both neighbors',()=>{
    const code=`
        struct R {pad:[65535]u8, data:[2]u64, end:u8}
        export fn run(n:i32)->i32 {
            let a:R=R{pad:[],data:[0,1],end:99}
            a.pad[65534]=77
            a.data[n]=0x0123456789abcdefu64
            let x=a.data[n]
            let total=0u64
            let items=a.data
            for v in items {total=total+v}
            return wrap32((x>>32)+total)
        }`;
    const app=new WebAssembly.Instance(new WebAssembly.Module(compile(Buffer.from(code),modules))).exports;
    assert.equal(app.run(0),low(0x1234567n+0x89abcdf0n));
    assert.deepEqual([...new Uint8Array(app.memory.buffer,65534,18)],
        [77,239,205,171,137,103,69,35,1,1,0,0,0,0,0,0,0,99]);
    assert.throws(()=>app.run(2),WebAssembly.RuntimeError);
});

for (const mode of ['frames auto ','frames area32 ']) test(mode+'wide calls and result lists',()=>{
    const compileFn=(defs,body)=>new WebAssembly.Instance(new WebAssembly.Module(
        compile(Buffer.from(mode+defs+' export fn run(n:i32)->i32{'+body+'}'),modules))).exports.run;
    assert.equal(compileFn('fn add(x:i64,y:i64)->i64{return x+y}',
        'return i32(add(x=n,y=add(39,1)))')(2),42);
    assert.equal(compileFn('fn f(x:i64)->i64{if x==0{return 1} return x*f(x-1)}',
        'return i32(f(n))')(6),720);
    assert.equal(compileFn('struct P{x:i64,t:u8} fn f(p:P)->(u8,i64){return p.t,p.x}',
        'let t,x=f(P{x:1i64<<40,t:42}) return i32((x>>40)*t)')(0),42);
    assert.equal(compileFn('fn sum(a:[2]i64)->i64{return a[0]+a[1]}',
        'return i32(sum([1i64,41]))')(0),42);
    assert.throws(()=>compileFn('export fn f(n:u64)->i64{return n}','return 0'),/Compiler error/);
});

function folded(type,defs,expr) {
    const text = defs+' const Result:'+type+'='+expr+
        ' export fn run(n:i32)->i32{return wrap32(Result>>>n)}';
    const wasm = compile(Buffer.from(text),modules);
    const f = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run;
    return BigInt(f(0)>>>0) | (BigInt(f(32)>>>0)<<32n);
}

for (const type of ['i64','u64']) test(type+' module folds agree with BigInt',()=>{
    const bits = n=>BigInt.asUintN(64,n);
    const signed = n=>type==='i64'?BigInt.asIntN(64,n):bits(n);
    for (const [left,right] of [[-1n,3n],[0x81234567fedcba98n,-0x100000003n],
        [0x123456789abcdefn,0x123456789abcdeen],[0x7fffffffffffffffn,65n],
        [0x8000000000000000n,63n],[0n,-1n]]) {
        const a=signed(left), b=signed(right), shift=b&63n;
        const defs='const A:'+type+'=0x'+bits(a).toString(16)+
            ' const B:'+type+'=0x'+bits(b).toString(16);
        for (const [expr,want] of Object.entries({
            'A+B':a+b,'A-B':a-b,'A*B':a*b,'A/B':a/b,'A%B':a%b,
            'A>>B':a>>shift,'A>>>B':bits(a)>>shift,'A<<B':a<<shift,
            'A&B':a&b,'A|B':a|b,'A^B':a^b,'~A':~a,'-A':-a,'!A':!a,
            'A<B':a<b,'A>B':a>b,'A<=B':a<=b,'A>=B':a>=b,'A==B':a===b,'A!=B':a!==b,
            '(A+B)*B-A':(a+b)*b-a
        })) assert.equal(folded(type,defs,expr),bits(BigInt(want)),defs+' '+expr);
    }
});

test('wide folds extend narrow names and reject invalid initializers',()=>{
    assert.equal(folded('i64','const X=-2 const Y:u32=0xffffffff','Y-X'),4294967297n);
    assert.equal(folded('i64','','-9223372036854775808 % -1'),0n);
    for (const expr of ['1/0','3%(2-2)','-9223372036854775808 / -1','2u64','unknown','1<2<3'])
        assert.throws(()=>folded('i64','',expr),/Compiler error/);
    for (const init of ['1/0','2i64','18446744073709551616','n'])
        assert.throws(()=>compile(Buffer.from('fn f(n:i32,x:u64='+init+
            ')->i32{return n} export fn run(n:i32)->i32{return 0}'),modules),/Compiler error/);
});

for (const mode of ['frames auto ','frames area32 ']) test(mode+'wide default words and overrides',()=>{
    const src=mode+`
        const K:u64=(1<<63)+7
        fn scale(x:u64=K,y:u64=K/2,z:i32=9)->u64{return x+y+z}
        export fn run(n:i32)->i32{
            let a=scale(z=n)
            let b=scale(1u64)
            return wrap32((a>>32)+(b>>32)+a+b)
        }`;
    const f=new WebAssembly.Instance(new WebAssembly.Module(compile(Buffer.from(src),modules))).exports.run;
    assert.equal(f(2),25);
});

test('deep wide defaults fold to the same Wasm as literal defaults',()=>{
    const make=expr=>compile(Buffer.from(`frames area32
        fn pick(x:u64=${expr})->u64{return x}
        export fn run(n:i32)->i32{return wrap32(pick()>>>n)}`),modules);
    const expr='(1<<32)+'+'('.repeat(400)+'(15*3)/5'+')'.repeat(400);
    assert.deepEqual(make(expr),make('4294967305'));
});

// Compile each expression twice. An ordinary local exercises runtime
// lowering, while the module constant exercises the bootstrap evaluator.
function words(expr,constant) {
    const binding=(constant?'const':'let')+' value='+expr+'\n';
    const source=(constant?binding:'')+'export fn run(n:i32)->i32{'+
        (constant?'':binding)+'return wrap32(u64(value)>>>n)}';
    const wasm=compile(Buffer.from(source),modules);
    const f=new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run;
    return [f(0),f(32)];
}

test('inferred integer constants use runtime widths, signs and cast order',()=>{
    for (const expr of [
        '1i64<<32','1<<32u64','i64(1<<32)','i64(1)<<32','~0u64>>63',
        '0xffffffff+1i64','u32(-1)+1i64','-1i64<1u64','(5i64==5u64)<<32',
        '0x8000000000000000u64/3','-9223372036854775808i64%7',
        'u64(-1)','u64(u32(-1))','i64(u32(-1))','i64(u64(-1))',
        'i32(-2147483648i64)','i32(2147483647u64)','u32(4294967295i64)',
        'u8(wrap32(0x1000000ffu64))','i64(i8(-3))*7',
        'wrap32(1u64<<46)','u64(1)+i64(2)*u32(-1)','u32(-1)>>32u64',
        '!(1i64<<32)','i64(9)+i64(3)*2','u64(-5i64)/u64(7)'
    ]) assert.deepEqual(words(expr,true),words(expr,false),expr);
});

test('wide context resumes after a conversion and preserves outer operands',()=>{
    assert.equal(folded('i64','','(1<<32)+i64(1<<32)+(2<<32)'),0x300000001n);
    assert.equal(folded('u64','','u32(-1)+1'),0x100000000n);
    assert.equal(folded('u64','const X=-1i64','u64(X)'),0xffffffffffffffffn);
    assert.equal(folded('i64','','div_u(wrap32(9u64),3)<<32'),3n<<32n);
    assert.deepEqual(words('i64('.repeat(250)+'1u64'+')'.repeat(250),true),[1,0]);
});

test('wide constant conversions reject lossy narrowing before code generation',()=>{
    for (const expr of ['i32(2147483648u64)','i32(-2147483649i64)','u32(-1i64)',
        'u32(1i64<<32)','i32(0xffffffffffffffffu64)','u8(1u64)','wrap16(1u64)',
        'div_u(1i64,2)','rem_u(3,2i64)','1i64/0','-9223372036854775808i64 / -1'])
        assert.throws(()=>words(expr,true),/Compiler error/,expr);
    for (const src of ['const X:i32=2i64','fn f(n:i32=2u64)->i32{return n}',
        'struct R {data:[2u64]i32}'])
        assert.throws(()=>compile(Buffer.from(src+' export fn run(n:i32)->i32{return n}'),modules),
                      /Compiler error/,src);
});

// The compatibility frontend remains an independent two-word oracle.
// In 0.9 require a single standard arithmetic instruction per expression.
test('0.9 hardware arithmetic preserves both words, including suspended operands',()=>{
    const {calls,parse} = require('../compiler/prune').decode;
    for (const [type,op,opcode] of [['i64','/',127],['u64','/',128],
            ['i64','%',129],['u64','%',130],['i64','*',126],['u64','*',126]]) {
        const norm = x=>type==='i64'?BigInt.asIntN(64,x):BigInt.asUintN(64,x);
        for (const high of [false,true]) {
            const source = `export fn run(n:i32)->i32{
                let a=(${type}(n)<<32)|u32(~n)
                let b=(${type}(n^0x5a5a5a5a)<<31)|1
                let r=17+(a${op}b)
                return wrap32(r${high?'>>>32':''})
            }`;
            const legacy = new WebAssembly.Instance(new WebAssembly.Module(
                compile(Buffer.from(source),modules))).exports.run;
            const input=Buffer.from('edition 0.9\n'+source);
            const spec=compileUnit('MAIN',input,modules,1);
            assert.deepEqual(spec.wasm,compile(input,modules,512));
            const ops=[];
            calls(parse(spec).bodies[0],()=>{},code=>ops.push(code));
            assert.equal(ops.filter(x=>x===opcode).length,1);
            assert.ok(!ops.includes(3),'unexpected software loop');
            const f=new WebAssembly.Instance(new WebAssembly.Module(spec.wasm)).exports.run;
            for (const n of values) {
                const a=norm(BigInt(n)<<32n|BigInt(~n>>>0));
                const b=norm(BigInt(n^0x5a5a5a5a)<<31n|1n);
                const answer=norm(17n+(op==='/'?a/b:op==='%'?a%b:a*b));
                const result=f(n);
                assert.equal(result,low(high?answer>>32n:answer));
                assert.equal(result,legacy(n));
            }
        }
    }
});

test('0.9 division traps, signed remainder and pruned modules',()=>{
    const prune=require('../compiler/prune');
    const make=body=>compileUnit('MAIN',Buffer.from(
        'edition 0.9\n'+body),modules);
    const app=spec=>new WebAssembly.Instance(new WebAssembly.Module(
        prune({MAIN:spec}).get('MAIN').wasm)).exports;
    for (const type of ['i64','u64']) for (const op of ['/','%']) {
        const {run}=app(make(`export fn run(n:i32)->i32{
            let x=${type}(0x8000000000000000u64)
            return wrap32(x${op}${type}(n))
        }`));
        assert.throws(()=>run(0),WebAssembly.RuntimeError);
        if (type==='i64' && op==='/') assert.throws(()=>run(-1),WebAssembly.RuntimeError);
        else assert.equal(run(-1),0);
        assert.equal(run(1),0);
    }
    const dead=make('fn f(n:i32)->i32{return wrap32(42i64/n)}\nexport fn run(n:i32)->i32{return n}');
    const plain=make('export fn run(n:i32)->i32{return n}');
    assert.deepEqual(prune({MAIN:dead}).get('MAIN').wasm,prune({MAIN:plain}).get('MAIN').wasm);
});

test('x64 lowers only complete pack, arithmetic and split sequences',()=>{
    const {backend,filter}=require('../compiler');
    const x64=backend('x86_64',modules);
    for (const [op,type,instruction] of [['/','i64','48f7f9'],['%','i64','48f7f9'],
            ['/','u64','48f7f1'],['%','u64','48f7f1'],['*','i64','480fafc1']]) {
        const src=Buffer.from(`edition 0.9
            export fn run(n:i32)->i32{return wrap32(5${type}${op}${type}(n))}`);
        const wasm=compile(src,modules);
        assert.ok(filter(x64,wasm).includes(Buffer.from(instruction,'hex')));
        const start=wasm.indexOf(Buffer.of(173,66,32,134,132));
        const end=wasm.indexOf(Buffer.of(36,0,35,0,167,35,0,66,32,136,167));
        assert.ok(start>0 && end>start);
        // Other valid core instructions must never be silently reinterpreted.
        for (const [offset,value] of [[start,172],[start+2,31],[start+3,136],
                [end-1,124],[end+8,33],[end+9,135]]) {
            const other=Buffer.from(wasm);
            other[offset]=value;
            assert.ok(WebAssembly.validate(other));
            assert.throws(()=>filter(x64,other),/Filter error/);
        }
        for (const offset of [start-1,end+1,end+3,end+6]) {
            const bad=Buffer.from(wasm);
            bad[offset]=127;
            assert.throws(()=>filter(x64,bad),/Filter error/);
        }
    }
});
