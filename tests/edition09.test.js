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

test('x86-64 does not read an absent control frame at the memory boundary',()=>{
    const emitter = require('../compiler').backend('x86_64',compiler);
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(emitter)).exports;
    const bytes = translate('edition 0.9\nexport fn run(n:i32)->i32{return n}');
    const room = memory.buffer.byteLength;
    const src = 4096, out = src+bytes.length;
    // One function record takes the final eight bytes of the last page.
    new Uint32Array(memory.buffer,0,3).set([src,out,room-out-8]);
    new Uint8Array(memory.buffer,src,bytes.length).set(bytes);
    assert.ok(run(bytes.length)>0);
    assert.equal(new DataView(memory.buffer).getUint32(172,true),room);
    assert.equal(memory.buffer.byteLength,room);
});

test('0.9 orders type and constant dependencies on demand',()=>{
    const declarations = [
        'const Answer=Origin.inner.values[1]',
        'const Origin:Outer=Outer{inner:Inner{values:[1,Later]}}',
        'struct Outer{inner:Inner}',
        'struct Inner{values:[Size]i32}',
        'const Later=40+Size',
        'const Size=2',
    ];
    const main = xs=>'edition 0.9\n'+xs.join('\n')+'\nexport fn run(n:i32)->i32{return Answer}';
    assert.equal(run(main(declarations)),42);
    assert.equal(run(main(declarations.reverse())),42);
    const chain=Array.from({length:600},(_,i)=>'const V'+i+'=V'+(i+1)+'+1');
    assert.equal(run(main(['const Answer=V0',...chain,'const V600=0'])),600);
    for (const cycle of ['const Answer=B\nconst B=Answer','struct Node{child:Node}',
                         'struct X{y:Y}\nstruct Y{x:X}','const N=sizeof(Box)\nstruct Box{v:[N]i32}']) {
        assert.throws(()=>translate(main([cycle])),/error 50.*cyclic/);
    }
    assert.throws(()=>translate('const Answer=B\nconst B=42\nexport fn run(n:i32)->i32{return Answer}'));
});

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
    ['i32(false && bool(2))',0],['i32(true || div_u(1,0)==0)',1],
    ['u8(300)',44],['i8(255)',-1],['i16(65535)',-1],['u16(200u8+100)',44],
    ['i32(4294967295u64)',-1],['u8(0x10000002cu64)',44],['i32(bool(1u64))',1],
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

test('a wide destination cannot widen an intermediate product',()=>{
    for (const [expr,positive] of [['50000*50000',0],['i64(50000)*50000',1]]) {
        const body = 'return i32(x>0)';
        assert.equal(run(program('let x:i64='+expr+'; '+body)),positive);
        assert.equal(run(program(body).replace('frames auto','frames auto\nconst x:i64='+expr)),positive);
    }
});

test('modular arithmetic at every width agrees with an independent BigInt calculation',()=>{
    for (const width of [8,16,32,64]) for (const sign of ['i','u']) {
        const type = sign+width;
        const normalize = x => sign==='u' ? BigInt.asUintN(width,x) : BigInt.asIntN(width,x);
        const product = type+'(n)*'+type+'(n)+100';
        for (const shift of width===64 ? [0,32] : [0]) {
            const expr = shift ? '('+product+') >>> 32' : product;
            const bytes = translate(program('return i32('+expr+')'));
            const {run} = new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports;
            for (const n of [-2147483648,-65535,-129,-1,0,1,127,255,65535,2147483647]) {
                const x = normalize(BigInt(n));
                const expected = normalize(x*x+100n) >> BigInt(shift);
                assert.equal(run(n),Number(BigInt.asIntN(32,expected)),type+' at '+n+' >> '+shift);
            }
        }
    }
});

test('implicit assignments require range containment at bindings and calls',()=>{
    for (const s of ['let x:u8=300','let x:u8=n','let x:u8=0; x=300',
                     'let x:u8=200; x+=300u16','let x:u8=1i8']) {
        assert.throws(()=>translate(program(s+'; return x')),/error 24/);
    }
    assert.equal(run(program('let x:u8=200; x+=100; return x')),44);
    assert.equal(run(program('let x:u8=u8(n); return x'),300),44);
    assert.throws(()=>run(program('return i32(bool(0x100000000u64))')),WebAssembly.RuntimeError);
    const call = x=>'edition 0.9\nfn f(x:u8)->i32{return x}\nexport fn run(n:i32)->i32{return f('+x+')}';
    assert.throws(()=>translate(call('n')),/argument x expected u8/);
    assert.equal(run(call('u8(n)'),300),44);
});

