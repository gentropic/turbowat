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

test('keyword-only boundaries apply to labels, defaults and receivers',()=>{
    const source = (args,params='a:i32,*,b:i32=3,c:i32') =>
        'edition 0.9\nframes area32 auto\nfn f('+params+')->i32{return a+b+c}\n'+
        'export fn run(n:i32)->i32{return f('+args+')}';
    assert.equal(run(source('1,c=38')),42);
    assert.equal(run(source('1,c=39,b=2')),42);
    assert.equal(run(source('c=39,b=2,a=1','*,a:i32,b:i32,c:i32')),42);
    assert.throws(()=>translate(source('1,3,c=38')),/named argument/);
    assert.throws(()=>translate(source('1')),/error 17/);
    for (const params of ['a:i32,*','a:i32,*,','*,a:i32,*,b:i32,c:i32'])
        assert.throws(()=>translate(source('1',params)));
    const method='edition 0.9\nframes area32 auto\nstruct P{x:i32}\n'+
        'fn P.sum(p:P,*,n:i32)->i32{return p.x+n}\n'+
        'export fn run(n:i32)->i32{let p=P{x:40};return p.sum(n=2)}';
    assert.equal(run(method),42);
    assert.throws(()=>translate(method.replace('n=2','2')),/named argument/);
    assert.throws(()=>translate(method.replace('sum(p:P,*,','sum(*,p:P,')),/named argument/);
});

test('wide memory operations check all eight bytes before a store',()=>{
    const source=program('store64(n,0x8123456789abcdefu64);return wrap32(load64(n)>>32)');
    const bytes=translate(source);
    assert.deepEqual(bytes,translate(source,512));
    const {memory,run}=new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports;
    const view=new DataView(memory.buffer);
    const last=view.byteLength-65536-8;
    for(const p of [3,last]) {
        assert.equal(run(p),0x81234567|0);
        assert.equal(view.getBigUint64(65536+p,true),0x8123456789abcdefn);
    }
    for(const p of [-1,last+1]) assert.throws(()=>run(p),WebAssembly.RuntimeError);
    assert.equal(view.getBigUint64(view.byteLength-8,true),0x8123456789abcdefn);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(translate(
        program('store64(7,-1);return wrap32(load64(7))')))).exports.run(0),-1);
});

test('stored products compose, copy, forward, select fields and destructure',()=>{
    const header='edition 0.9\nframes area32 auto\n';
    const decl=header+`fn pair(n:i32)->(u8,i64){return (2,i64(n))}
        fn forward(x:(u8,i64))->(u8,i64){return x}
        fn add(x:(u8,i64)=(2,40))->i32{return i32(x.0)+wrap32(x.1)}
        export fn run(n:i32)->i32{`;
    for(const body of [
        'let p=pair(n);let a,b=p;return i32(a)+wrap32(b)',
        'let p=pair(n);let q=((p));return add(q)',
        'let p=forward(pair(n));return add(p)',
        'let p=(2u8,i64(n));return add(p)',
        'let p=(2u8,(n,3));return i32(p.0)+p.1.0',
        'let p=[pair(n),pair(3)];return add(p[0])',
        'let p=[(2,40),(3u8,4i64)];return add(p[0])',
        'let p=[(3u8,4i64),(2,40)];return add(p[1])',
        'let p=pair(n);let q=p;p.1=3;return add(q)',
        'return add((2,40))','return add()',
    ]) assert.equal(run(decl+body+'}',40),42,body);
    for(const body of ['let p=pair(n);return p.2','let p=pair(n);return p.0u8',
                      'let p=pair(n);let a,b,c=p;return a','return add((1,2,3))',
                      'let p=[(2,n),(3u8,4i64)];return add(p[0])',
                      'let p=[(3u8,4i64),(2,n)];return add(p[1])',
                      'let p:(i32,i32)=(1,2);return add(p)'])
        assert.throws(()=>translate(decl+body+'}'),/Compiler error/,body);
});

test('product evidence survives constant arrays and both orders of a match',()=>{
    for(const flip of [true,false]) {
        const list=flip?'(2,40),(0u8,0u64)':'(0u8,0u64),(2,40)';
        const arms=flip?'A=>(2,40),B=>(0u8,0u64)':'B=>(0u8,0u64),A=>(2,40)';
        const src=`edition 0.9
            frames area32 auto
            enum E{A,B}
            const Values=[${list}]
            export fn run(n:i32)->i32{
                let p=match E.A{${arms}}
                let a=Values
                return sizeof(a)+sizeof(p)+i32(p.0)+wrap32(Values[${flip?0:1}].1)
            }`;
        assert.equal(run(src),78);
    }
});

