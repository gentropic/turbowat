const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../compiler');
const execute = require('../runtime/streams');
const modules = c.build();
const header = 'edition 0.9\nmemory 2 3\nframes area32 auto\n';
const memory = c.read('../src/libwat/memory.tw').toString();

function compile(source) {
    const bytes = Buffer.from(source);
    const wasm = c.compile(bytes,modules,1);
    assert.deepEqual(wasm,c.compile(bytes,modules,512));
    return new WebAssembly.Module(wasm);
}

test('a framed direct entry can precede helpers in 0.9 but cannot be reentered',()=>{
    const main = 'export fn run(n:i32)->i32{return f(n)}\n';
    const helper = 'fn f(n:i32)->i32{return n+2}\n';
    assert.equal(new WebAssembly.Instance(compile(header+main+helper)).exports.run(40),42);
    for (const source of [
        header+main+helper+'export fn again(n:i32)->i32{return n}',
        header+main+'fn f(n:i32)->i32{return run(n)}',
        header+'export fn run(n:i32)->i32{return run(n)}',
        header.replace('0.9','0.8')+'export fn run(n:i32)->i32{return n}\n'+helper
    ]) assert.throws(()=>compile(source),/Compiler error 28/);
});

test('reservations retry exact growth and reject overflow without moving the cursor',()=>{
    const source = header + `export fn run(start:i32,count:i32)->i32 {
    return reserveSpan(start,count) orelse -1
}
` + memory;
    const api = new WebAssembly.Instance(compile(source)).exports;
    const pages = ()=>api.memory.buffer.byteLength/65536;
    assert.equal(api.run(65536,0),65536);
    assert.equal(pages(),2);
    for (const [start,count] of [[-1,1],[1,-1],[1,2147483647],[2147483647,1],[0,131073]])
        assert.equal(api.run(start,count),-1);
    assert.equal(pages(),2);
    assert.equal(api.run(65536,1),65537);
    assert.equal(pages(),3);
    assert.equal(api.run(131071,1),131072);
    assert.equal(api.run(131072,1),-1);
});

test('moves match copyWithin for overlapping and unaligned spans right up to the page end',()=>{
    const source = header + `export fn run(dst:i32,src:i32,n:i32)->i32 {
    if moveBytes(dst,src,n) { return 1 }
    return 0
}
` + memory;
    const api = new WebAssembly.Instance(compile(source)).exports;
    const raw = Buffer.from(api.memory.buffer,65536);
    raw.fill(Buffer.from(Array.from({length:251},(_,i)=>i)));
    const expect = Buffer.from(raw);
    for (let n=0;n<=19;n++) for (const delta of [0,1,2,3,4,7,21]) {
        const a = raw.length-n, b = a-delta;
        for (const [dst,src] of [[a,b],[b,a]]) {
            expect.copyWithin(dst,src,src+n);
            assert.equal(api.run(dst,src,n),1);
            assert.ok(raw.equals(expect));
        }
    }
    for (const args of [[-1,0,1],[0,0,-1],[65536,0,1],[0,65535,2],[0,1,2147483647]]) {
        assert.equal(api.run(...args),0);
        assert.ok(raw.equals(expect));
    }
});

test('area32 omitted arguments overwrite reused words just like explicit values',()=>{
    const {link} = require('../compiler/link');
    const start = 'edition 0.9\nmemory 1 1\nframes area32 auto\n';
    for (const [type,literal,value] of [
        ['bool','false',0],['bool','true',1],['u8','250',250],
        ['i8','-7',-7],['u16','45000',45000],['i16','-1000',-1000]
    ]) {
        const signature = `fn flag(n:i32,on:${type}=${literal},k:i32=0)->i32`;
        const provider = start+`export area32 ${signature} {return 10*n+i32(on)+k}`;
        const client = start+`import "LIB" "flag" ${signature}
struct P { a:i32,b:i32,d:i32 }
fn dirty(p:P)->i32 { let q=p; return q.a+q.b+q.d }
fn use(p:P,n:i32)->i32 {
    let z=dirty(p)
    if n==0 { return flag(3) }
    if n==1 { return flag(k=1,n=3) }
    return flag(3,${literal})
}
export fn run(n:i32)->i32 {
    let p=P{a:0x7a7a7a7a,b:0x7b7b7b7b,d:0x7c7c7c7c}
    return use(p,n)
}`;
        const units = {
            LIB:c.compileUnit('LIB',Buffer.from(provider),modules,1),
            MAIN:c.compileUnit('MAIN',Buffer.from(client),modules,1)
        };
        const {run} = link(units).MAIN;
        assert.deepEqual([run(0),run(1),run(2)],[30+value,31+value,30+value],type);
    }
});

test('output paths and short writes preserve the buffer and failed closes retire handles',()=>{
    const declarations = c.read('../src/libwat/stdio-imports.tw').toString().split('\n')
        .filter(line=>/^enum | fn (nextArg|getByte|openOutput|writeOutput|closeOutput)\(/.test(line));
    const source = header+declarations.join('\n')+`
export fn run(seed:i32)->i32 {
    let n = nextArg(0,65536)
    let h = openOutput(n-1) catch _ { return 1 }
    if getByte(n-1)!=33 { return 2 }
    _ = writeOutput(h,65536,0) catch _ { return 3 }
    _ = writeOutput(h,65535,2) catch _ {
        _ = writeOutput(h,1,n-1) catch _ { return 4 }
        closeOutput(h) catch _ { return 5 }
        return 0
    }
    return 6
}`;
    const program = {
        WATIO:c.compileUnit('WATIO',c.read('../src/libwat/stdio.tw'),modules),
        MAIN:c.compileUnit('MAIN',Buffer.from(source),modules)
    };
    let opens = 0, closes = 0;
    const output = [];
    const io = {create(path,append){
        opens++;
        assert.equal(path.toString(),'abc');
        assert.equal(append,false);
        return {write(b){ output.push(b[0]); return 1; },close(){ closes++; }};
    }};
    for (const arg of ['!','a\0b!','']) assert.equal(execute.units(program,[arg],io),1);
    assert.equal(opens,0);
    assert.equal(execute.units(program,['abc!'],{}),1);
    assert.equal(execute.units(program,['abc!'],io),0);
    assert.equal(Buffer.from(output).toString(),'bc!');
    assert.equal(closes,1);
    for (const sent of [0,-1,4,0.5]) {
        io.create = ()=>({write(){return sent;},close(){closes++;}});
        assert.equal(execute.units(program,['abc!'],io),4);
    }
    assert.equal(closes,5);
    io.create = ()=>({write:b=>b.length,close(){
        closes++;
        throw Object.assign(Error('failed close'),{code:'EIO'});
    }});
    assert.equal(execute.units(program,['abc!'],io),5);
    assert.equal(closes,6);
});
