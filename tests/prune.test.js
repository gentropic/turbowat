const test = require('node:test');
const assert = require('node:assert/strict');
const c = require('../compiler');
const {checkUnits} = require('../compiler/interface');
const area64 = require('../tools/area64');
const modules = c.build();
const emitter = c.backend('x86_64',modules);
const app = c.backend('app64',modules);
const unit = (name,source)=>c.compileUnit(name,Buffer.from(source),modules);
const WATIO = unit('WATIO',c.read('../src/libwat/stdio.tw'));
const MAIN = unit('MAIN',c.read('../examples/streams/newline.tw'));

function plan(specs) {
    const graph = checkUnits(new Map(Object.entries(specs)),{streams:true});
    return area64.makePlan(graph,specs,emitter,'elf',modules);
}

test('newline retains only stdout and needs one client frame page',()=>{
    const p = plan({WATIO,MAIN});
    assert.equal(p.readUInt32LE(0),2);
    assert.equal(p.readUInt32LE(16),1);
    assert.equal(p.readUInt32LE(24),2);
    assert.equal(p.readUInt32LE(56),1);
    assert.equal(p.readUInt32LE(64),1);
    assert.equal(p.readInt32LE(92+8),-5);
    assert.equal(p.toString('ascii',92,97),'write');
    const imports = 92+16+p.readUInt32LE(12);
    assert.equal(p.readInt32LE(imports),0);
    assert.ok(p.readInt32LE(imports+8)>0);
    const execute = require('../runtime/streams').units;
    const data = [];
    assert.equal(execute({WATIO,MAIN},[],{write(b){data.push(...b);return b.length;}}),0);
    assert.deepEqual(data,[10]);
});

test('dead units, dead recursive code and unused imports leave no layout footprint',()=>{
    const EXTRA = unit('EXTRA','memory 8 8 frames area32 auto export area32 fn unused(n:i32)->i32{return n}');
    const src = c.read('../examples/streams/newline.tw').toString().replace('export fn run',
        'import "EXTRA" "unused" fn unused(n:i32)->i32\n'+
        'fn again(n:i32)->i32{return again(unused(n))}\nexport fn run');
    assert.deepEqual(plan({EXTRA,WATIO,MAIN:unit('MAIN',src)}),plan({WATIO,MAIN}));
});

test('GCO retries without changing code, records calls and rejects broken metadata',()=>{
    const object = c.filter(emitter,WATIO.wasm,'-gc',128);
    const plain = c.filter(emitter,WATIO.wasm,'-c');
    assert.deepEqual(object.offsets,plain.offsets);
    assert.deepEqual(object.code.subarray(0,plain.code.length),plain.code);
    assert.equal(object.code.readUInt32LE(object.code.length-4),plain.code.length);
    // Two tiny no-import objects suffice to exercise trailer validation.
    const simple = unit('MAIN','export fn run(n:i32)->i32{return n}');
    const code = c.filter(emitter,simple.wasm,'-gc').code;
    const header = Buffer.alloc(92);
    header.writeUInt32LE(2);
    header.writeUInt32LE(5,8);
    for (const off of [12,52]) header.writeUInt32LE(code.length,off);
    const input = Buffer.concat([header,code,code]);
    assert.equal(c.filter(app,input).readUInt32LE(0),1);
    for (const off of [4,8,28,48]) {
        const bad = Buffer.from(input);
        bad.writeInt32LE(-1,bad.length-off);
        assert.throws(()=>c.filter(app,bad),/Filter error 1 /);
    }
});

test('numeric plans omit memory only for frameless code with no reachable access',()=>{
    const client = unit('MAIN','import "LIB" "f" fn f(n:i32)->i32 export fn run(n:i32)->i32{return f(n)}');
    for (const [expr,pages] of [['n+1',0],['load8(n)',8],['memsize()',8],['memgrow(n)',8]]) {
        const LIB = unit('LIB','memory 1 8 fn dead(n:i32)->i32{return load8(n)} '+
            'fn helper(n:i32)->i32{return '+expr+'} export fn f(n:i32)->i32{return helper(n)}');
        const p = plan({LIB,MAIN:client});
        assert.equal(p.readUInt32LE(8),1);
        assert.equal(p.readUInt32LE(24),pages,expr);
        assert.equal(p.readUInt32LE(64),0);
    }
});

const prune = require('../compiler/prune');
test('pruned Wasm runs on an actual stdout-only host, independently of WATIO cache',()=>{
    const live = prune({WATIO,MAIN},{streams:true});
    const library = live.get('WATIO');
    const mod = new WebAssembly.Module(library.wasm);
    assert.deepEqual(WebAssembly.Module.imports(mod),[{module:'platform',name:'write',kind:'function'}]);
    assert.deepEqual(WATIO.interface.imports.map(e=>e.fn).sort(),
        ['arg','close','create','error','more','open','putFile','read','readFile','write']);
    const output = [];
    const client = require('../compiler/link').link(Object.fromEntries(live),(name,memory)=>{
        assert.equal(name,'write');
        return (result,input)=>{
            const view = new DataView(memory().buffer);
            const offset = view.getUint32(input,true);
            assert.equal(view.getUint32(input+4,true),1);
            output.push(view.getUint8(65536+offset));
            view.setInt32(result,1,true);
            return 0;
        };
    });
    assert.equal(client.MAIN.run(0),0);
    assert.deepEqual(output,[10]);
    assert.deepEqual(prune(live,{streams:true}),live);
});

