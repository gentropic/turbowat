const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile,compileUnit,read} = require('../compiler');
const {link} = require('../compiler/link');
const modules = build();
const wasm = src=>compile(Buffer.from(src),modules,1,undefined,undefined,{file:'enum.tw'});
const run = src=>new WebAssembly.Instance(new WebAssembly.Module(wasm(src))).exports.run;
const unit = (name,src)=>compileUnit(name,Buffer.from(src),modules,1);
const choice = 'enum Choice { Empty, Value(i32) } ';

test('nested patterns over records and array elements',()=>{
    const f = run(read('../examples/enums.tw'));
    assert.deepEqual([0,1,2].map(f),[42,-2,0]);
    assert.throws(()=>f(3),WebAssembly.RuntimeError);
});

test('shared payload storage, constants, defaults and replacements',()=>{
    const f = run(`frames auto
        enum State { Ready, Count(i8), Data([3]i32), }
        struct Box { first:u8, state:State, last:u8 }
        const Default = Box{first:1,state:State.Count(-2),last:3}
        fn readBox(b:Box=Default)->i32 {
            match b.state { Ready=>0, Count(c)=>b.first+c+b.last, Data(a)=>a[1] }
        }
        export fn run(n:i32)->i32 {
            let a=[Default,Default]
            a[1].state=State.Data([2,n,4])
            let k=match a[1].state { State.Ready=>0, Data(xs)=>xs[1], Count(_)=>-1 }
            a[1].state=State.Ready
            return sizeof(State)+sizeof(Box)+k+readBox()+readBox(a[1])
        }`);
    assert.equal(f(6),42);
});

test('wide, flat and memory-backed arm results, and checked narrowing',()=>{
    for (const [src,expected] of [
        ['enum E{A,B(i32)} export fn run(n:i32)->i32{let x=match E.B(n) {A=>3,B(y)=>y+1} return x+1}',4],
        ['enum E{A,B(i32)} export fn run(n:i32)->i32{let x=match E.B(n) {A=>E.A,B(y)=>E.B(y+1)} match x {A=>4,B(y)=>y}}',3],
        ['struct P{x:i32,y:i32} enum E{A,B(P)} export fn run(n:i32)->i32{let a=match E.B(P{x:n,y:42}) {B(x)=>x,A=>P{x:1,y:2}} return a.x+a.y}',44],
        ['frames auto enum E{Empty,Value(i64)} fn f(x:E)->i64{match x{Empty=>0,Value(y)=>y+1}} export fn run(n:i32)->i32{return i32(f(E.Value(i64(n))))}',3],
        ['frames auto enum E{A,B(i32)} fn pair(x:E)->(i32,i32){match x{A=>0,1,B(v)=>v,v+2}} export fn run(n:i32)->i32{let a,b=pair(E.B(n)) return a+b}',6],
        ['enum E{A,B(i32)} export fn run(n:i32)->i32{let x=E.A let a=match x{A=>[n,2],B(v)=>[v,3]} return a[0]+a[1]}',4],
    ]) {
        assert.equal(run(src)(2),expected);
    }
    const f=run('enum E{X(u8)} export fn run(n:i32)->i32{match E.X(n){X(b)=>b}}');
    assert.equal(f(255),255);
    assert.throws(()=>f(256),WebAssembly.RuntimeError);
});

test('coverage, payload privacy, nominal types and scope',()=>{
    for (const [body,reason] of [
        ['match x {Value(v)=>v}',/TW0034: missing match arm Empty/],
        ['match x {Empty=>0,Choice.Empty=>1}',/TW0033/],
        ['match x {Oops=>1}',/TW0032/],
        ['match n {Empty=>0}',/TW0035/],
        ['match x {Value=>0}',/TW0036/],
        ['match x {Empty(v)=>v}',/TW0036/],
        ['match x {Value(v)=>v,Empty=>v}',/TW0003/],
        ['return x.Value',/no field/],
        ['let bad:Choice=Other.Empty return n',/TW0024/],
        ['let bad=Choice.Value return n',/TW0036/],
    ]) assert.throws(()=>wasm(choice+'enum Other{Empty} export fn run(n:i32)->i32{let x=Choice.Empty '+body+'}'),reason);
    for (const invalid of ['enum E{}','enum E{A,A}','enum E{A(E)}','enum E{A(Unknown)}'])
        assert.throws(()=>wasm(invalid+' export fn run(n:i32)->i32{return n}'));
});

test('area32 interfaces distinguish order, presence, nested payload and nominal type',()=>{
    const types='frames area32 '+choice+'enum Box{Item(Choice), End} ';
    const MAIN=unit('MAIN',types+`import "DATA" "pick" fn pick(x:Box)->Box
        export fn run(n:i32)->i32 {
            match pick(Box.Item(Choice.Value(n))) {
                Item(c)=>match c { Empty=>0, Value(v)=>v }, End=>-1
            }
        }`);
    const provider=src=>unit('DATA',src+'export area32 fn pick(x:Box)->Box{return x}');
    const DATA=provider(types);
    assert.equal(DATA.interface.format,'tw.interface/3.1');
    assert.equal(link({DATA,MAIN}).MAIN.run(42),42);
    for (const src of [types.replace('Empty, Value(i32)','Value(i32), Empty'),
        types.replace('(i32)',''),types.replace('i32','u32'),types.replaceAll('Choice','Other')])
        assert.throws(()=>link({DATA:provider(src),MAIN}),/expected/);
});

