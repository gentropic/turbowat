const test = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {execFileSync,spawnSync} = require('node:child_process');
const {mkdtempSync,readFileSync,rmSync,writeFileSync} = require('node:fs');
const {tmpdir} = require('node:os');
const path = require('node:path');
const {read,build,compile,units,backend,filter} = require('../compiler');
const reference = require('./checkpoint.json');
const modules = build();
const source = name=>read('../examples/'+name+'.tw');

test('CLI emits one JSON diagnostic for usage, I/O, link and source failures',()=>{
    const dir = mkdtempSync(path.join(tmpdir(),'tw cli '));
    const source = path.join(dir,'caller test.tw');
    const out = path.join(dir,'absent','output');
    const run = (...args)=>spawnSync(process.execPath,[path.resolve(__dirname,'../tw.js'),...args],{encoding:'utf8'});
    function check(status,...args) {
        const result = run('--diagnostics=json',...args);
        assert.equal(result.status,status,result.stderr);
        assert.equal(result.stdout,'');
        assert.equal(result.stderr.trimEnd().split('\n').length,1);
        const err = JSON.parse(result.stderr);
        assert.equal(err.severity,'error');
        assert.ok(err.message);
        if (status>=64) assert.equal(err.code,'TW00'+status);
        return err;
    }
    try {
        check(64);
        assert.equal(check(66,'check',source).file,source);
        assert.equal(run('check',source).status,1);
        writeFileSync(source,'export fn run(n:i32)->i32{return n}');
        assert.equal(check(74,'compile',source,'-o',out).file,out);
        writeFileSync(source,'import "LIB" "absent" fn missing(x:i32)->i32 export fn run(n:i32)->i32{return missing(n)}');
        check(72,'build','windows',source,'-o',out);
        writeFileSync(source,'export fn run(n:i32)->i32{return missing}');
        assert.equal(check(3,'check',source).file,source);
    } finally { rmSync(dir,{recursive:true,force:true}); }
});

function checkpoint(file,bytes) {
    assert.equal(createHash('sha256').update(bytes).digest('hex'),reference[file],file);
}

test('function and parameter counts exceed the archived frontend tables',()=>{
    const functions = Array.from({length:300},(_,i)=>'fn f'+i+'()->i32{return '+i+'}');
    const params = Array.from({length:9},(_,i)=>'p'+i+':i32');
    functions.push('fn pick('+params.join(',')+')->i32{return p8}');
    functions.push('export fn run(n:i32)->i32{return pick(0,1,2,3,4,5,6,7,f299())}');
    const wasm = compile(Buffer.from(functions.join('\n')),modules);
    assert.equal(new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports.run(0),299);
});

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
for (const name of ['i8086','dos','x86_64','near','link64','driver64','app86','loader86','disk86','streams86','app64','pe64','win64'])
    test('rebuild '+name,()=>checkpoint(name+'.wasm',backend(name,modules)));

test('DOS kit reproduces checkpoints with only the Node host',()=>{
    const dir = mkdtempSync(path.join(tmpdir(),'tw dos '));
    try {
        const absent = path.join(dir,'missing');
        const env = {...process.env,PATH:absent,AS:absent,LD:absent,NM:absent};
        const map = JSON.parse(execFileSync(process.execPath,
            [path.join(__dirname,'../tw.js'),'dos',dir],{env}));
        assert.equal(map.bounds[0],0);
        assert.equal(map.bounds.at(-1),readFileSync(path.join(dir,'AWC.BIN')).length);
        const overlay = map.bounds.slice(2).map((end,i)=>end-map.bounds[i+1]);
        assert.equal(map.slot,(map.bounds[1]+Math.max(...overlay)+15)&~15);
        for (const name of ['AWC.EXE','AWC.BIN','TWE.EXE','TWE.BIN'])
            checkpoint(name,readFileSync(path.join(dir,name)));
    } finally { rmSync(dir,{recursive:true,force:true}); }
});

