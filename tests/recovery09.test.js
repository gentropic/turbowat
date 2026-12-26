// Recovery with catch and orelse, written from chapter 12 of the 0.9 draft
// before either existed. Expectations come from the text, not a compiler.
// Set TW_COMPILER to the compiler directory of another checkout to test it.
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const c = require(process.env.TW_COMPILER ? path.resolve(process.env.TW_COMPILER) : '../compiler');
const modules = c.build();

// mark(x) appends a digit to a trace kept at raw offset zero.
const prelude = `edition 0.9
memory 2 2
frames area32 auto
enum Low { Missing, Broken }
enum High { Input, Output }
fn mark(x:i32) { store32(0,10*load32(0)+x) }
// 0 fails with Missing, 1 with Broken, anything else succeeds.
fn get(n:i32) -> Result(i32,Low) {
    mark(1)
    if n == 0 { return Err(Low.Missing) }
    if n == 1 { return Err(Low.Broken) }
    return Ok(n)
}
fn find(n:i32) -> ?i32 {
    mark(1)
    if n == 0 { return None }
    return Some(n)
}
`;
const compile = body=>c.compile(Buffer.from(prelude+body),modules,1,undefined,undefined,{file:'recovery.tw'});
function runner(body) {
    const run = new WebAssembly.Instance(new WebAssembly.Module(compile(body))).exports.run;
    return (...args)=>args.map(n=>run(n));
}
const entry = body=>'export fn run(n:i32)->i32 {\n'+body+'\n}';
const rejects = (body,why)=>assert.throws(()=>compile(body),/error/i,why);

test('the fixtures compile without recovery syntax',()=>{
    assert.deepEqual(runner(entry('let r = get(n)\nlet s = find(n)\nreturn load32(0)'))(0,5),[11,1111]);
});

test('catch yields the success value and runs its handler only on failure',()=>{
    const f = runner(entry(`let x = get(n) catch e {
        mark(2)
        return 100+load32(0)
    }
    return 10*x+load32(0)`));
    assert.deepEqual(f(5),[51]);          // evaluated once, no handler
    assert.deepEqual(runner(entry(`let x = get(n) catch e { mark(2)
        return load32(0) }
        return x`))(0),[12]);
});

test('the handler receives the error and can translate its type',()=>{
    const f = runner(`fn translate(e:Low) -> High { return match e { Missing => High.Input, Broken => High.Output } }
    fn outer(n:i32) -> Result(i64,High) {
        let x = get(n) catch e { return Err(translate(e)) }
        return Ok(i64(x)<<32)
    }
    `+entry('let r = outer(n)\nreturn match r { Ok(v) => i32(v>>32), Err(e) => match e { Input => -1, Output => -2 } }'));
    assert.deepEqual(f(0,1,5),[-1,-2,5]);
});

test('continue and break leave the handler through the loop body cleanups',()=>{
    // Items 3,0,2: a failure is noted, its cleanup runs, later items go on.
    const body = exit=>entry(`let total = 0
        for i in 0..3 {
            defer mark(9)
            let item = 2
            if i == 0 { item = 3 }
            if i == 1 { item = 0 }
            let x = get(item) catch e {
                defer mark(8)
                mark(7)
                ${exit}
            }
            total += x
        }
        if n == 0 { return total }
        return load32(0)`);
    assert.deepEqual(runner(body('continue'))(0),[5]);
    assert.deepEqual(runner(body('continue'))(1),[19178919]);
    assert.deepEqual(runner(body('break'))(0),[3]);
    assert.deepEqual(runner(body('break'))(1),[191789]);
});

test('errdefer follows the outcome the handler returns',()=>{
    const work = result=>runner(`fn work(n:i32) -> Result(i32,High) {
        defer mark(3)
        errdefer mark(4)
        let x = get(n) catch e { return ${result} }
        return Ok(x)
    }
    `+entry('let r = work(n)\nreturn load32(0)'));
    assert.deepEqual(work('Err(High.Input)')(0),[143]);
    assert.deepEqual(work('Ok(0)')(0),[13]);
    assert.deepEqual(work('Err(High.Input)')(5),[13]);
});

test('a failed operand leaves the assigned place unchanged',()=>{
    const f = runner(entry(`let x = 40
        while true {
            x = get(n) catch e { break }
            return x
        }
        return x`));
    assert.deepEqual(f(0,5),[40,5]);
});

test('a handler may exit through both branches of an if',()=>{
    // Chapter 11 never requires a return after two returning branches.
    const f = runner(entry(`let x = get(n) catch e {
        let code = match e { Missing => 1, Broken => 2 }
        if code == 1 { return 10 } else { return 20 }
    }
    return x`));
    assert.deepEqual(f(0,1,5),[10,20,5]);
});