test('foreign tags trap before a payload can be read',()=>{
    const src='frames area32 '+choice+
        'export area32 fn check(x:Choice)->i32{match x{Empty=>1,Value(v)=>v}}';
    const {memory,check}=new WebAssembly.Instance(new WebAssembly.Module(wasm(src))).exports;
    const words=new Int32Array(memory.buffer);
    words.set([1,42],1);
    assert.equal(check(0,4),0);
    assert.equal(words[0],42);
    for (const tag of [-1,2,65536]) {
        words[1]=tag;
        assert.throws(()=>check(0,4),WebAssembly.RuntimeError);
    }
});

test('coverage scales past a word and subjects run once',()=>{
    const cases=Array.from({length:80},(_,i)=>'Case'+i);
    const src='frames auto enum Many{'+cases.join(',')+'} '+
        'fn next(n:i32)->Many{store32(0,load32(0)+1) return Many.Case79} '+
        'export fn run(n:i32)->i32{store32(0,0) match next(n){'+
        cases.map((name,i)=>name+'=>load32(0)+'+i).join(',')+'}}';
    assert.equal(run(src)(0),80);
});

const prune = require('../compiler/prune');
const {calls,parse} = prune.decode;
const {backend,filter} = require('../compiler');
const emitter = backend('x86_64',modules);

function tables(spec) {
    const found = [];
    for (const body of parse(spec).bodies)
        calls(body,()=>{},(op,arg,pos)=>{ if (op===14) found.push(body.subarray(pos)); });
    return found;
}

test('dense dispatch respects shuffled arms, LEB boundaries and the default trap',()=>{
    for (const n of [1,3,4,127,128,129,256]) {
        const tags=Array.from({length:n},(_,i)=>'V'+i);
        const arms=tags.map((v,i)=>v+'=>'+(i-7)).reverse();
        const spec=unit('DATA','frames area32 enum Tag{'+tags+'} '+
            'export area32 fn check(t:Tag)->i32{match t{'+arms+'}}');
        assert.equal(tables(spec).length,Number(n>=4));
        const {check,memory}=new WebAssembly.Instance(new WebAssembly.Module(spec.wasm)).exports;
        const words=new Int32Array(memory.buffer);
        for (let i=0;i<n;i++) {
            words[1]=i;
            assert.equal(check(0,4),0);
            assert.equal(words[0],i-7);
        }
        for (const tag of [-1,n]) {
            words[1]=tag;
            assert.throws(()=>check(0,4),WebAssembly.RuntimeError);
        }
        const {code}=filter(emitter,spec.wasm,'-c');
        if (n>=4) assert.ok(code.includes(Buffer.from('8b0482e9','hex')));
    }
});

test('nested dispatch keeps separate joins and survives pruning',()=>{
    const spec=unit('MAIN',`frames auto enum E{A,B,C,D(i32)}
        fn inc(n:i32)->i32{return n+1}
        fn score(x:E,y:E)->i32{
            match x{C=>3,B=>2,D(v)=>match y{A=>inc(v),B=>1,C=>2,D(w)=>w+v},A=>0}
        }
        export fn run(n:i32)->i32{return score(E.D(n),E.A)}`);
    const compact=prune({MAIN:spec}).get('MAIN');
    assert.equal(tables(compact).length,2);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(compact.wasm)).exports.run(41),42);
    assert.ok(filter(emitter,compact.wasm,'-c').code.includes(Buffer.from('486304824801d0ffe0','hex')));
    // An out-of-profile duplicate target must never leave an unpatched slot.
    const bad=Buffer.from(compact.wasm);
    const pos=bad.indexOf(tables(compact)[0]);
    assert.ok(pos>0);
    bad[pos+2]=bad[pos+3];
    assert.throws(()=>filter(emitter,bad,'-c'));
});

test('known tags check dead arms without emitting them or allocating empty values',()=>{
    const src=`frames 4 enum E{A,B([100]i32),C,D} const Empty=E.A
        export fn run(n:i32)->i32{match Empty{A=>n,B(y)=>y[0]+y[1],C=>1,D=>2}}`;
    const spec=unit('MAIN',src);
    assert.equal(tables(spec).length,0);
    assert.equal(run(src)(42),42);
    assert.equal(run(src.replace('match Empty','match E.A'))(42),42);
    assert.throws(()=>wasm(src.replace('y[0]','unknown')),/TW0003/);
    assert.throws(()=>wasm(src.replace(',D=>2','')),/TW0034/);
    assert.throws(()=>wasm(src.replace('match Empty','match E.A(1)')),/TW0036/);
    const payload=`frames auto enum E{A,B(i32),C,D}
        fn next(n:i32)->i32{store32(0,load32(0)+1) return n}
        export fn run(n:i32)->i32{store32(0,0)
            let k=match E.B(next(n)){A=>next(n),D=>0,B(x)=>x,C=>next(n)}
            return k+load32(0)}`;
    assert.equal(run(payload)(41),42);
    assert.equal(tables(unit('MAIN',payload)).length,0);
});

test('a local match fits exactly one enum and preserves later live locals',()=>{
    const src=`frames 16 enum E{A,B(i32),C,D}
        export fn run(n:i32)->i32{
            let x=E.B(n) let y=E.B(42)
            let z=match x{A=>1,B(a)=>a,C=>3,D=>4}
            match y{A=>2,B(b)=>z+b,C=>3,D=>4}
        }`;
    assert.equal(run(src)(7),49);
    assert.throws(()=>wasm(src.replace('frames 16','frames 12')),/TW0027/);
});