test('comptime calls evaluate in the provider and never become Wasm functions',()=>{
    const src=`edition 0.9
        frames area32 auto
        const Default=square(16)
        comptime fn scale(n:i32,b:i32)->i32{
            const x=square(n)
            if b==0 {return x}
            return x/b
        }
        comptime fn square(n:i32)->i32{return n*n}
        fn limit(n:i32=square(16))->i32{return n}
        export fn run(n:i32)->i32{
            if n==0 {return limit()}
            if n==1 {return limit(3)}
            return Default+scale(6,0)+comptime(square(6)/6)
        }`;
    assert.equal(run(src),256);
    assert.equal(run(src,1),3);
    assert.equal(run(src,2),298);
    const source=expr=>'edition 0.9\ncomptime fn f(x:i32)->i32{if x==0{return 42}else{return 1/0}}\n'+
        'export fn run(n:i32)->i32{return '+expr+'}';
    assert.deepEqual(translate(source('f(0)')),translate(source('42')));
    assert.equal(run(source('n+f(0)'),7),49);
    for (const expr of ['f(1)','f(n)','f(true)','f()','f(1,2)','comptime(n)','comptime(1/0)'])
        assert.throws(()=>translate(source(expr)),/Compiler error/,expr);
    for (const bad of ['load32(x)','unknown(x)','f(x)','x+true'])
        assert.throws(()=>translate(source('42').replace('1/0',bad)),/Compiler error/,bad);
});

test('a match may be destructured and a constant product is an independent value',()=>{
    const decl='edition 0.9\nframes area32 auto\nenum E{A,B}\nconst Pair=(2,40)\n';
    for(const body of [
        'let a,b=Pair;return a+b',
        'let a,b=match E.A{A=>(2,40),B=>(2u8,40i64)};return i32(a)+wrap32(b)',
        'let p=Pair;let a,b=match E.A{A=>p,B=>(1,1)};return a+b',
        'let a,b=(1,1);a,b=match E.A{A=>Pair,B=>(1,1)};return a+b',
        'let a=match E.A{A=>([2,3],40),B=>([0u8,2],0i64)};return i32(a.0[0])+wrap32(a.1)',
    ]) assert.equal(run(decl+'export fn run(n:i32)->i32{'+body+'}'),42,body);
});

test('wide stores work without a load or arithmetic scratch global',()=>{
    const src=program('store64(n,0x123456780000002au64);return load32(n)');
    const {filter,backend}=require('../compiler');
    assert.equal(run(src,7),42);
    const x64=backend('x86_64',compiler);
    const wasm=translate(src);
    assert.ok(filter(x64,wasm).includes(Buffer.from('48890c06','hex')));
    const index=wasm.indexOf(Buffer.of(55,0,128,128,4));
    assert.ok(index>0);
    const malformed=Buffer.from(wasm);
    malformed[index+1]=4;
    assert.equal(WebAssembly.validate(malformed),false);
    assert.throws(()=>filter(x64,malformed),/Filter error/);
});

test('constant function binding, lazy paths and lexical scope',()=>{
    const source=expr=>'edition 0.9\n'+
        'comptime fn f(n:i32,*,scale:i32=2)->i32{const x=n*scale;'+
        'if n==0{return 42}else{if x<0{return 0}else{return x}}}\n'+
        'export fn run(n:i32)->i32{return '+expr+'}';
    for(const expr of ['f(21)','f(0)','f(scale=3,n=14)','comptime(f(21))','f(f(7),scale=3)'])
        assert.equal(run(source(expr)),42);
    for(const expr of ['f(21,2)','f(n=21,2)','f(scale=2)','f(1,n=2)','f(42,bad=1)'])
        assert.throws(()=>translate(source(expr)),/error 17/);
    assert.throws(()=>translate(source('0').replace('n*scale','n*absent')),/Compiler error/);
});

