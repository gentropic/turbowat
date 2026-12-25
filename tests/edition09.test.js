const test = require('node:test');
const assert = require('node:assert/strict');
const {build,compile,read} = require('../compiler');
const compiler = build();
const translate = (s,block=1) => compile(Buffer.from(s),compiler,block);
const program = body => 'edition 0.9\nframes auto\nexport fn run(n:i32)->i32 {\n'+body+'\n}';
function run(s,n=0) {
    const bytes = translate(s);
    assert.deepEqual(bytes,translate(s,512));
    return new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports.run(n);
}

test('edition selection has no legacy retry',()=>{
    const legacy = 'export fn run(n:i32)->i32 {let x=n return x}';
    assert.deepEqual(translate(legacy),translate('edition 0.8\n'+legacy));
    assert.throws(()=>translate('edition 0.9\n'+legacy),/error 45/);
    assert.throws(()=>translate('edition 1.0\n'+legacy),/error 44/);
    assert.equal(run(program('let private=3; let namespace=4; return private+namespace')),7);
});

test('separators respect nesting, comments and incomplete expressions',()=>{
    const src = program('if true {}\nelse {}\nlet x=2 *\n3 // comment\nreturn (x\n+4);')+'// EOF';
    for (const newline of ['\n','\r','\r\n']) assert.equal(run(src.replaceAll('\n',newline)),10);
    assert.equal(run('\ufeff'+src),10);
    for (const s of ['return true','let t:bool=1; return i32(t)','return\n3','let x=2\n*3\nreturn x','let x=2;;return x',
                     'if true {};else {}\nreturn 3','return n.*']) {
        assert.throws(()=>translate(program(s)),/Compiler error/);
    }
});

test('diagnostics retain the original byte range and edition',()=>{
    const s = program('let x=2 return x').replaceAll('\n','\r\n');
    assert.throws(()=>compile(Buffer.from(s),compiler,1,undefined,undefined,
        {file:'sample.tw',diagnostics:'json'}),e=>{
        const d = JSON.parse(e.message);
        assert.deepEqual([d.code,d.edition,d.line,d.offset,d.length],
            ['TW0045','0.9',4,s.indexOf('return'),6]);
        return true;
    });
});

test('headers allow later calls, mutual recursion and parameter labels',()=>{
    const src = read('../examples/edition09.tw');
    for (const n of [0,1,2,3]) assert.equal(run(src,n),n===2?2:88);
    const names = Array.from({length:300},(_,i)=>'fn f'+i+'(k:i32)->i32 {return k+'+i+'}');
    assert.equal(run('edition 0.9\nexport fn run(\nn:i32\n)->i32 {return f299(k=2)+f299(k=3)}\n'+names.join('\n')),603);
    const b1 = 'fn div_u(a:i32,b:i32)->i32 {return 8}\nfn f(x:i32=div_u(6,2))->i32 {return x}\n'+
        'export fn run(n:i32)->i32 {return f()*10+div_u(6,2)}';
    assert.equal(run(b1),38);
    assert.throws(()=>translate('edition 0.9\n'+b1),/duplicate name div_u/);
});

test('byte strings and text validate decoded bytes across refills',()=>{
    for (const s of ['"é"','"\\xc3\\xa9"','b"\\xff\\x00"']) {
        assert.equal(run(program('let s='+s+'; return s.len')),2);
    }
    for (const s of ['"\\xff"','"\\xc0\\x80"','"\\xed\\xa0\\x80"','"\\xf4\\x90\\x80\\x80"','"\\xc3"']) {
        assert.throws(()=>translate(program('let s='+s+'; return s.len')),/UTF-8/);
    }
});

const expressions = [
    ['-1i8>>>1',127],['-1i16>>>1',32767],['1u8<<8i64',1],['-1i8>>1',-1],
    ['0b1010_1111',175],['0x7f_ff',32767],['1_234i16',1234],
    ['200u8+100',44],['100+200u8',44],['200u8+300u16',500],
    ['-128i8-1',127],['1i8+255u8',256],['~255u8',0],['1u8<<8',1],
    ['i32(true || 1/0==2)',1],['i32(false && 1/0==2)',0],
    ['i32(false || false && true)',0],['i32(true ^ false)',1],
    ['wrap32(1u32+1i32)',2],['i32(3i64>2)',1],
];
for (const [expr,value] of expressions) test('constant and runtime '+expr,()=>{
    assert.equal(run(program('return '+expr)),value);
    assert.equal(run(program('return K').replace('frames auto','frames auto\nconst K='+expr)),value);
});

test('bad tokens, invalid domains and eager traps',()=>{
    for (const s of ['4294967295i8','128i8','256u8','0b2','0b_1','1__0','1_','0x','1u80',
                     '1+true','200u8+300','1u64+1i64','!2']) {
        assert.throws(()=>translate(program('return '+s)),/Compiler error/);
    }
    assert.throws(()=>translate(program('if n {return 1}\nreturn 0')),/boolean condition/);
    for (const expr of ['-128i8/-1','i32(false & (1/n==0))','i32(true | (1/n==0))']) {
        assert.throws(()=>run(program('return '+expr)),WebAssembly.RuntimeError);
    }
});
