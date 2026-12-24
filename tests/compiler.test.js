const test = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {mkdtempSync,readFileSync,rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const path = require('node:path');
const {read,build,compile,units,backend,filter} = require('../compiler');
const reference = require('./checkpoint.json');
const modules = build();
const source = name=>read('../examples/'+name+'.tw');

function checkpoint(file,bytes) {
    assert.equal(createHash('sha256').update(bytes).digest('hex'),reference[file],file);
}

test('seed reproduces itself and agrees with the current compiler',()=>{
    const seed = read('../bootstrap/module.wasm');
    const text = read('../bootstrap/module.tw');
    assert.deepEqual(filter(seed,text),seed);
    assert.deepEqual(compile(text,modules),seed);
    assert.deepEqual(backend('decode',modules),read('../bootstrap/decode.wasm'));
});

for (const [id,file] of Object.entries(units)) {
    test('rebuild '+file,()=>{
        checkpoint(id+'.WAS',modules[id]);
        assert.deepEqual(compile(read('frontend/'+file+'.tw'),modules,1),modules[id]);
    });
}
for (const name of ['i8086','dos','x86_64','near'])
    test('rebuild '+name,()=>checkpoint(name+'.wasm',backend(name,modules)));

test('input chunk boundaries preserve code',()=>{
    for (const name of ['points','rectangle','sum','slice','views','point']) {
        const input = source(name);
        const wasm = compile(input,modules);
        for (const block of [1,2,17,176,8192]) assert.deepEqual(compile(input,modules,block),wasm);
    }
});

test('field names are scoped to the owner and inferred copies are independent',()=>{
    const text = Buffer.from('struct A { x:i32 } struct B { x:A } '+
        'export fn run(n:i32) -> i32 { let a = A { x:n } let b:B = B { x:a } '+
        'let c = b.x c.x = n+3 return b.x.x+c.x }');
    const wasm = compile(text,modules,1);
    checkpoint('NESTED.WAS',wasm);
    const {run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
    assert.equal(run(7),17);
});

test('record arguments preserve source types even with identical Wasm signatures',()=>{
    const pre = 'struct A { x:i32 } struct B { x:i32 } '+
        'fn f(a:A)->i32 { return a.x } fn g(n:i32)->i32 { return n } '+
        'export fn run(n:i32)->i32 { let a=A { x:n } let b=B { x:n } return ';
    for (const block of [1,64]) {
        const run = expr=>compile(Buffer.from(pre+expr+' }'),modules,block);
        for (const expr of ['f(b)','f(n)','g(a)','f(B { x:n })','f(a+1)','f(A { y:n })'])
            assert.throws(()=>run(expr),{status:24},expr);
        const code = run('f(A { x:g(f((a))) })+g(n)');
        assert.equal(new WebAssembly.Instance(new WebAssembly.Module(code)).exports.run(7),14);
    }
});

test('wide records and deeply nested record arguments use growable storage',()=>{
    const fields = Array.from({length:130},(_,i)=>'x'+i);
    const decl = fields.map(x=>x+':i32').join(',');
    const init = fields.map(x=>x+':n').join(',');
    const text = 'struct R { '+decl+' } fn f(r:R,n:i32)->i32 { return r.x129+n } '+
        'export fn run(n:i32)->i32 { let r=R { '+init+' } return '+
        'f(r,'.repeat(100)+'n'+')'.repeat(100)+' }';
    const code = compile(Buffer.from(text),modules,1);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(code)).exports.run(1),101);
});

test('type diagnostics preserve the error and byte position across refills',()=>{
    const cases = [
        ['struct P { x:i32,x:i32 }',10,17],
        ['struct P { x:i32 } struct P { y:i32 }',10,26],
        ['struct A { x:i32 } struct B { x:i32 } export fn run(n:i32) -> i32 { let a:A = B { x:n } return a.x }',24,79],
        ['export fn run(n:i32) -> i32 { let x:Missing = n return n }',9,44],
        ['export fn run(n:i32) -> i32 { view v = [0,n] return v }',24,53]
    ];
    for (const [text,status,pos] of cases) {
        for (const block of [1,64,176]) {
            assert.throws(()=>compile(Buffer.from(text),modules,block),
                {status,message:'Compiler error '+status+' at byte '+pos});
        }
    }
});