test('product projections and nested recovery retain their payload types',()=>{
    const start='edition 0.9\nframes area32 auto\nenum E{A,B}\n';
    for(const body of [
        'let p=match E.A{A=>Some((40,2)),B=>None};return match p{Some(x)=>x.0+x.1,None=>0}',
        'let a=(Some(40),2);return (a.0 orelse 0)+a.1',
        'let a=match E.A{A=>(None,2),B=>(Some(40u64),3)};return wrap32(a.0 orelse 40u64)+a.1',
        'let a=match E.A{B=>(Some(40u64),3),A=>(None,2)};return wrap32(a.0 orelse 40u64)+a.1',
    ]) assert.equal(run(start+'export fn run(n:i32)->i32{'+body+'}'),42,body);
});

test('fold dependencies respect bound names and malformed calls are diagnostics',()=>{
    for(const fn of ['f(x:i32)->i32{return x+x}', 'f(n:i32)->i32{const x=n+n;return x}']) {
        const start='edition 0.9\ncomptime fn '+fn+'\nconst x=f(21)\nexport fn run(n:i32)->i32{return ';
        assert.equal(run(start+'x}'),42);
        for(const bad of ['f','comptime','f + 1'])
            assert.throws(()=>translate(start+bad+'}'),/Compiler error 9/);
    }
});

test('match arms widen product components and contextualize array literals',()=>{
    const head='edition 0.9\nframes area32 auto\nenum E{A,B}\nconst P=(((2,40)))\n';
    for(const flip of [false,true]) {
        const arms=(a,b)=>flip?'B=>'+b+',A=>'+a:'A=>'+a+',B=>'+b;
        const src=head+'export fn run(n:i32)->i32{let copy=(((2,40)));'+
            'let p=match E.A{'+arms('(2u8,40i8)','(1u16,0i64)')+'};'+
            'let a=match E.A{'+arms('[2]','[1u16]')+'};'+
            'return sizeof(p)+sizeof(a)+i32(p.0)+wrap32(p.1)+P.0+copy.1}';
        assert.equal(run(src),98);
    }
});

test('checking a shared constant dependency does not expand its inactive call tree',()=>{
    let src='edition 0.9\ncomptime fn f0(n:i32)->i32{return 42/n}\n';
    for(let i=1;i<=40;i++) src+='comptime fn f'+i+'(n:i32)->i32{return f'+(i-1)+'(n)+f'+(i-1)+'(n)}\n';
    const use=expr=>src+'comptime fn select(n:i32)->i32{if n==1{return f0(n)}else{return '+
        expr+'}}\nexport fn run(n:i32)->i32{return select(1)}';
    assert.equal(run(use('f40(0)')),42);
    for(const bad of ['f40()', 'f40(true)', 'f40(1,2)', 'f40(bogus=1)'])
        assert.throws(()=>translate(use(bad)),/Compiler error/);
});

test('a callee parameter cannot shadow the caller while arguments are evaluated',()=>{
    const start='edition 0.9\ncomptime fn identity(n:i32)->i32{return n}\n'+
        'comptime fn runFold(n:i32)->i32{const k=n+1;return ';
    for(const [expr,answer] of [['identity(n)',7],['identity(n+n)',14],
        ['identity(k)+identity(n)',15],['identity(identity(n+1)+n)',15]])
        assert.equal(run(start+expr+'}\nexport fn run(n:i32)->i32{return runFold(7)}'),answer,expr);
});

const areaProgram = (decl,body) => 'edition 0.9\nmemory 2 2\nframes area32 auto\n'+decl+'\nexport fn run(n:i32)->i32{'+body+'}';
function rejectArea(decl,body,code) {
    for (const refill of [1,512]) assert.throws(()=>translate(areaProgram(decl,body),refill),{status:code});
}

test('comptime passes and returns records, arrays, products and wide values',()=>{
    const decl = `struct Point{x:i32,y:i32}
comptime fn point(p:Point=Point{x:2,y:40})->Point{return p}
comptime fn pair(p:Point)->(i32,i64){return (p.x,i64(p.y))}
comptime fn pack(p:(i32,i64))->[2]i32{
    const v:[2]i32=[p.0,i32(p.1)]
    return v
}
comptime fn pick(v:[2]i32,*,i:i32)->i32{return v[i+0]}
const K=pack(pair(point()))
fn use(v:[2]i32=K)->i32{return v[0]+v[1]}
fn forward()->(i32,i64){return pair(point())}`;
    for(const body of [
        'return point().x+point().y',
        'return pick(K,i=1)+K[0]',
        'let a,b=pair(point());return a+i32(b)',
        'let a,b=forward();return a+i32(b)',
        'let a=pack((2,40));return a[0]+a[1]',
        'return use(pack(pair(point())))',
        'return use()',
    ]) assert.equal(run(areaProgram(decl,body)),42,body);
    rejectArea(decl,'return pick(K,i=2)',25);
    rejectArea(decl,'return point()',24);
    rejectArea('comptime fn bad()->[2]i32{return [1]}','return 0',9);
});

