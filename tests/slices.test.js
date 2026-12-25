const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile} = require('../compiler');
const modules = build();
const wasm = (src,block=1)=>compile(Buffer.from(src),modules,block);
const program = body=>'export fn run(n:i32)->i32{'+body+'}';
const run = (body,prefix='')=>new WebAssembly.Instance(new WebAssembly.Module(wasm(prefix+program(body)))).exports.run;

test('byte strings preserve embedded zeros, escapes and unsigned bytes',()=>{
    const body=String.raw`let s:[]u8="A\0\xff\"\n\t\\'\r"
        let empty=""
        let r=empty.len
        for i,b in s { r=r*31+b }
        return r`;
    let expected=0;
    for(const b of [65,0,255,34,10,9,92,39,13]) expected=(expected*31+b)|0;
    assert.equal(run(body)(0),expected);
    assert.deepEqual(wasm(program(body)),wasm(program(body),128));
    assert.equal(run('let s="abc" return s[2]+s.len')(0),102);
    assert.equal(run('let s="" return s.len','memory 0 ')(0),0);
});

test('slice endpoints run once, left to right, before the loop',()=>{
    const prefix='frames auto fn tick(x:i32)->i32{store8(0,10*load8(0)+x) return x} ';
    const f=run('let a="01234" let b:[]u8=a[tick(1):tick(4)] let c:[]u8=b[1:] '+
        'let total=0 for i,v in c {total=total+i+v} return total+load8(0)',prefix);
    assert.equal(f(0),116);
});

test('read-only slices observe owner updates and preserve nested layout',()=>{
    const f=run('let a:[3]Point=[] let s:[]Point=a[1:] a[1].x=42 let x=s[0].x '+
       'for i,p in s {x=x+i+p.x} return x','frames auto struct Point{x:i32,y:i32} ');
    assert.equal(f(0),85);
    assert.equal(run('let a:[2][2]i32=[[1,2],[3,4]] let b:[][2]i32=a[:] return b[n][1]')(1),4);
    assert.equal(run('let a:[2]i64=[1,i64(1)<<32] let b:[]i64=a let x=0 for v in b {x=x+wrap32(v>>32)} return x','frames auto ')(0),1);
});

test('slice bounds and indexing trap before crossing the owner',()=>{
    const f=run('let a="1234" let b:[]u8=a[n:4] return b.len');
    assert.equal(f(4),0);
    for(const n of [-1,5,2147483647]) assert.throws(()=>f(n),WebAssembly.RuntimeError);
    for(const body of ['let s:[]u8=a[:n] return s.len','let s:[]u8=a[1:3] return s[n]']) {
        const g=run('let a="1234" '+body);
        for(const n of [-1,5]) assert.throws(()=>g(n),WebAssembly.RuntimeError);
    }
    assert.throws(()=>run('let a="1234" let s:[]u8=a[1:1] return s[0]')(0),WebAssembly.RuntimeError);
});

test('range bounds and view descriptors are snapshots',()=>{
    assert.equal(run('let x=0 for i in -1..n {n=0 if i==0 {continue} x=x+i} return x')(4),5);
    assert.equal(run('let x=0 for i in n..2 {x=x+i} return x')(3),0);
    assert.equal(run('let x=0 for i in 2147483646..2147483647 {x=x+1} return x')(3),1);
    assert.equal(run('store8(7,41) view a=[7,2] let x=0 for i,b in a {a=[0,0] x=x+i+b} return x')(0),42);
    assert.equal(run('let s="abc" let x=0 for i in 0..s.len {if i==2 {break} x=x+s[i]} return x')(0),195);
});

test('slice owners and loop bindings obey scope and type rules',()=>{
    for (const body of ['let s="bad\\q"', 'let s="bad','let s:[]i32="x"', 'let s:[]i32=a',
        'let s:[]u8=a[1]','let s:[]u8=a[1:2] s[0]=2','a[0]=1','let b=a','return a',
        'for i,v in a {i=2}', 'for i,v in a {v=2}', 'for i,i in a {}',
        'for i in 0..n {i=0}', 'for i in 0..n {} return i','if n {let v:[]u8=a} return v.len']) {
        const tail=body.includes('return ')?'':' return 0';
        assert.throws(()=>run('let a="xy" '+body+tail),/Compiler error/,body);
    }
    assert.equal(run('if n {let x="1234"} let y="abcd" return y[0]','frames 4 ')(1),97);
});