test('checked array access and DOS code',()=>{
    const wasm = compile(source('points'),modules);
    checkpoint('POINT.WAS',wasm);
    checkpoint('POINT.BIN',filter(backend('dos',modules),wasm,'-Oz'));
    const {run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
    assert.equal(run(0),129);
    assert.throws(()=>run(4),WebAssembly.RuntimeError);
});

test('wide function indices',()=>{
    const functions = Array.from({length:252},(_,i)=>'fn f'+i+'() -> i32 { return '+i+' }\n').join('');
    const wasm = compile(Buffer.from(functions+'export fn run(n:i32) -> i32 { return f251()+n }'),modules);
    checkpoint('WIDE.BIN',filter(backend('i8086',modules),wasm,'-Oz'));
});

test('streamed import names preserve signatures and exported code',()=>{
    const imports = {};
    let text = '';
    for (let i=0;i<5;i++) {
        const name = String.fromCharCode(65+i).repeat(127);
        const field = 'f'.repeat(127);
        imports[name] = {[field]:(x=0)=>x+i};
        text += 'import "'+name+'" "'+field+'" fn f'+i+'('+(i%2?'':'x:i32')+') -> i32\n';
    }
    text += 'export fn run(n:i32) -> i32 { return f4(f2(f0(n)))+f1()+f3() }';
    const input = Buffer.from(text);
    const wasm = compile(input,modules,1);
    assert.deepEqual(compile(input,modules,176),wasm);
    const {run} = new WebAssembly.Instance(new WebAssembly.Module(wasm),imports).exports;
    assert.equal(run(32),42);
});

test('source spans survive tiny refills, long shared prefixes and collisions',()=>{
    const stem = 'letter'.repeat(200);
    const code = Buffer.from('fn '+stem+'A(x:i32)->i32{return x+1} '+
        'fn '+stem+'B(x:i32)->i32{return x+2} '+
        'export fn run(n:i32)->i32 { let '+stem+'=n return '+stem+'A('+stem+'B('+stem+')) }');
    const binary = compile(code,modules,1);
    assert.deepEqual(compile(code,modules,8192),binary);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(binary)).exports.run(39),42);
    const pair = 'import "'+stem+'" "'+stem+'" fn ';
    assert.throws(()=>compile(Buffer.from(pair+'a()->i32 '+pair+'b()->i32'),modules,1),{status:23});
});

test('aggregate sizes do not determine the Wasm local count',()=>{
    function firstLocals(wasm) {
        let p=8;
        function uint() {
            let n=0, shift=0, b;
            do {
                b=wasm.readUInt8(p++);
                n+=(b&127)*2**shift;
                shift+=7;
            } while (b&128);
            return n;
        }
        while (wasm.readUInt8(p++)!==10) {
            const length=uint();
            p+=length;
        }
        uint(); // code section length
        assert.equal(uint(),1);
        uint(); // function body length
        assert.equal(uint(),1);
        return uint();
    }
    for (const count of [4,100,900]) {
        const text=source('polygons').toString().replace('[100]','['+count+']');
        const wasm=compile(Buffer.from(text),modules,1);
        assert.equal(firstLocals(wasm),6);
        assert.equal(new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run(7),47);
    }
    const fields=Array.from({length:256},(_,i)=>'x'+i);
    const text='frames struct W { '+fields.map(x=>x+':i32').join(',')+' } '+
        'export fn run(n:i32)->i32 { let w=W { '+fields.map(x=>x+':n').join(',')+
        ' } let copy=w copy.x255=1 return w.x255+copy.x255 }';
    const wasm=compile(Buffer.from(text),modules,1);
    assert.equal(firstLocals(wasm),6);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run(41),42);
});

test('nested dimensions and literal cursors survive one-byte refills',()=>{
    const depth=80;
    const text='export fn run(n:i32)->i32 { let a:'+'[1]'.repeat(depth)+'i32='+
        '['.repeat(depth)+'n'+']'.repeat(depth)+' return a'+'[0]'.repeat(depth)+' }';
    const wasm=compile(Buffer.from(text),modules,1);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run(42),42);
});