test('constant matches check coverage and inactive arms without running their traps',()=>{
    const decl = `enum E{A,B(i32)}
comptime fn pick(v:E)->(i32,i32){
    return match v{A=>(1/0,0),B(x)=>(x,2)}
}
comptime fn value(v:?i32)->i32{return match v{Some(x)=>x,_=>0}}
const K=match E.B(40){A=>0,B(x)=>match E.B(2){A=>0,B(y)=>x+y}}`;
    for(const body of [
        'return K','let a,b=pick(E.B(40));return a+b',
        'return value(Some(42))','return comptime(match E.A{A=>42,B(x)=>1/0})',
    ]) assert.equal(run(areaProgram(decl,body)),42,body);
    for(const [arms,code] of [
        ['A=>42',34],['A=>42,A=>0,_=>0',33],['_=>42,A=>0',33],
        ['A=>42,B(x)=>bad',4],['A=>1/0,_=>42',4],['A=>42,B(x)=>true',24],
    ]) rejectArea(decl+'\nconst Z=match E.A{'+arms+'}','return 0',code);
});

test('literal projections preserve written effects and typed unpacking is exact',()=>{
    const decl = 'fn tick(x:i32)->i32{store32(0,load32(0)*10+x);return x}';
    assert.equal(run(areaProgram(decl,'let v=(tick(1),tick(2),tick(3)).1;return load32(0)+v')),125);
    assert.equal(run(areaProgram('','return i32((1i64,42i64,3i64).1)')),42);
    assert.equal(run(areaProgram('const K=(2,40).0','return (1,K+40).1')),42);
    assert.equal(run(areaProgram('','let a:i64,b:u64=(40,2);return i32(a)+i32(b)')),42);
    for(const body of ['return (1,2).2','return (1,2).0u8',
        'let a:i64,b:u64=(1i32,2u32);return 0','let a:i64,b:u64=f();return 0',
        'let a:i64,b:u64=(1,2);a,b=f();return 0'])
        rejectArea('fn f()->(i32,u32){return 1,2}',body,24);
});

test('prefix flush preserves code counts across the header flag at byte 800',()=>{
    // Prefix bytes begin at workspace offset 32. With a 704-byte export
    // name, the code section count lands at module offset 768.
    for(let n=700;n<=709;n++){
        const name='x'.repeat(n);
        const source='export fn '+name+'(n:i32)->i32{return n}';
        const bytes=translate(source);
        assert.deepEqual(bytes,translate(source,512));
        assert.equal(new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports[name](42),42);
    }
});

test('constant match shape evidence is independent of arm order',()=>{
    for(const [a,b,body,want] of [
        ['[0]','[1u8]','let v=V;return sizeof(v)',1],
        ['[0]','[1u64]','let v=V;return sizeof(v)',8],
        ['(0,42)','(1u8,2)','return V.1',42],
        ['Some(42)','None','return comptime(match V{Some(x)=>x,None=>0})',42],
        ['Ok(42)','Err(1)','return comptime(match V{Ok(x)=>x,Err(e)=>0})',42],
        ['[256]','[1u8]','return 0',null]
    ]) for(const arms of ['A=>'+a+',B=>'+b,'B=>'+b+',A=>'+a]){
        const decl='enum E{A,B}\nconst V=match E.A{'+arms+'}';
        if(want===null) rejectArea(decl,body,24);
        else assert.equal(run(areaProgram(decl,body)),want,arms);
    }
});