test('word count preserves state across short reads and reports I/O failures',()=>{
    const src=require('node:fs').readFileSync(require.resolve('../examples/words.tw'));
    const code=new WebAssembly.Module(compile(src,modules,1));
    const input=Buffer.from('one\ttwo\nthree\r\n'+'x'.repeat(600)+'\0x  five');
    for (const block of [1,3,512,-1,0]) {
        let pos=0, output='';
        const {memory,run}=new WebAssembly.Instance(code,{platform:{
            read(p,n){
                if(block<0) return -1;
                const count=input.copy(Buffer.from(memory.buffer),p,pos,pos+Math.min(n,block||512));
                pos+=count;
                return count;
            },
            write(p,n){
                if(!block) return -1;
                output+=Buffer.from(memory.buffer,p,n).toString();
                return n;
            }
        }}).exports;
        assert.equal(run(0),block>0?0:1);
        assert.equal(output,block>0?'5\n':'');
    }
});

test('packed slices use the element stride and protect the surrounding bytes',()=>{
    for (const prefix of ['frames ','frames auto ','frames area32 ','memory64 2 frames ']) {
        const f=run('let a:[4]i16=[1,-7,12,5] let s:[]i16=a[n:3] let x=0 '+
            'for i,v in s {if i==1 {continue} x=x+v} return x+s.len+a[3]',prefix);
        assert.equal(f(1),0);
        assert.equal(f(3),5);
        assert.throws(()=>f(-1),WebAssembly.RuntimeError);
        assert.equal(run('let s="abcdefghi" let t:[]u8=s[3:8] return t[1]+t[4]',prefix)(0),205);
        assert.equal(run('store8(0,42) view bytes=[0,1] let x=0 for b in bytes { x=x+b } return x',prefix)(0),42);
    }
});

test('string storage scales to the frame and never escapes into raw bytes',()=>{
    const data='z'.repeat(4095)+'!';
    const src='let text="'+data+'" return text[4095]+text.len';
    assert.equal(run(src,'frames 4096 ')(0),4129);
    assert.throws(()=>run(src,'frames 4092 '),{status:27});
    assert.throws(()=>run('let s="hi" store8(0,1) return s[0]'),{status:26});
    assert.equal(run('let s="hi" store8(0,1) return s[0]','frames 4 ')(0),104);
});

test('range endpoints run once, even for an empty range',()=>{
    const prefix='frames auto fn step(x:i32)->i32{store8(0,10*load8(0)+x) return x} ';
    const f=run('let x=0 for k in step(2)..step(n) {x=x+k} return x+load8(0)',prefix);
    assert.equal(f(1),21);
    assert.equal(run('let x=0 for k in step(2)..step(n) {x=x+k} return x+load8(0)',prefix)(4),29);
});

test('field example selects fields by zero-based index',()=>{
    const src=require('node:fs').readFileSync(require.resolve('../examples/fields.tw'));
    const {run}=new WebAssembly.Instance(new WebAssembly.Module(compile(src,modules,1))).exports;
    assert.deepEqual([-1,0,1,2,3].map(n=>run(n)),[-1,12,42,105,-1]);
});

test('string literals preserve UTF-8 and reject malformed raw sequences at any refill',()=>{
    const s='a\u00e7\u00e3o \u4e16\u754c \ud83d\ude80';
    const bytes=Buffer.from(s);
    const body='let s="'+s+'" return s[n]';
    const f=run(body);
    assert.deepEqual(Array.from(bytes,(_,i)=>f(i)),Array.from(bytes));
    assert.throws(()=>wasm('export fn run()->i32{let s="unfinished'),e=>e.status===4);
    assert.deepEqual(wasm(program(body)),wasm(program(body),4096));
    for(const raw of [[0x80],[0xc0,0x80],[0xe0,0x80,0x80],[0xed,0xa0,0x80],[0xf4,0x90,0x80,0x80],[0xf0,0x90]]) {
        const src=Buffer.concat([Buffer.from('export fn run()->i32{let s="'),Buffer.from(raw),Buffer.from('" return s.len}')]);
        assert.throws(()=>wasm(src),e=>e.status===43 && /UTF-8/.test(e.message));
    }
});
