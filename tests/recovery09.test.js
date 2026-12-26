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

function missing(body,name) {
    try { compile(body); return false; }
    catch { return 'this compiler has no '+name; }
}
const noCatch = missing(entry('let x = get(n) catch e { return 7 }\nreturn x'),'catch');
const noElse = missing(entry('return find(n) orelse 7'),'orelse');

test('the fixtures compile without recovery syntax',()=>{
    assert.deepEqual(runner(entry('let r = get(n)\nlet s = find(n)\nreturn load32(0)'))(0,5),[11,1111]);
});

test('catch yields the success value and runs its handler only on failure',{skip:noCatch},()=>{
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

test('the handler receives the error and can translate its type',{skip:noCatch},()=>{
    const f = runner(`fn translate(e:Low) -> High { return match e { Missing => High.Input, Broken => High.Output } }
    fn outer(n:i32) -> Result(i64,High) {
        let x = get(n) catch e { return Err(translate(e)) }
        return Ok(i64(x)<<32)
    }
    `+entry('let r = outer(n)\nreturn match r { Ok(v) => i32(v>>32), Err(e) => match e { Input => -1, Output => -2 } }'));
    assert.deepEqual(f(0,1,5),[-1,-2,5]);
});

test('continue and break leave the handler through the loop body cleanups',{skip:noCatch},()=>{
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

test('errdefer follows the outcome the handler returns',{skip:noCatch},()=>{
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

test('a failed operand leaves the assigned place unchanged',{skip:noCatch},()=>{
    const f = runner(entry(`let x = 40
        while true {
            x = get(n) catch e { break }
            return x
        }
        return x`));
    assert.deepEqual(f(0,5),[40,5]);
});

test('a handler may exit through both branches of an if',{skip:noCatch},()=>{
    // Chapter 11 never requires a return after two returning branches.
    const f = runner(entry(`let x = get(n) catch e {
        let code = match e { Missing => 1, Broken => 2 }
        if code == 1 { return 10 } else { return 20 }
    }
    return x`));
    assert.deepEqual(f(0,1,5),[10,20,5]);
});

test('a handler that can complete normally is rejected',{skip:noCatch},()=>{
    rejects(entry('let x = get(n) catch e { mark(2) }\nreturn x'),'falls through');
    rejects(entry('let x = get(n) catch e { }\nreturn x'),'empty');
    rejects(entry('let x = get(n) catch e { if n == 0 { return 1 } }\nreturn x'),'one path falls through');
    rejects(entry('let x = get(n) catch e { while n == 0 { return 1 } }\nreturn x'),'the loop may be empty');
    rejects(entry('let x = get(n) catch e { continue }\nreturn x'),'continue outside a loop');
});

test('the error name exists only in its handler and can be reused',{skip:noCatch},()=>{
    const f = runner(entry(`let x = get(n) catch e { return 1 }
        let y = get(n-2) catch e { return 2 }
        let e = 3
        return x+y+e`));
    assert.deepEqual(f(0,2,5),[1,2,11]);
    rejects(entry('let x = get(n) catch e { return 1 }\nlet y = e\nreturn x'),'escaped error');
    rejects(entry('let x = get(n) catch e { return x }\nreturn x'),'value used in its own handler');
});

test('catch applies to results only',{skip:noCatch},()=>{
    rejects(entry('let x = find(n) catch e { return 1 }\nreturn x'),'option');
    rejects(entry('let x = n catch e { return 1 }\nreturn x'),'plain value');
    rejects(entry('let x:bool = get(n) catch e { return 1 }\nreturn 0'),'success type');
});

test('handlers can propagate and nest',{skip:noCatch},()=>{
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

test('catch carries records, wide errors and void success',{skip:noCatch},()=>{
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

test('catch does not handle traps',{skip:noCatch},()=>{
    const f = runner(`fn risky(n:i32) -> Result(i32,Low) { return Ok(6/n) }
    `+entry('let x = risky(n) catch e { return -1 }\nreturn x'));
    assert.deepEqual(f(2),[3]);
    assert.throws(()=>f(0),WebAssembly.RuntimeError);
});

test('catch can end a returned expression',{skip:noCatch},()=>{
    assert.deepEqual(runner(entry('return get(n) catch e { return -1 }'))(0,5),[-1,5]);
});

test('catch can end an argument',{skip:noCatch},()=>{
    const f = runner('fn max(a:i32,b:i32)->i32 {\nif a > b { return a }\nreturn b\n}\n'+
        entry('return max(get(n) catch e { return -1 },3)'));
    assert.deepEqual(f(0,2,5),[-1,3,5]);
});

test('orelse evaluates its fallback only on absence',{skip:noElse},()=>{
    const f = runner(`fn other() -> i32 { mark(2)
        return 7 }
    `+entry('let x = find(n) orelse other()\nreturn 100*x+load32(0)'));
    assert.deepEqual(f(5),[501]);
    assert.deepEqual(runner(entry('return find(n) orelse 1+2'))(0,5),[3,5]);
    // C33: a present zero is a value, not absence.
    assert.deepEqual(runner(entry('let z:?i32 = Some(0)\nreturn z orelse 1/n'))(0),[0]);
});

test('orelse can return instead of supplying a value',{skip:noElse},()=>{
    const f = runner(`fn twice(n:i32) -> ?i32 {
        errdefer mark(4)
        let x = find(n) orelse return None
        return Some(2*x)
    }
    `+entry('let r = twice(n)\nreturn match r { Some(x) => x, None => load32(0) }'));
    assert.deepEqual(f(0),[14]);
    assert.deepEqual(f(5),[10]);
});

test('orelse applies to options with a matching payload',{skip:noElse},()=>{
    rejects(entry('return get(n) orelse 1'),'result');
    rejects(entry('return n orelse 1'),'plain value');
    rejects(entry('return find(n) orelse true'),'fallback type');
});