test('DOS overlay relocation shares helpers and rejects broken maps',()=>{
    const loader = backend('loader86',modules);
    const raw = Buffer.alloc(180,0x90);
    const calls = [[2,140],[10,100],[13,100],[84,30],[131,100],[145,80]];
    raw.set([0x55,0x89,0xe5],80);
    raw.set([0x55,0x89,0xe5],140);
    raw.set([0xeb,4,0x5e,0x90,0xff,0xe6],98);
    for (const [at,to] of calls) {
        raw[at] = 0xe8;
        raw.writeInt16LE(to-at-3,at+1);
    }
    const fields = [67,raw.length,4,calls.length-1,6,45,80,130,...calls.slice(1).map(([p])=>p)];
    const plan = Buffer.alloc(fields.length*4+raw.length);
    fields.forEach((n,i)=>plan.writeUInt32LE(n,i*4));
    const start = fields.length*4;
    raw.copy(plan,start);
    const result = filter(loader,plan,undefined,32);
    assert.equal(result.readUInt32LE(0),144);
    const end = 8+result.readUInt32LE(4);
    const target = p=>end+p+3+result.readInt16LE(end+p+1);
    assert.equal(target(10),target(13));
    assert.equal(target(131)-50,target(10));
    assert.deepEqual(result.subarray(target(10),target(10)+4),raw.subarray(100,104));
    assert.equal(target(84),end+30);
    const stub = gate=>gate+3+result.readInt16LE(gate+1);
    const entry = target(2), nested = target(145)-50;
    assert.equal(result[entry],0xe8);
    assert.equal(result[stub(entry)],0xf9);
    assert.equal(result[stub(nested)],0xf9);
    assert.equal(result[stub(nested+5)],0xf8);
    assert.equal(stub(nested+5),stub(entry)+3);
    for (const [p,v] of [[0,0],[4,179],[8,0xffffffff],[12,6],[16,7],[24,45],[28,181],
                         [32,11],[36,10],[48,178],[start+10,0],[start+99,0xff],[start+140,0]]) {
        const bad = Buffer.from(plan);
        bad.writeUInt32LE(v,p);
        assert.throws(()=>filter(loader,bad),{status:1});
    }
    const large = Buffer.alloc(16+22000);
    large.writeUInt32LE(69);
    large.writeUInt32LE(22000,4);
    assert.throws(()=>filter(loader,large),{status:2});
});

test('extended overlays distinguish equal low words and reject corrupt target banks',()=>{
    const loader = backend('loader86',modules);
    const starts = [6,45,80];
    while (starts.at(-1)+6000<65536) starts.push(starts.at(-1)+6000);
    starts.push(65536);
    const raw = Buffer.alloc(65536+180,0x90);
    raw.set([0x55,0x89,0xe5],65536+140);
    for (const [site,to] of [[2,140],[10,100],[13,100]]) {
        raw[site]=0xe8;
        raw.writeInt16LE(to-site-3,site+1);
    }
    for (const [base,value] of [[0,0x40],[65536,0x48]])
        raw.set([0xeb,4,0x5e,value,0xff,0xe6],base+98);
    function pack(words) {
        const fields = [67,raw.length,starts.length,words.length,...starts,...words];
        const header = Buffer.alloc(4*fields.length);
        fields.forEach((x,i)=>header.writeInt32LE(x,i*4));
        return filter(loader,Buffer.concat([header,raw]));
    }
    const image = pack([10,-1,13,1]);
    const origin = 8+image.readUInt32LE(4);
    const helper = site=>origin+site+3+image.readInt16LE(origin+site+1);
    assert.equal(image[helper(10)+1],0x40);
    assert.equal(image[helper(13)+1],0x48);
    for (const bad of [[],[10,-1,1],[10,-2,13,1],[10,-1,13,65537],[10,-1,13,-1]])
        assert.throws(()=>pack(bad),{status:1});
});