test('nested literal paths keep the chosen value and its literal range',()=>{
    for(const body of [
        'let a=(1,(40,2)).1;return a.0+a.1',
        'let a=(4,[40,2]).1;return a[0]+a[1]',
        'return (4,[40,2]).1[0]+2',
        'return (40,(2,3)).1.0+40',
        'let x:u8=(42,300).0;return i32(x)',
        'let a,b=f();return a+b'
    ]) assert.equal(run(areaProgram('fn f()->(i32,i32){return (0,(40,2)).1}',body)),42,body);
    rejectArea('','let x:u8=(300,42).0;return i32(x)',24);
    rejectArea('','return (42,18446744073709551615).0',4);
    assert.throws(()=>run(areaProgram('','return (0,1/0).0')), WebAssembly.RuntimeError);
    const decl = 'fn sum(p:(i32,i32))->i32{return p.0+p.1}';
    for(const body of [
        'return sum((1,(40,2)).1)',
        'let a,b=(1,(40,2)).1;return a+b',
        'let a,b=comptime((40,2));return a+b',
        'let v=comptime((40,2));return v.0+v.1',
        'return 2+(0,(40,2)).1.0'
    ]) assert.equal(run(areaProgram(decl,body)),42,body);
});

test('constant and runtime payload arithmetic agree across the same inputs',()=>{
    const body = '(e:E)->i32{return match e{A=>7,B(p)=>p.0*3+p.1}}';
    const decl = 'enum E{A,B((i32,i32))}\ncomptime fn calc'+body+'\nfn live'+body;
    for(const n of [-20,-1,0,1,7,250]) {
        const call='(E.B(('+n+',12)))';
        const code = areaProgram(decl+'\nconst Answer=calc'+call,
            'if live'+call+'!=Answer{return 0};return Answer');
        assert.equal(run(code),n*3+12);
    }
    let nested = '42';
    for(let i=0;i<65;i++) nested='match E.A{A=>'+nested+',B=>1/0}';
    assert.equal(run(areaProgram('enum E{A,B}\nconst Answer='+nested,'return Answer')),42);
});

test('literal and folded aggregate paths compose with surrounding operands',()=>{
    const f = 'comptime fn f()->[2]i32{return [40,2]}';
    for (const [decl,body] of [
        ['', 'return 2+(4,[40,2]).1[0]'],
        ['fn plus(n:i32)->i32{return n+2}', 'return plus((4,[40,2]).1[0])'],
        [f,'return f()[0+1]+40'], [f,'return f()[n]+2'],
        [f,'let v=f()[n];return v+2'],
        [f,'return 2+(4,comptime(f())).1[n]'],
        ['const V=[[40,2],[0,1]]','let a=V[n];return a[0]+a[1]'],
        ['comptime fn rows()->[2][2]i32{return [[40,2],[0,1]]}\n'+
         'fn plus(a:[2]i32)->i32{return a[0]+a[1]}','return plus(rows()[n+0])'],
        ['comptime fn pair()->(i32,i32){return 40,2}','let a,b=pair();return a+b'],
    ]) assert.equal(run(areaProgram(decl,body)),42,body);
    const tick='fn tick(x:i32)->i32{store32(0,load32(0)*10+x);return x}';
    assert.equal(run(areaProgram(tick,'let v=10+(tick(1),[tick(2),tick(3)]).1[tick(0)];return load32(0)+v')),1242);
    for(const n of [-1,2]) assert.throws(()=>run(areaProgram(f,'return 2+f()[n]'),n),WebAssembly.RuntimeError);
});

test('lossless stored aggregate conversions use the component types on every path',()=>{
    const {backend,filter}=require('../compiler');
    const x64=backend('x86_64',compiler);
    for(const [decl,body] of [
        ['','let a:i8=-2;let p=(a,[44u8,1u8]);let v:(i64,[2]u64)=p;return i32(v.0+i64(v.1[0]))'],
        ['','let p=(40u8,2);let v:(u32,i64)=(0,0);v=p;return i32(v.0)+i32(v.1)'],
        ['','let a=[[1,2],[40,4]];let b:[2][2]i64=a;return i32(b[0][1]+b[1][0])'],
        ['fn f(a:[2]i64)->i32{return i32(a[1])}','let v=[1,42];return f(v)'],
        ['fn f()->[2]i32{return [40,2]}\nfn g()->[2]i64{return f()}','let v=g();return i32(v[0]+v[1])'],
        ['fn f()->(i64,i64){let p=(40,2);return p}','let v=f();return i32(v.0+v.1)'],
        ['const A=[40,2]\nconst B:[2]i64=A','let c:[2]i64=A;return i32(B[0]+c[1])'],
        ['comptime fn f(a:[2]i64)->i32{return i32(a[1])}\nconst A=[0,42]','return f(A)'],
        ['','let a:?i32=Some(42);let b:?i64=a;return match b{Some(x)=>i32(x),None=>0}'],
        ['','let a:Result(i32,u8)=Err(42);let b:Result(i64,u32)=a;return match b{Ok(x)=>0,Err(e)=>i32(e)}'],
    ]) {
        const src=areaProgram(decl,body);
        assert.equal(run(src),42,body);
        assert.ok(filter(x64,translate(src)).length>0,body);
    }
    for(const body of [
        'let a=[1,2];let b:[2]u64=a','let a=[1,2];let b:[1]i64=a',
        'let a=[1,2];let b:[2]i16=a','let a=(true,1);let b:(i32,i64)=a',
        'let a:Result(i32,i32)=Ok(42);let b:Result(i64,u64)=a',
        'let p=(1,2);let a:i64,b:i64=p',
        'let v=[1,2];let a:[2]i64,b:i32=(v,0)'
    ]) rejectArea('',body+';return 0',24);
    rejectArea('struct A{x:i32}\nstruct B{x:i32}','let a=[A{x:1}];let b:[1]B=a;return 0',24);
});

