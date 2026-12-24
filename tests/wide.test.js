const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile} = require('../compiler');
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
        'let a=i64(n) return wrap32(a/2)'])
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
    for (const body of ['let a:[2]u64=[] return 0', 'let a=1u64 return a',
        'const a=0i64 a=1 return 0', 'let a=1i64 let b:u32=a return b'])
        assert.throws(()=>compileBody(body),/Compiler error/);
});