test('8086 relocations share gates and reject malformed numeric plans',()=>{
    const tool = backend('app86',modules);
    // Two calls from unit 1 to the same import in unit 0.
    const plan = Buffer.alloc(16+14+8+20+16);
    const fields = (p,...values)=>values.forEach((x,i)=>plan.writeInt32LE(x,p+4*i));
    fields(0,14,7,2,1);
    plan.set([0x52,0x50,0xe8,0,0,0xc3,0xc3,0xe8,0,0,0xe8,0,0,0xc3],16);
    fields(30,16,32,1,0,6,12,4,7,0,10,0);
    const image = filter(tool,plan,undefined,8);
    const target = p=>(p+3+image.readUInt16LE(p+1))&65535;
    assert.equal(target(7),target(10));
    assert.equal(target(7)+20,image.length);
    assert.equal(image.readUInt16LE(target(7)+1),target(7)+6);
    assert.deepEqual(Array.from({length:7},(_,i)=>image.readUInt16LE(target(7)+6+2*i)),
        [6,0,6,1,3,5,1]);
    for (const bad of [plan.subarray(0,15),plan.subarray(0,57),plan.subarray(0,73),
                       Buffer.concat([plan,Buffer.of(1)])])
        assert.throws(()=>filter(tool,bad),{status:1});
    for (const [p,v] of [[0,65537],[4,14],[8,0],[8,10922],[12,-1],[12,2147483647],
                         [30,131076],[34,7],[38,0],[42,2],[46,14],[50,20],[54,0],
                         [54,16],[54,2],[58,6],[62,1],[66,7],[66,12],[70,-1]]) {
        const bad = Buffer.from(plan);
        bad.writeInt32LE(v,p);
        assert.throws(()=>filter(tool,bad),{status:1});
    }
});

test('8086 image fits exactly one segment including a wrapped near call',()=>{
    const tool = backend('app86',modules);
    function image(size) {
        const plan = Buffer.alloc(16+size+4);
        plan.writeUInt32LE(size);
        plan.writeUInt32LE(6,4);
        plan.writeUInt32LE(1,8);
        plan.set([0x52,0x50,0xe8,0,0,0xc3,0xc3],16);
        return filter(tool,plan);
    }
    const room = 65536-(image(7).length-7);
    const full = image(room);
    assert.equal(full.length,65536);
    assert.equal(full.readUInt16LE(3)+5,room+318);
    assert.equal((65536+full.readInt16LE(65534))&65535,6);
    assert.throws(()=>image(room+1),{status:2});
});

test('application linker checks record extents and carries 4 GiB reservations',()=>{
    const tool = backend('app64',modules);
    // Two tiny trusted objects, one maximum wasm32 memory and one page.
    const plan = Buffer.alloc(12+2*40+2);
    plan.writeUInt32LE(2);
    plan.writeUInt32LE(1,8);
    for (const u of [12,52]) {
        plan.writeUInt32LE(1,u);
        plan.writeUInt32LE(1,u+8);
        plan.writeUInt32LE(u===12 ? 65536 : 1,u+12);
    }
    plan.fill(0xc3,92);
    const image = filter(tool,plan,undefined,8); // force output retries
    assert.equal(image.readBigUInt64LE(160),2n**32n+65536n+16n);
    assert.equal(image.readUInt32LE(68),5);
    assert.equal(image.readUInt32LE(124),6);
    assert.equal(image.readUInt32LE(176),0x6474e551);
    assert.equal(image.readUInt32LE(180),6);
    for (const bad of [plan.subarray(0,11),plan.subarray(0,93),Buffer.concat([plan,Buffer.of(0)])])
        assert.throws(()=>filter(tool,bad),{status:1});
    for (const [p,v] of [[0,0x40000000],[4,1],[8,2],[12,0],[16,1],[24,65537]]) {
        const bad = Buffer.from(plan);
        bad.writeUInt32LE(v,p);
        assert.throws(()=>filter(tool,bad),{status:1});
    }
});

