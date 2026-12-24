const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {build,compile} = require('../compiler');
const modules = build();
const wasm = path=>new WebAssembly.Module(compile(readFileSync(path),modules,1));
const f = new WebAssembly.Instance(wasm('src/libwat/fixed.tw')).exports;
const word = n=>Number(BigInt.asIntN(32,n));
const limit = 2147483647n;
const edges = [-2147483648,-2147483647,-65537,-65536,-1,0,1,2,65535,65536,2147483647];

test('fixed-point full products and saturating divisions agree with BigInt',()=>{
    function check(a,b,s) {
        const x=BigInt(a), y=BigInt(b), sh=BigInt(s);
        const q=y ? (x<<sh)/y : x*limit;
        assert.equal(f.mulsh(a,b,s),word((x*y)>>sh));
        assert.equal(f.divsh(a,b,s),Number(q>limit?limit:q< -limit?-limit:q));
    }
    for (const a of edges) for (const b of edges) for (let s=0;s<32;s++) check(a,b,s);
    let seed=93;
    const next=()=>seed=(Math.imul(seed,1664525)+1013904223)|0;
    for (let i=0;i<10000;i++) check(next(),next(),i&31);
    for (const op of [f.mulsh,f.divsh]) for (const s of [-1,32])
        assert.throws(()=>op(1,2,s),WebAssembly.RuntimeError);
});

test('signed accumulator propagates carry and checks quotient range',()=>{
    let sum=0n;
    for (let i=1;i<=1000;i++) {
        const n=edges[i%edges.length];
        const hi=f.accAddHi(word(sum),word(sum>>32n),n);
        sum+=BigInt(n);
        assert.equal(hi,word(sum>>32n));
        for (const d of [i,-i,0])
            assert.equal(f.accDiv(word(sum),hi,d),d?Number(sum/BigInt(d)):0);
    }
    assert.equal(f.accDiv(0,-1,2),-2147483648);
    assert.equal(f.accDiv(0,1,-2147483648),-2);
    assert.throws(()=>f.accDiv(0,1,2),WebAssembly.RuntimeError);
    assert.throws(()=>f.accDiv(0,-2147483648,-1),WebAssembly.RuntimeError);
});

test('integer and Q2.30 roots bracket the exact value',()=>{
    function check(r,n) {
        const x=BigInt(r);
        assert.ok(x*x<=n && (x+1n)*(x+1n)>n);
    }
    for (const n of edges.concat(Array.from({length:4096},(_,i)=>Math.imul(i,2654435761)))) {
        check(f.isqrt32(n),BigInt(n>>>0));
        check(f.fracSqrt(n),BigInt(Math.max(0,n))<<30n);
    }
    const main=new WebAssembly.Instance(wasm('examples/fixed.tw'),{FIXED:f}).exports;
    assert.equal(main.run(84),42);
    assert.equal(main.run(-3),-2);
});
