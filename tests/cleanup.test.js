const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../compiler');
const {link} = require('../compiler/link');
const modules = c.build();
const wasm = src=>c.compile(Buffer.from(src),modules,1,undefined,undefined,{file:'cleanup.tw'});
const run = src=>new WebAssembly.Instance(new WebAssembly.Module(wasm(src))).exports.run;
const unit = (name,src)=>c.compileUnit(name,Buffer.from(src),modules,1);
const marks = `
    fn mark(x:i32)->i32 { store32(0,10*load32(0)+x) return 0 }
`;

test('option and result types compose in signatures, defaults, fields and constants',()=>{
    const f=run(`frames auto
        struct Box { a:?i32, b:Result(?i32,i32) }
        const Empty:?i32=None
        fn select(x:Box, fallback:?i32=Empty)->?i32 {
            match x.b { Ok(y)=>y, Err(_)=>fallback }
        }
        export fn run(n:i32)->i32 {
            let xs:[2]?i32=[Some(n),None]
            let b=Box{a:Some(n),b:Ok(xs[n])}
            match select(b) { None=>42,Some(x)=>x }
        }`);
    assert.equal(f(0),0);
    assert.equal(f(1),42);
});

for (const mode of ['auto','area32','area32 auto']) {
    test(mode+' cleanup sees the returned tag and original parameters',()=>{
        const f=run('frames '+mode+marks+`
            fn open(n:i32)->?i32 { if n {return Some(n)} return None }
            fn work(n:i32)->?i32 {
                defer mark(n)
                errdefer mark(3)
                let x=try open(n)
                if x==1 {return None}
                return Some(x)
            }
            export fn run(n:i32)->i32 {
                store32(0,0)
                let r=work(n)
                match r {None=>load32(0),Some(v)=>load32(0)*10+v}
            }`);
        assert.deepEqual([0,1,2].map(f),[30,31,22]);
    });

    test(mode+' propagation rebuilds a different result layout and preserves wide errors',()=>{
        const f=run('frames '+mode+`
            struct Pair{a:i32,b:i32}
            fn read(n:i32)->Result(Pair,i64) {
                if !n {return Err(i64(3)<<32)}
                return Ok(Pair{a:n,b:2})
            }
            fn add(n:i32)->Result(i32,i64) {
                let pair=try read(n)
                return Ok(pair.a+pair.b)
            }
            export fn run(n:i32)->i32 {
                match add(n){Ok(x)=>x,Err(e)=>i32(e>>32)}
            }`);
        assert.equal(f(0),3);
        assert.equal(f(40),42);
    });
}

test('lexical cleanup runs once on fallthrough, break, continue and return',()=>{
    const f=run(marks+`
        fn work(n:i32)->i32{
            defer mark(9)
            let i=0
            while i<3 {
                defer mark(i)
                i=i+1
                if i==1 {defer mark(4) continue}
                if i==3 {break}
            }
            if n {defer mark(7) return n}
            return n
        }
        export fn run(n:i32)->i32{store32(0,0) let y=work(n) return load32(0)}
    `);
    assert.equal(f(0),41239);
    assert.equal(f(1),412379);
});

test('cleanup registrations scale with the program and preserve the return value',()=>{
    const f=run(`
        fn count()->i32 {store32(0,load32(0)+1) return 99}
        fn work()->i32 { ${'defer count() '.repeat(150)} return load32(0) }
        export fn run(n:i32)->i32 {store32(0,0) let before=work() return before*1000+load32(0)}
    `);
    assert.equal(f(0),150);
});

test('try and defer release heap allocations after success and failed growth',()=>{
    const lib=['arena','heap','alloc'].map(name=>c.read('../src/libwat/'+name+'.tw')).join('\n');
    const f=run('memory 2 2 frames auto\n'+lib+`
        fn work(n:i32)->?i32 {
            let p=try heapRequest(0,32)
            defer heapFree(0,p)
            let q=try heapRequest(0,n)
            defer heapFree(0,q)
            return Some(n)
        }
        export fn run(n:i32)->i32 {
            let ready=heapInit(0,200000,65536)
            let result=work(n)
            let value=match result{Some(x)=>x,None=>-1}
            return value+heapLive(0)
        }`);
    assert.equal(f(42),42);
    assert.equal(f(70000),-1);
});

test('independent units compare the full payload and error types',()=>{
    const DATA=unit('DATA','frames area32 export area32 fn get(n:i32)->Result(?i32,u8){return Ok(Some(n))}');
    const src=`frames area32 import "DATA" "get" fn get(n:i32)->Result(?i32,u8)
        export fn run(n:i32)->i32{match get(n){Ok(y)=>match y{Some(v)=>v,None=>0},Err(e)=>e}}`;
    const MAIN=unit('MAIN',src);
    assert.equal(link({DATA,MAIN}).MAIN.run(42),42);
    assert.throws(()=>link({DATA,MAIN:unit('MAIN',src.replace('u8','i8'))}),/expected/);
});

test('propagation, cleanup and constructor misuse are diagnosed',()=>{
    for (const [body,error] of [
        ['let x=try n return x',/TW0037/],
        ['defer n return n',/TW0038/],
        ['errdefer mark(3) return n',/TW0039/],
        ['let x:?i32=Some return n',/TW0036/],
        ['let x:?i32=Err(2) return n',/TW0032/],
        ['let x:Result(i32,u8)=Ok(n) let y:Result(i32,i32)=x return n',/expected Result\(i32,i32\), got Result\(i32,u8\)/],
    ]) assert.throws(()=>wasm('frames auto '+marks+'export fn run(n:i32)->i32{'+body+'}'),error);
    assert.throws(()=>wasm(`frames auto fn a()->Result(i32,u8){return Err(1)}
        fn b()->Result(i32,i32){let x=try a() return Ok(x)}
        export fn run(n:i32)->i32{return n}`),/expected i32, got u8/);
});

test('direct return propagation widens Memory64 store addresses',()=>{
    const src=c.read('../examples/cleanup.tw').toString().replace('frames auto','memory64 2 frames');
    const f=run(src);
    assert.equal(f(0),4221);
    assert.equal(f(1),231);
});

test('a trap does not unwind pending cleanup calls',()=>{
    const src=marks+`
        export fn run(n:i32)->i32 { defer mark(7) return 42/n }
    `;
    const {run:divide,memory}=new WebAssembly.Instance(new WebAssembly.Module(wasm(src))).exports;
    assert.throws(()=>divide(0),WebAssembly.RuntimeError);
    assert.equal(new Int32Array(memory.buffer)[0],0);
    assert.equal(divide(1),42);
    assert.equal(new Int32Array(memory.buffer)[0],7);
});