test('array identity and lengths survive wide type IDs and large counts',()=>{
    const src = Array.from({length:150},(_,i)=>'struct P'+i+' { x:i32 } ').join('')+
        'export fn run(n:i32)->i32 { let a:[2]P149=[] let b=a let count=b.len return count+n }';
    const code = compile(Buffer.from(src),modules);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(code)).exports.run(40),42);
    assert.throws(()=>compile(Buffer.from(src.replace('let b=a','let b:[2]P21=a')),modules),{status:24});
    compile(Buffer.from('memory 65536 export fn run(n:i32)->i32 { let a:[67108864]i32=[] return a.len }'),modules);
});

test('resident filter packaging',t=>{
    const dir = mkdtempSync(path.join(tmpdir(),'turbowat-'));
    t.after(()=>rmSync(dir,{recursive:true,force:true}));
    const cli = (...args)=>execFileSync(process.execPath,[path.resolve(__dirname,'../tw.js'),...args],{cwd:dir});
    const upper = path.resolve(__dirname,'../examples/upper.tw');
    for (const [target,magic] of [['dos','MZ'],['linux','\x7fELF']]) {
        cli('filter',target,upper,'-o',target);
        assert.equal(readFileSync(path.join(dir,target)).toString('ascii',0,magic.length),magic);
    }
    if (process.platform==='linux' && process.arch==='x64')
        assert.deepEqual(execFileSync(path.join(dir,'linux'),{input:'aZ\0b'}),Buffer.from('AZ\0B'));
});

test('frame exhaustion traps before the raw page, then the instance can run again',()=>{
    const src = Buffer.from('frames fn f(n:i32) -> i32 { let r=0 if n { '+
        'let a:[512]i32=[f(n-1)'+',1'.repeat(511)+'] r=a[0]+1 } return r } '+
        'export fn run(n:i32) -> i32 { return f(n) }');
    const code = compile(src,modules,1);
    const mod = new WebAssembly.Module(code);
    const {run,memory} = new WebAssembly.Instance(mod).exports;
    const other = new WebAssembly.Instance(mod).exports;
    const raw = new Uint8Array(memory.buffer,65536);
    raw.fill(0xa5);
    assert.equal(run(32),32);
    assert.throws(()=>run(33),/unreachable/);
    assert.equal(run(32),32);
    assert.ok(raw.every(x=>x===0xa5));
    assert.equal(other.run(1),1);
    assert.equal(new DataView(memory.buffer).getInt32(0,true),31);
});

test('frames is contextual and private frame bases do not change the public ABI',()=>{
    const legacy = Buffer.from('export fn run(frames:i32) -> i32 { return frames }');
    const old = new WebAssembly.Module(compile(legacy,modules));
    assert.equal(new WebAssembly.Instance(old).exports.run(12),12);
    const wasm = compile(source('frames'),modules,1);
    const {run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
    assert.equal(run.length,1);
    assert.equal(run(5),29);
});

test('full name hash collisions survive refills, scope reuse and owner changes',()=>{
    const names = Array.from({length:128},(_,i)=>'prefix'.repeat(10)+
        i.toString(2).padStart(7,'0').replaceAll('0','Ab').replaceAll('1','BA'));
    const fields = names.map(n=>n+':i32').join(',');
    const init = names.map((n,i)=>n+':'+i).join(',');
    const locals = names.map((n,i)=>'let '+n+'='+i).join(' ');
    const program = 'struct R {'+fields+'} struct S {'+fields+'} '+
        'export fn run(n:i32)->i32 { if n { '+locals+' n='+names[127]+' } '+
        locals+' let a=R {'+init+'} let b=S {'+init+'} return n+'+
        names[65]+'+a.'+names[97]+'+b.'+names[125]+' }';
    const bytes = compile(Buffer.from(program),modules,1);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports.run(1),414);
    assert.throws(()=>compile(Buffer.from(program.replace('let a=','let '+names[99]+'=1 let a=')),modules),
        {status:10});
});