test('PE32+ writer rejects empty graphs and retries short buffers deterministically',()=>{
    const tool = backend('pe64',modules);
    for (const size of [0,8,9]) assert.throws(()=>filter(tool,Buffer.alloc(size)),{status:1});
    const graph = Buffer.alloc(9);
    graph.writeBigUInt64LE(0x100000008n);
    graph[8] = 0xc3;
    const image = filter(tool,graph,undefined,1024);
    assert.deepEqual(image,filter(tool,graph));
    assert.equal(image.readUInt16LE(0),0x5a4d);
    const pe = image.readUInt32LE(60);
    assert.equal(image.readUInt32LE(pe),0x4550);
    assert.equal(image.readUInt16LE(pe+4),0x8664);
    assert.equal(image.readUInt16LE(pe+24),0x20b);
    assert.equal(image.readUInt32LE(pe+40),8193);
    assert.equal(image.length%512,0);
    assert.equal(image[1024],0xc3);
    assert.ok(image.includes(graph.subarray(0,8)));
});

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

test('text and JSON locate the same token across CRLF, tabs and tiny refills',()=>{
    const file = 'src\\a "quoted"\n\u00e7\u{1f680}.tw';
    const src = Buffer.from('export fn run(n:i32)->i32 {\r\n\treturn missing\r\n}');
    for (const block of [1,7,4096,65536]) {
        const diagnostic = diagnostics=>compile(src,modules,block,undefined,undefined,{file,diagnostics});
        assert.throws(()=>diagnostic('text'),{
            status:3,message:file.replace('\n','?')+':2:9: error TW0003: unknown name missing\n\treturn missing\n\t       ^^^^^^^'
        });
        assert.throws(()=>diagnostic('json'),err=>{
            assert.deepEqual(JSON.parse(err.message),{file,code:'TW0003',severity:'error',line:2,
                column:9,offset:src.indexOf('missing'),length:7,message:'unknown name missing'});
            return true;
        });
    }
});

test('parser ranges survive refills and agree with source carets',()=>{
    for (const {source,status,message,offset,column,length} of require('./diagnostic-spans')) {
        for (const block of [1,7,64,65536]) {
            const run = diagnostics=>compile(source,modules,block,undefined,undefined,{file:'test.tw',diagnostics});
            assert.throws(()=>run('json'),err=>{
                const record = JSON.parse(err.message);
                assert.deepEqual([err.status,record.line,record.column,record.offset,record.length],
                    [status,2,column,offset,length],source.toString());
                if (message) assert.equal(record.message,message);
                return true;
            });
            assert.throws(()=>run('text'),err=>{
                assert.equal(err.message.split('\n').at(-1),'\t'+' '.repeat(column-2)+'^'.repeat(length||1));
                return true;
            });
        }
    }
});

function diagnosticsFor(source,block=1,diagnostics='json') {
    let error;
    try { compile(Buffer.from(source),modules,block,undefined,undefined,{file:'test.tw',diagnostics}); }
    catch (e) { error=e; }
    assert.ok(error?.status,source);
    return {error,records:diagnostics==='json' ? error.message.split('\n').map(JSON.parse) : []};
}

test('function recovery keeps validated signatures, first status and local suggestions',()=>{
    const src = "fn first(count:i32)->i32{if count {return coutn} // }\r\n return '}'}\r\n"+
        'fn valid()->i32{return first(1)}\n'+
        'fn other()->i32{const x=1 x=2 return x}\n'+
        'export fn run()->i32{return valid()+unknown}';
    for (const block of [1,7,4096,65536]) {
        const {error,records} = diagnosticsFor(src,block);
        assert.equal(error.status,3);
        assert.equal(error.offset,src.indexOf('coutn'));
        assert.deepEqual(records.map(r=>[r.code,r.line,src.slice(r.offset,r.offset+r.length)]),
            [['TW0003',1,'coutn'],['TW0012',4,'x'],['TW0003',5,'unknown']]);
        assert.equal(records[0].hint,'Did you mean count?');
        assert.match(records[1].hint,/let/);
        assert.equal(records[2].hint,undefined);
        const text = diagnosticsFor(src,block,'text').error.message;
        assert.equal(text.match(/: error TW/g).length,3);
        assert.ok(text.includes('hint: '+records[0].hint));
    }
});