test('pruned Wasm reindexes calls past 127 and checks dead imports',()=>{
    const dead=Array.from({length:130},(_,i)=>'fn unused'+i+'(n:i32)->i32{return n}').join('\n');
    const src=dead+' fn add(n:i32)->i32{return n+16} export fn run(n:i32)->i32{return add(n)}';
    const app=unit('MAIN',src);
    const reduced=prune({MAIN:app}).get('MAIN');
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(reduced.wasm)).exports.run(26),42);
    assert.ok(reduced.wasm.length<app.wasm.length/5);
    const bad=unit('MAIN','import "MISSING" "f" fn f()->i32 '+src);
    assert.throws(()=>prune({MAIN:bad}),/missing provider/);
});

function dosLayout(source) {
    const live = require('../compiler/prune')({MAIN:unit('MAIN',source)},{streams:true});
    return require('../compiler/footprint')(checkUnits(live,{streams:true}),live);
}

test('DOS backing includes word tails, independent pages and every caller',()=>{
    const layout = body=>dosLayout('memory 2 2 export fn run(n:i32)->i32 { '+body+' }');
    assert.deepEqual(layout('return load32(13)'),[32,16]);
    assert.deepEqual(layout('return load32(65536+29)'),[16,48]);
    assert.deepEqual(layout('return load32(65535)'),[65536,16]);
    assert.deepEqual(layout('return load32(n)'),[65536,65536]);
    assert.deepEqual(layout('let p=0 if n { p=512 } return load8(p)'),[65536,65536]);
    assert.deepEqual(layout('let p=0 while p<n { p=p+1 } return load8(p)'),[65536,65536]);
    const helper = 'memory 1 1 fn at(p:i32)->i32 { return load8(p) } ';
    assert.deepEqual(dosLayout(helper+'export fn run(n:i32)->i32{return at(32)}'),[48]);
    assert.deepEqual(dosLayout(helper+'export fn run(n:i32)->i32{return at(32)+at(n)}'),[65536]);
});

test('DOS services include path terminators and unknown buffer lengths',()=>{
    const source = 'frames area32 auto import "platform" "open" fn file(p:i32,n:i32)->i32 ';
    const layout = n=>dosLayout(source+'export fn run(n:i32)->i32 { return file(1,'+n+') }');
    assert.deepEqual(layout('15'),[16,32]);
    assert.deepEqual(layout('n'),[16,65536]);
});

test('DOS packed directory rejects truncated and invalid paragraph counts',()=>{
    const tool = c.backend('streams86',modules);
    const directory = table=>c.filter(tool,table,{parameter:0x800101});
    for (const table of [Buffer.alloc(3),Buffer.alloc(4),Buffer.of(1,16,0,0),Buffer.alloc(4,255)])
        assert.throws(()=>directory(table));
    assert.ok(directory(Buffer.of(1,0,0,0)).length);
});

test('DOS loop bounds apply only to unsigned fallthrough before reassignment',()=>{
    const loop = (condition,access,after='0')=>dosLayout(
        'memory 1 1 export fn run(n:i32)->i32 { let i=0 while '+condition+
        ' { '+access+' i=i+1 } return '+after+' }');
    assert.deepEqual(loop('u32(i)<17','store8(i,0)'),[32]);
    assert.deepEqual(loop('u32(i)<17','store8(8+i*4,0)'),[80]);
    assert.deepEqual(loop('i<17','store8(i,0)'),[65536]);
    assert.deepEqual(loop('u32(i)<17','i=n store8(i,0)'),[65536]);
    assert.deepEqual(loop('u32(i)<17','store8(i,0)','load8(i)'),[65536]);
    assert.deepEqual(loop('u32(i)<u32(-1)','store8(i,0)'),[65536]);
});

test('DOS combines caller bounds without treating maxima as constants',()=>{
    const layout = expr=>dosLayout('memory 2 2 fn f(p:i32)->i32 { return load32('+expr+') } '+
        'export fn run(n:i32)->i32 { return f(0)+f(65536) }');
    assert.deepEqual(layout('p'),[65536,16]);
    assert.deepEqual(layout('p+16'),[65536,32]);
    assert.deepEqual(layout('p*65536'),[65536,65536]);
    assert.deepEqual(layout('p+0xffff0000'),[65536,65536]);
});

test('DOS preserves only invariant loop limits and genuine frame returns',()=>{
    const scan = update=>dosLayout('memory 1 1 fn visitBytes(cap:i32,n:i32)->i32 {'+
        'let i=0 let limit=cap while u32(i)<u32(limit) { store8(i,0) '+update+
        ' i=i+1 } return 0 } export fn run(n:i32)->i32{return visitBytes(16,n)+visitBytes(33,n)}');
    assert.deepEqual(scan(''),[48]);
    assert.deepEqual(scan('limit=n'),[65536]);
    const returned = body=>dosLayout('memory 1 1 fn addr(p:i32,n:i32)->i32 {'+
        body+' return 0+p } export fn run(n:i32)->i32{return load8(addr(32,n))}');
    assert.deepEqual(returned(''),[48]);
    assert.deepEqual(returned('if n {return n}'),[65536]);
});