test('a handler that can complete normally is rejected',()=>{
    rejects(entry('let x = get(n) catch e { mark(2) }\nreturn x'),'falls through');
    rejects(entry('let x = get(n) catch e { }\nreturn x'),'empty');
    rejects(entry('let x = get(n) catch e { if n == 0 { return 1 } }\nreturn x'),'one path falls through');
    rejects(entry('let x = get(n) catch e { while n == 0 { return 1 } }\nreturn x'),'the loop may be empty');
    rejects(entry('let x = get(n) catch e { continue }\nreturn x'),'continue outside a loop');
});

test('the error name exists only in its handler and can be reused',()=>{
    const f = runner(entry(`let x = get(n) catch e { return 1 }
        let y = get(n-2) catch e { return 2 }
        let e = 3
        return x+y+e`));
    assert.deepEqual(f(0,2,5),[1,2,11]);
    rejects(entry('let x = get(n) catch e { return 1 }\nlet y = e\nreturn x'),'escaped error');
    rejects(entry('let x = get(n) catch e { return x }\nreturn x'),'value used in its own handler');
});

test('catch applies to results only',()=>{
    rejects(entry('let x = find(n) catch e { return 1 }\nreturn x'),'option');
    rejects(entry('let x = n catch e { return 1 }\nreturn x'),'plain value');
    rejects(entry('let x:bool = get(n) catch e { return 1 }\nreturn 0'),'success type');
});

test('handlers can propagate and nest',()=>{
    const f = runner(`fn work(n:i32) -> Result(i32,Low) {
        let x = get(n) catch first {
            let y = get(n+1) catch second { return Err(second) }
            let z = try get(n+3)
            return Ok(10*y+z)
        }
        return Ok(x)
    }
    `+entry('let r = work(n)\nreturn match r { Ok(v) => v, Err(e) => match e { Missing => -1, Broken => -2 } }'));
    assert.deepEqual(f(0,1,5),[-2,24,5]);
});

test('catch carries records, wide errors and void success',()=>{
    const f = runner(`struct Big { tag:i64, words:[64]i32, last:bool }
    fn big(n:i32) -> Result(Big,i64) {
        if n == 0 { return Err(i64(6)<<32) }
        let b = Big{tag:i64(n)<<32,words:[],last:true}
        b.words[63] = n
        return Ok(b)
    }
    fn check(n:i32) -> Result(void,Low) {
        if n == 1 { return Err(Low.Broken) }
        return Ok
    }
    `+entry(`let b = big(n) catch e { return i32(e>>32) }
        check(n) catch e { return -5 }
        return i32(b.tag>>32)+b.words[63]+i32(b.last)`));
    assert.deepEqual(f(0,1,5),[6,-5,11]);
});

test('catch does not handle traps',()=>{
    const f = runner(`fn risky(n:i32) -> Result(i32,Low) { return Ok(6/n) }
    `+entry('let x = risky(n) catch e { return -1 }\nreturn x'));
    assert.deepEqual(f(2),[3]);
    assert.throws(()=>f(0),WebAssembly.RuntimeError);
});

test('catch can end a returned expression',()=>{
    assert.deepEqual(runner(entry('return get(n) catch e { return -1 }'))(0,5),[-1,5]);
});

test('catch can end an argument',()=>{
    const f = runner('fn max(a:i32,b:i32)->i32 {\nif a > b { return a }\nreturn b\n}\n'+
        entry('return max(get(n) catch e { return -1 },3)'));
    assert.deepEqual(f(0,2,5),[-1,3,5]);
});

test('orelse exits the nearest loop and runs the cleanups it crosses exactly once',()=>{
    for (const action of ['break','continue']) {
        const body = entry(`let sum=0
            for i in 0..3 {
                defer mark(9)
                if i==1 {
                    defer mark(8)
                    let v=find(n) orelse ${action}
                    sum+=v
                }
                sum+=1
            }
            return load32(0)*10+sum`);
        assert.deepEqual(runner(body)(0),[action==='break' ? 91891 : 918992]);
        assert.deepEqual(runner(body)(2),[918995]);
        rejects(entry('let x=find(n) orelse '+action+'\nreturn x'),'outside loop');
        rejects(entry('while n>0 { defer { let x=find(n) orelse '+action+' }\nbreak }\nreturn 0'),'cleanup');
    }
});

