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

for (const mode of ['auto','area32','area32 auto']) {
    test(mode+' expression try, explicit translation and fallible cleanup',()=>{
        const sample=c.read('../examples/scoped.tw').toString().replace('frames auto','frames '+mode);
        const f=run(sample);
        assert.deepEqual([0,1,2].map(f),[30,2,3]);
        const g=run(`frames auto fn read(n:i32)->?i32 {if n{return Some(n)} return None} fn add(a:i32,b:i32)->i32{return a+b} fn work(n:i32)->?i32 {defer {store32(0,5)} return Some(add(2,try read(n)*3)+try read(n))} export fn run(n:i32)->i32 {match work(n){None=>load32(0),Some(x)=>x}}`.replace('frames auto','frames '+mode));
        assert.deepEqual([0,1,2].map(g),[5,6,10]);
    });

    test(mode+' try handles local, record, narrow and wide operands',()=>{
        const f=run('frames '+mode+`
            struct Pair{x:i32,y:i32}
            fn pair(n:i32)->?Pair{return Some(Pair{x:n,y:5})}
            fn sum(p:Pair)->i32{return p.x+p.y}
            fn big(n:i32)->?i64{return Some(i64(n)<<32)}
            fn work(n:i32)->?i32{
                let narrow:?u8=Some(3)
                let x=try (narrow)+2
                let y=try ((big(n)))
                return Some(sum(try pair(n))+x+i32(y>>32))
            }
            export fn run(n:i32)->i32{match work(n){Some(x)=>x,None=>0}}`);
        assert.equal(f(16),42);
    });
}

test('try evaluates its operand once and skips remaining arguments on failure',()=>{
    const f=run(`frames auto
        fn read(n:i32)->?i32{
            store32(0,load32(0)+1)
            if n {return Some(n)}
            return None
        }
        fn add(x:i32,y:i32)->i32{return x+y}
        fn work(n:i32)->?i32{
            try (read(1))
            return Some(add(try read(n),try read(2)))
        }
        export fn run(n:i32)->i32{
            store32(0,0)
            match work(n){None=>load32(0),Some(x)=>x*10+load32(0)}
        }`);
    assert.equal(f(0),2);
    assert.equal(f(2),43);
});

test('inner cleanups finish before one shared function exit',()=>{
    const f=run(`fn mark(n:i32)->void{store32(0,load32(0)*10+n)}
fn work(n:i32)->i32{
    defer {defer mark(9) mark(8)}
    if n==0 {return 1}
    defer mark(7)
    while n>0 {defer mark(3) if n==1 {return 2} break}
    return 3
}
export fn run(n:i32)->i32{store32(0,0) let y=work(n) return 10000*y+load32(0)}`);
    assert.deepEqual([0,1,2].map(f),[10089,23789,33789]);
    const bytes=count=>wasm(`
        fn mark(n:i32)->void{store32(0,n)}
        export fn run(n:i32)->i32{
            defer {${'mark(n) '.repeat(count)}}
            if n==0 {return 3}
            if n==1 {return 4}
            return 5
        }`).length;
    assert.equal(bytes(3)-bytes(2),bytes(2)-bytes(1));
    assert.equal(bytes(2)-bytes(1),6);
});

test('deferred calls discard wide and record results and see current bindings',()=>{
    const f=run(`frames auto
        struct P{x:i32,y:i32}
        fn first(n:i32)->i64{store32(0,10*load32(0)+n) return i64(n)}
        fn second(n:i32)->P{store32(0,n) return P{x:n,y:n}}
        fn work(n:i32)->P{
            let value=n
            defer first(value)
            defer second(4)
            value=value+1
            return P{x:2,y:1}
        }
        export fn run(n:i32)->i32{let p=work(n) return load32(0)+p.x+p.y}`);
    assert.equal(f(2),46);
});

test('discarding narrow and multiple results uses the right call convention',()=>{
    for(const type of ['u8','u16','i8','i16','bool','(i32,i32)']) {
        const f=run(`frames auto
            fn report(n:i32)->${type}{store32(0,n) return ${type[0]==='('?'n,n':'1'}}
            fn work(n:i32)->void{defer report(n)}
            export fn run(n:i32)->i32{work(n) return load32(0)}`);
        assert.equal(f(42),42);
    }
});

test('void and i32 remain distinct across direct and area interfaces',()=>{
    for(const prefix of ['', 'frames area32 ']) {
        const src=prefix+'export '+(prefix?'area32 ':'')+'fn consume(n:i32)->';
        const LIB=unit('LIB',src+'void {if n {return}}');
        const MAIN=unit('MAIN',prefix+`import "LIB" "consume" fn consume(n:i32)->void
            export fn run(n:i32)->i32{consume(n) return n+2}`);
        assert.equal(link({LIB,MAIN}).MAIN.run(40),42);
        assert.throws(()=>link({LIB:unit('LIB',src+'i32 {return n}'),MAIN}),/expected/);
    }
});

test('cleanup cannot lose a Result, exit its owner or use a void value',()=>{
    for(const [body,code] of [
        ['defer close(n)',42],['defer {return Ok}',41],
        ['defer {try close(n)}',41],['while n {defer {break} break}',41],
        ['let x=mark(n)',40],['let x=try close(n)',40]
    ]) assert.throws(()=>wasm(`frames auto
        fn close(n:i32)->Result(void,i32){return Ok}
        fn mark(n:i32)->void{}
        fn work(n:i32)->Result(void,i32){${body} return Ok}
        export fn run(n:i32)->i32{return n}`),new RegExp('TW00'+code));
});