test('recovery stops at unbalanced bodies and failed signatures',()=>{
    const first='fn f()->i32{return missing';
    const tail='export fn run()->i32{return other}';
    for(const suffix of [' ',' // }\n'," '}",' { } '])
        assert.equal(diagnosticsFor(first+suffix+tail).records.length,1);
    const records = diagnosticsFor(first+'} fn g(x:Bad)->i32{return x} '+tail).records;
    assert.deepEqual(records.map(r=>r.code),['TW0003','TW0009']);
    assert.equal(records[1].message,'unknown type Bad');
});

test('spelling hints require one unique visible local',()=>{
    for(const word of ['countt','cont','caunt','coutn']) {
        const src='export fn run(count:i32)->i32{return '+word+'}';
        assert.equal(diagnosticsFor(src).records[0].hint,'Did you mean count?');
    }
    const src='export fn run(cat:i32,cut:i32)->i32{return cot}';
    assert.equal(diagnosticsFor(src).records[0].hint,undefined);
    assert.equal(diagnosticsFor('export fn run()->i32{if 1 {let count=1} return coutn}').records[0].hint,undefined);
});

test('diagnostic streams exceed the rendering buffer without truncating records',()=>{
    const src = Array.from({length:420},(_,i)=>'fn bad'+i+'()->i32{return missing'+i+'}\n').join('');
    const {records} = diagnosticsFor(src,7);
    assert.equal(records.length,420);
    records.forEach((r,i)=>{
        assert.equal(r.line,i+1);
        assert.equal(r.message,'unknown name missing'+i);
    });
});

test('EOF and long tokens retain their actual byte spans in JSON',()=>{
    const prefix = 'export fn run(n:i32)->i32{return ';
    for (const [source,offset,length] of [[prefix+'n',prefix.length+1,0],
            [prefix+' '.repeat(400)+'x'.repeat(3000)+'}',prefix.length+400,3000]]) {
        assert.throws(()=>compile(Buffer.from(source),modules,1,undefined,undefined,
            {file:'file.tw',diagnostics:'json'}),err=>{
            const info = JSON.parse(err.message);
            assert.deepEqual([info.offset,info.length,info.column],[offset,length,offset+1]);
            return true;
        });
    }
});

test('type diagnostics preserve the error and byte position across refills',()=>{
    const cases = [
        ['struct P { x:i32,x:i32 }',10,17,'invalid or duplicate name x'],
        ['struct P { x:i32 } struct P { y:i32 }',10,26,'invalid or duplicate name P'],
        ['struct A { x:i32 } struct B { x:i32 } export fn run(n:i32) -> i32 { let a:A = B { x:n } return a.x }',24,78,'expected A, got B'],
        ['export fn run(n:i32) -> i32 { let x:Missing = n return n }',9,36,'unknown type Missing'],
        ['export fn run(n:i32) -> i32 { view v = [0,n] return v }',24,52,'expected i32, got view']
    ];
    for (const [text,status,pos,detail] of cases) {
        for (const block of [1,64,176]) {
            assert.throws(()=>compile(Buffer.from(text),modules,block),
                {status,offset:pos,message:'Compiler error '+status+' at byte '+pos+' (1:'+(pos+1)+') - '+detail});
        }
    }
});