test('loop recovery crosses calls, logical operators, nested options and both match layouts',()=>{
    const body = `enum Four { A, B, C, D }
        fn add(a:i32,b:i32)->i32 {return a+b}
        fn tag(n:i32)->Four {if n==0 {return Four.A}; return Four.D}
    `+entry(`let total=0
        for i in 0..4 {
            let w=match tag(i) {A=>find(i) orelse continue, B=>7, C=>8, D=>2}
            if i>0 && (find(i-1) orelse continue)>0 {
                let x=add(w,find(0) orelse (find(i-2) orelse continue))
                total+=x
            }
        }
        while n>0 {
            n-=1
            total+=match get(n) {Ok(x)=>x,Err(e)=>find(0) orelse break}
        }
        return total`);
    assert.deepEqual(runner(body)(0,4),[3,8]);
});

test('absent values skip pending stores and remaining arguments without losing wide payloads',()=>{
    const body = `fn value(n:i32)->?u64 { if n==0 { return None }; return Some(9u64) }
        fn effect()->u64 { mark(2); return 1u64 }
        fn add(a:u64,b:u64)->u64 {return a+b}
    `+entry(`let x=4u64
        while n>0 {
            n-=1
            x=add(value(n) orelse break,effect())
        }
        return i32(x)+load32(0)`);
    assert.deepEqual(runner(body)(1,2),[4,12]);
});

test('orelse evaluates its fallback only on absence',()=>{
    const f = runner(`fn other() -> i32 { mark(2)
        return 7 }
    `+entry('let x = find(n) orelse other()\nreturn 100*x+load32(0)'));
    assert.deepEqual(f(5),[501]);
    assert.deepEqual(runner(entry('return find(n) orelse 1+2'))(0,5),[3,5]);
    // C33: a present zero is a value, not absence.
    assert.deepEqual(runner(entry('let z:?i32 = Some(0)\nreturn z orelse 1/n'))(0),[0]);
});

test('orelse can return instead of supplying a value',()=>{
    const f = runner(`fn twice(n:i32) -> ?i32 {
        errdefer mark(4)
        let x = find(n) orelse return None
        return Some(2*x)
    }
    `+entry('let r = twice(n)\nreturn match r { Some(x) => x, None => load32(0) }'));
    assert.deepEqual(f(0),[14]);
    assert.deepEqual(f(5),[10]);
});

test('orelse applies to options with a matching payload',()=>{
    rejects(entry('return get(n) orelse 1'),'result');
    rejects(entry('return n orelse 1'),'plain value');
    rejects(entry('return find(n) orelse true'),'fallback type');
});

// Exercise the same source across refill boundaries, including the
// lookahead that distinguishes a complete match from a larger expression.
function both(source) {
    const input = Buffer.from(source);
    const wasm = c.compile(input,modules,1);
    assert.deepEqual(wasm,c.compile(input,modules,512));
    return new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run;
}

test('option and result evidence crosses array, constant and match boundaries',()=>{
    for (const [left,right,size] of [
        ['Ok','Err(1)',8], ['None','Some(7u64)',12], ['Some(7)','Some(7u64)',12],
        ['Ok(7u64)','Err(4)',12], ['Ok(7)','Err(4u64)',12],
    ]) for (const [a,b] of [[left,right],[right,left]]) {
        const run = both(prelude+`const Values = [${a},${b}]
        `+entry(`let first = Values
            let second = [${a},${b}]
            let third = match Low.Missing {Missing=>[[${a}]],Broken=>[[${b}]]}
            return sizeof(first)+10*sizeof(second)+100*sizeof(third)`));
        assert.equal(run(0),122*size);
    }
    for (const x of ['[None]', '[Ok(1)]', '[Err(1)]', '[Some(1u64),Some(1i32)]',
                     '[Some(1),Err(1)]', '[Some(1u8),Some(256)]']) {
        rejects(entry('let invalid='+x+'\nreturn n'),x);
        rejects('const X='+x+'\n'+entry('return n'),x);
    }
});

test('option payloads survive constant storage, indexing and runtime selection',()=>{
    const f = both(prelude+`const Values = [None,Some(9u64)]
        const Single = Some(17)
        `+entry(`let a = Values
        let b = Single
        let c = Some(n)
        let scan = a[n] orelse 6u64
        return i32(scan)+(b orelse 0)+(c orelse 1)`));
    assert.deepEqual([f(0),f(1)],[23,27]);
});

test('match and recovery nest under operators, in calls and in conditions',()=>{
    const f = both(prelude+`fn sum(x:i32,y:i32)->i32 {return x+y}
        `+entry(`let a = [match get(n){Ok(x)=>x,Err(e)=>2},n]
        if match get(n) { Ok(x)=>true,Err(e)=>false } {
            return sum(1,match checkedAdd(n,1){Some(x)=>x,None=>2})+a[0]
        }
        return 1+match get(n){Ok(x)=>x,Err(e)=>(find(n)) orelse 7}`));
    assert.deepEqual([f(0),f(1),f(5)],[8,2,12]);
});