test('direct conversions preserve exact magnitude and sign through both evaluators',()=>{
    for (const [expr,expected] of [
        ['i32(u64(18446744073709551615) >>> 32)',-1],
        ['i32(i64(-9223372036854775808) >>> 32)',-2147483648],
        ['i32(u32(4294967295))',-1],
        ['i32(u8(18446744073709551614))',254],
        ['i32(u64(18446744073709551616))',null],
        ['i32(u64(4294967296+1))',null],
    ]) {
        for (const text of [program('return '+expr),
             'edition 0.9\nconst X='+expr+'\nexport fn run(n:i32)->i32{return X}']) {
            if (expected===null) assert.throws(()=>translate(text),/error 4 /);
            else assert.equal(run(text),expected);
        }
    }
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

test('0.9 validates source even in comments before the header and after the last body',()=>{
    for (const bytes of [[255],[192,128],[237,160,128],[244,144,128,128],[226,130]]) {
        const comment = Buffer.from([47,47,...bytes]);
        const src = Buffer.from(program('return 1'));
        for (const block of [1,512]) for (const parts of [[comment,Buffer.from('\r\n'),src],[src,comment]])
            assert.throws(()=>translate(Buffer.concat(parts),block),/Compiler error 43 /);
    }
});

test('void shorthand keeps CRLF source offsets and gives the unknown-name diagnostic',()=>{
    const s = 'edition 0.9\r\nfn f() {\r\nlet x = q }';
    assert.throws(()=>compile(Buffer.from(s),compiler,1,undefined,undefined,
        {file:'void.tw',diagnostics:'json'}),e=>{
        const d = JSON.parse(e.message);
        assert.deepEqual([d.code,d.line,d.column,d.offset,d.length],['TW0003',3,9,s.indexOf('q'),1]);
        return true;
    });
    assert.equal(run('edition 0.9\nfn noop() {}\nexport fn run(n:i32)->i32{noop()\nreturn n}',7),7);
});

test('data and functions can alternate without changing name or cycle checks',()=>{
    const src = 'edition 0.9\nexport fn run(n:i32)->i32{return get(P{x:Answer})}\n'+
        'const Answer=Base+ // not a terminator\n 2\nfn get(p:P)->i32{return p.x}\nstruct P{x:i32}\nconst Base=40';
    assert.equal(run(src),42);
    assert.throws(()=>translate(src.replace('Base=40','Base=Answer')),/Compiler error 50 /);
    assert.throws(()=>translate(src.replace('get(p:P)','P.x(p:P)')),/duplicate name x/);
});

test('a range keeps both dots next to an unsuffixed integer',()=>{
    assert.equal(run(program('let sum=0\nfor i in 0..3 {sum+=i}\nreturn sum')),3);
});

test('area signatures include padding, all arguments and the result before publication',()=>{
    const source = args=>'edition 0.9\nframes area32 auto\nimport "U" "work" fn work('+args+
        ')->i32\nexport fn run(n:i32)->i32{return n}';
    for (const args of ['a:[2147483647]u8','a:[1073741824]u8,b:[1073741824]u8',
                        'a:[2147483644]u8','a:[2147483641]u8'])
        assert.throws(()=>translate(source(args)),/Compiler error 27 /);
    assert.ok(WebAssembly.validate(translate(source('a:[2147483640]u8'))));
});

test('successive matches reuse a payload spelling without exposing it outside the arm',()=>{
    for (const subject of ['s','E.A','E.B(n)']) {
        const src = 'edition 0.9\nframes area32 auto\nenum E{A,B(i32)}\n'+
            'export fn run(n:i32)->i32{let s=E.B(n)\n'+
            ['a','b','c'].map(k=>'let '+k+'=match '+subject+' {A=>0,B(x)=>x}\n').join('');
        assert.equal(run(src+'return a+b+c}',7),subject==='E.A'?0:21);
        assert.throws(()=>translate(src+'return x}'),/unknown name x/);
    }
});