test('inferred match shapes survive other aggregate elements and pattern bindings',()=>{
    const decl='struct P{x:i32}\nenum E{A,B(i32)}\nfn o(n:i32)->?i32{return Some(n+42)}\nfn mp(x:i32)->P{return P{x:x}}';
    for(const body of [
        'let a=[match o(n){Some(v)=>P{x:v},None=>P{x:7}},P{x:0}];return a[0].x',
        'let a=(match o(n){Some(v)=>mp(v),None=>mp(7)},1);return a.0.x',
        'let a=(match o(n){Some(v)=>E.B(v),None=>E.A},1);return match a.0{A=>0,B(x)=>x}',
    ]) assert.equal(run(areaProgram(decl,body)),42);
});

test('deferred calls capture now, blocks observe places on exit',()=>{
    const mark='fn mark(x:i32)->i32{store32(0,load32(0)*10+x);return x}';
    for(const [decl,body] of [
        [mark,'let x=42;defer mark(x);x=2'],
        [mark,'let x=2;defer {let _=mark(x)};x=42'],
        [mark,'defer mark(mark(4)-2)'],
        [mark,'let x=2;defer mark(x);x=4;defer mark(x);x=5'],
        ['fn mark(x:[1]u8)->i32{store32(0,i32(x[0]));return 0}','let a=[42u8];defer mark(a);a[0]=0'],
        ['struct P{x:i32}\nfn P.mark(self:P)->i32{store32(0,self.x);return 0}','let p=P{x:42};defer p.mark();p.x=0'],
        ['fn mark(x:i64)->i32{store32(0,i32(x));return 0}','let a=42i64;defer mark(a);a=0'],
    ]) assert.equal(run(areaProgram(decl+'\nfn work()->i32{'+body+';return 0}','let _=work();return load32(0)')),42,body);
});

test('dependency paths preserve order, close cycles and stream long JSON output',()=>{
    const names=Array.from({length:120},(_,i)=>'LongName'+i);
    for(const [decl,dependencies] of [
        ['const A=B\nconst B=C\nconst C=A',['A','B','C','A']],
        ['const A=B\nconst B=f(0)\ncomptime fn f(n:i32)->i32{return g(n)}\n'+
         'comptime fn g(n:i32)->i32{return 42/n}',['A','B','f','g']],
        [names.map((v,i)=>'const '+v+'='+(names[i+1]||'1/0')).join('\n'),names]
    ]) for(const block of [1,512]){
        const src=Buffer.from(areaProgram(decl,'return 0'));
        assert.throws(()=>compile(src,compiler,block,undefined,undefined,{file:'chain.tw',diagnostics:'json'}),e=>{
            assert.deepEqual(JSON.parse(e.message).dependencies,dependencies);
            return true;
        });
        if(dependencies.length<10) assert.throws(()=>translate(src,block),new RegExp(dependencies.join(' -> ')));
    }
});

test('standalone calls evaluate once and require explicit failure handling',()=>{
    const decl='struct P{x:i32}\nfn P.mark(p:P,v:i32)->i32{store32(0,p.x+v);return v}';
    assert.equal(run(areaProgram(decl,'let p=P{x:40};p.mark(2);return load32(0)')),42);
    for(const t of ['?i32','Result(i32,u8)']){
        const f='fn f()->'+t+'{return '+(t[0]==='?'?'None':'Err(1)')+'}';
        rejectArea(f,'f();return 0',42);
        rejectArea(f,'defer f();return 0',42);
    }
});