test('first diagnostics keep their byte column, value and shape across refills',()=>{
    for (const [src,token,status,detail] of [
        ['struct P{x:i32} const C=P{y:2}', 'y:2',24,'expected field x, got y'],
        ['struct P{x:i32} const C=P{x:2} const D=C.bad','bad',24,'P has no field bad'],
        ['const A:[3]i32=[] const B:[2]i32=A','A',24,'expected [2]i32, got [3]i32'],
        ['const X:[2]u8=[0,256]', '256',24,'256 outside u8 range'],
        ['const X:i8=-2147483648','-2147483648',24,'-2147483648 outside i8 range'],
        ['const X:[2]i32=[] const Y=X[31]', '31',25,'index 31 outside length 2'],
        ['export fn run(n:i32)->i32 {return missing}', 'missing',3,'unknown name missing'],
        ['export fn run(n:i32)->i32 {return n', '',9,"expected '}'"],
        ['struct P{x:i32} fn f(p:P)->i32{return p.x} export fn run(n:i32)->i32{return f(n)}',
            'n)}',24,'argument p expected P, got i32']
    ]) {
        for (const eol of ['\r','\n','\r\n']) {
            const prefix = ('// '+'x'.repeat(93)+eol).repeat(11)+'\t';
            const pos = src.lastIndexOf(token), offset = prefix.length+pos;
            const message = 'Compiler error '+status+' at byte '+offset+' (12:'+(pos+2)+') - '+detail;
            for (const block of [1,64,2048])
                assert.throws(()=>compile(Buffer.from(prefix+src),modules,block),{status,offset,message});
        }
    }
});

test('long names truncate only the rendered diagnostic',()=>{
    const src='export fn run(n:i32)->i32{return ';
    const name='x'.repeat(8193);
    assert.throws(()=>compile(Buffer.from(src+name+'}'),modules,1),
        e=>e.status===3 && e.offset===src.length && /unknown name x+ \.\.\.$/.test(e.message));
    assert.ok(compile(Buffer.from(src+'n}'),modules,1).length);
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

test('lookup work grows slower than a pairwise scan for wide declarations',()=>{
    function measure(count,fields) {
        const names = Array.from({length:count},(_,i)=>'item'+i);
        const record = fields ? 'struct R {'+names.map(n=>n+':i32').join(',')+'}' : '';
        const body = fields ? '' : names.map(n=>'let '+n+'=1').join(' ');
        const input = Buffer.from(record+' export fn run(n:i32)->i32 {'+body+' return n }');
        const stats = {};
        const wasm = compile(input,modules,1,undefined,undefined,{stats});
        assert.equal(stats.artifactBytes,wasm.length);
        assert.ok(stats.bodyBytes<=stats.bodyCapacity && stats.bodyCapacity-stats.bodyBytes<4096);
        assert.ok(stats.recordBytes>0 && stats.recordReads>0 && stats.recordWrites>0);
        return stats.recordReads;
    }
    for (const fields of [false,true]) assert.ok(measure(1024,fields)<3*measure(512,fields));
});

test('workspace replays row, prefix and cross-page patch operations',()=>{
    const {recordStore,outputStore} = require('../compiler/workspace');
    const stats = {}, record = recordStore(stats);
    assert.equal(record(-4,256),0);
    assert.equal(stats.recordBytes,0);
    for (const i of [0,255,256]) {
        record(-3,i);
        record(-5,i+1);
    }
    assert.equal(stats.recordBytes,2048);
    assert.equal(record(-4,255),256);
    assert.equal(record(-4,256),257);
    assert.throws(()=>record(-3,-1),/record row/);
    const workspace = Buffer.alloc(131072);
    const spool = outputStore(workspace,stats);
    workspace.write('abc',32);
    spool.write(-1,3);
    workspace.write('def',32);
    for (let i=0;i<8193;i++) spool.write(32+i,0);
    for (let i=0;i<5;i++) spool.write(32+4094+i,i+1);
    assert.throws(()=>spool.write(32+8194,0),/Invalid patch/);
    assert.throws(()=>spool.write(-1,1281),/Invalid prefix/);
    assert.throws(()=>spool.finish(8193),/Invalid output/);
    const result = spool.finish(8199);
    assert.equal(result.length,8199);
    assert.equal(result.toString('ascii',0,6),'abcdef');
    assert.deepEqual(result.subarray(4100,4105),Buffer.of(1,2,3,4,5));
    assert.equal(stats.bodyCapacity,12288);
    assert.equal(stats.prefixCopies,3);
});