test('inline recovery returns before the next argument and runs defers once',()=>{
    const body = `fn later()->i32 {mark(2); return 3}
        fn sum(a:i32,b:i32)->i32 {return a+b}
        fn work(n:i32)->i32 {
            defer mark(3)
            return sum(get(n) catch e {return 4},later())
        }
        `+entry('let x=work(n)\nreturn 1000*x+load32(0)');
    for (const [n,want] of [[0,4013],[5,8123]]) assert.equal(both(prelude+body)(n),want);
});

test('discards evaluate once, remain invisible and leave ordinary scan available',()=>{
    const f = both(prelude+entry(`let _=get(n)
        let _=get(n)
        _=get(n)
        let scan=load32(0)
        return scan`));
    assert.equal(f(5),111);
    rejects(entry('let _=n\nreturn _'),'discard has no value');
});

test('zero initialization checks nested element types, including constants',()=>{
    const data = 'struct Box {value:Result(i32,Low)}\n';
    rejects(data+entry('let a:[2]Box=[]\nreturn n'),'nested result');
    rejects(data+'const X:[2]Box=[]\n'+entry('return n'),'constant');
    assert.equal(both(prelude+entry('let a:[2]?i32=[]\nreturn a[0] orelse n'))(6),6);
});

test('shared array loans last through the scope and protect iteration',()=>{
    const a = 'let a=[n,n]\n';
    for (const body of ['let b:[]i32=a\na[0]=1','for x in a {a[0]=1}',
        'let b:[]i32=a\nif n==1 {let c:[]i32=a}\na[1]=2']) {
        assert.throws(()=>compile(entry(a+body+'\nreturn n')),/TW0053/);
    }
    const f = both(prelude+entry(a+`if n==1 {let b:[]i32=a}
        for x in a {let _=x}
        a[0]=9
        return a[0]`));
    assert.equal(f(1),9);
});

test('a signed literal rejects a high bit and explicit conversions preserve the mask',()=>{
    assert.throws(()=>compile(entry('return 0x80808080')),/2147483647.*u32/);
    assert.equal(both(prelude+entry('return i32(0x80808080)'))(0),0x80808080|0);
});

test('owned result, try and catch share a 1048 byte area32 frame',()=>{
    const f = both(`edition 0.9
frames 1048 area32 auto
struct B { data:[128]i32 }
export area32 fn produce(n:i32)->Result(B,i32){
 if n==0{return Err(7)}
 let b=B{data:[]}
 b.data[127]=n
 return Ok(b)
}
export area32 fn consume(n:i32)->Result(i32,i32){
 let b=try produce(n)
 return Ok(b.data[127])
}
export fn run(n:i32)->i32{
 let v=consume(n) catch e{return e}
 return v
}`);
    assert.deepEqual([f(0),f(9),f(0)],[7,9,7]);
});

test('aggregate matches and recovery feed places and both call conventions',()=>{
    for (const mode of ['fn','export area32 fn']) {
        const run = both(prelude+`struct P { x:i32 }
        const Values = [None,Some(P{x:9})]
        ${mode} first(p:P)->i32 { return p.x }
        fn maybe(n:i32)->Result(?P,Low) {
            if n==0 {return Err(Low.Broken)}
            return Ok(Some(P{x:n}))
        }
        `+entry(`let a=Values
            let r=maybe(n)
            let opt=match r {Ok(b)=>b,Err(e)=>None}
            let p=opt orelse P{x:7}
            let b=[p,p]
            b[0]=match r {Ok(v)=>P{x:4},Err(e)=>p}
            let x=first(match r {Ok(v)=>p,Err(e)=>P{x:2}})
            let y=first(a[n] orelse P{x:5})
            return 100*b[0].x+10*x+y`));
        assert.deepEqual([run(0),run(1)],[725,419]);
    }
});

test('an inline handler can report the error before returning',()=>{
    const body=`fn sum(x:i32,y:i32)->i32{return x+y}
        `+entry(`return sum(get(n) catch e {mark(2); mark(3); return load32(0)},4)`);
    assert.equal(both(prelude+body)(0),123);
    assert.equal(both(prelude+body)(5),9);
    rejects(entry('return get(n) catch e {mark(2)}'),'fallthrough');
});

test('orelse exits void functions and composes inside inferred arrays',()=>{
    const body=`fn work(n:i32) {
        let x=find(n) orelse return
        mark(x)
    }
    `+entry(`work(n)
        let a=[find(n) orelse 2,find(n) orelse 5]
        return load32(0)*10+a[1]`);
    assert.equal(both(prelude+body)(0),1115);
    assert.equal(both(prelude+body)(3),13113);
});
