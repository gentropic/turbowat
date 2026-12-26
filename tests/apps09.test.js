// Run the edition 0.9 wc, cat, sort, grep and tail as Wasm with controlled transfers and
// injected failures. Set TWMAKE to a native tool built from this tree.
//
//     TWMAKE=build/twmake.exe node --test tests/apps09.test.js
//
// Only native TWMAKE accepts local imports. Its private cache holds each
// unit's Wasm followed by metadata, so read the modules from there.
const test = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const c = require('../compiler');
const {source} = require('../tools/twbox');
const execute = require('../runtime/streams');

const root = path.join(__dirname,'..');
const tool = process.env.TWMAKE && path.resolve(process.env.TWMAKE);
const skip = !tool && 'set TWMAKE to a native tool';
const modules = c.build();
const library = c.compileUnit('WATIO',c.read('../src/libwat/stdio.tw'),modules);
const blocks = c.compileUnit('libwat.blocks',c.read('../src/libwat/blocks.tw'),modules);
const regex = c.compileUnit('regex',c.read('../src/regex.tw'),modules);
const old = new WebAssembly.Module(c.compile(source(),modules,1));

function wasmPart(bytes) {
    let p = 8;
    while (p<bytes.length && bytes[p]<=12) {
        let q = p+1, n = 0, scale = 1, b;
        do { b = bytes[q++]; n += (b&127)*scale; scale *= 128; } while (b>=128);
        if (q+n>bytes.length) break;
        p = q+n;
    }
    return bytes.subarray(0,p);
}

function digest(bytes) { return createHash('sha256').update(bytes).digest('hex'); }

// Describe the units to the existing area32 linker. Signatures come from
// the provider that Node compiled, never from the application source.
function load(name) {
    // TWMAKE refuses an output inside its cache directory.
    const out = fs.mkdtempSync(path.join(os.tmpdir(),'tw09-')), temp = path.join(out,'cache');
    fs.mkdirSync(temp);
    try {
        execFileSync(tool,['--make','--cache',temp,path.join(out,name+'.exe'),'src/'+name+'.tw'],
            {cwd:root,stdio:['ignore','ignore','inherit']});
        const found = fs.readdirSync(temp).filter(f=>/^u\d+\.two$/.test(f)).sort((a,b)=>parseInt(a.slice(1))-parseInt(b.slice(1)));
        const units = {};
        for (const [i,file] of found.entries()) {
            const wasm = wasmPart(fs.readFileSync(path.join(temp,file)));
            const mod = new WebAssembly.Module(wasm);
            const exported = WebAssembly.Module.exports(mod).map(e=>e.name);
            if (exported.includes('nextArg')) {
                assert.ok(wasm.equals(library.wasm),'native and Node providers differ');
                units['libwat.stdio'] = {wasm,interface:{...library.interface,unit:'libwat.stdio'}};
                continue;
            }
            if (exported.includes('put')) {
                assert.ok(wasm.equals(blocks.wasm),'native and Node block units differ');
                units[blocks.interface.unit] = blocks;
                continue;
            }
            if (exported.includes('compile')) {
                assert.ok(wasm.equals(regex.wasm),'native and Node expression units differ');
                units.regex = regex;
                continue;
            }
            const last = i===found.length-1, unit = last ? 'MAIN' : 'messages';
            // The test reconstructs the caller interface from the two
            // providers. Rebase each provider's local type indices once.
            const types = ['i32'], maps = new Map();
            function local(unit) {
                if (!maps.has(unit)) {
                    const ids = [0];
                    const fields = xs => xs.map(([k,t])=>[k,t===null ? null : ids[t]]);
                    for (const t of units[unit].interface.types.slice(1)) {
                        const item = typeof t==='string' ? t :
                            t.fields ? {...t,fields:fields(t.fields)} :
                            t.variants ? {...t,variants:fields(t.variants)} : {...t,element:ids[t.element]};
                        ids.push(types.push(item)-1);
                    }
                    maps.set(unit,ids);
                }
                return maps.get(unit);
            }
            const imports = WebAssembly.Module.imports(mod).filter(e=>e.kind==='function').map((e,index)=>{
                const sig = units[e.module].interface.exports.find(x=>x.fn===e.name);
                if ([...sig.params,...(sig.results ?? [sig.result])].every(t=>t===0)) return {...sig,unit:e.module,index};
                const ids = local(e.module);
                return {...sig,unit:e.module,index,params:sig.params.map(t=>ids[t]),
                    ...(sig.results ? {results:sig.results.map(t=>ids[t])} : {result:ids[sig.result]})};
            });
            const exports = last ? [{fn:'run',index:0,params:[0],arity:1,result:0,form:'direct32'}] :
                ['usage','outputError','inputError','encodingError','memoryError','patternError'].map(fn=>({fn,index:0,
                    params:fn==='inputError'||fn==='encodingError'?[0]:[],arity:2,result:0,form:'area32'}));
            for (const e of exports) e.sourceParams = e.params.map((_,k)=>({name:'p'+k}));
            const bodies = fnIndices(wasm);
            for (const e of exports) e.index = bodies[e.fn];
            const typed = imports.some(e=>e.unit==='libwat.blocks');
            units[unit] = {wasm,interface:{...library.interface,types,unit,wasmSHA256:digest(wasm),
                memory:typed ? {min:name==='grep'?8:2,max:16384} : {min:1,max:1},imports,exports}};
        }
        return units;
    } finally { fs.rmSync(out,{recursive:true}); }
}

function fnIndices(wasm) {
    const result = {};
    let p = 8;
    const leb = ()=>{ let n=0,k=1,b; do { b=wasm[p++]; n+=(b&127)*k; k*=128; } while (b>=128); return n; };
    while (p<wasm.length) {
        const id = wasm[p++], size = leb(), end = p+size;
        if (id===7) for (let n=leb();n>0;n--) {
            const len = leb(), name = wasm.toString('utf8',p,p+len);
            p += len+1;
            result[name] = leb();
        }
        p = end;
    }
    return result;
}

const apps = tool ? {wc:load('wc'),cat:load('cat'),sort:load('sort'),grep:load('grep'),tail:load('tail')} : {};

// files maps a name to bytes, or to {data,failAt,closeFails}.
function run(app,args,{input='',files={},read=4096,write=4096,limit=Infinity}={}) {
    const data = Buffer.from(input), out = [], err = [], closed = [];
    let pos = 0, written = 0;
    const io = {
        open(p) {
            const name = p.toString();
            if (!Object.hasOwn(files,name)) return null;
            const file = Buffer.isBuffer(files[name]) || typeof files[name]==='string' ? {data:files[name]} : files[name];
            const bytes = Buffer.from(file.data);
            let at = 0;
            return {
                read(b) {
                    if (at>=(file.failAt ?? Infinity)) return -1;
                    const n = bytes.copy(b,0,at,at+read);
                    at += n;
                    return n;
                },
                close() {
                    closed.push(name);
                    if (file.closeFails) throw Object.assign(Error('close'),{code:'EIO'});
                }
            };
        },
        read(b) {
            if (read<0) return -1;
            const n = data.copy(b,0,pos,pos+read);
            pos += n;
            return n;
        },
        write(b) {
            if (written>=limit) return -1;
            const n = Math.min(b.length,write,limit-written);
            out.push(Buffer.from(b.subarray(0,n)));
            written += n;
            return n;
        },
        error(b) { err.push(b[0]); return 1; }
    };
    const status = app===old ? execute(old,args,io) : execute.units(apps[app],args,io);
    return {status,out:Buffer.concat(out).toString('latin1'),err:Buffer.from(err).toString(),closed};
}
const same = (got,status,out,err='')=>assert.deepEqual([got.status,got.out,got.err],[status,out,err]);
const inputError = name=>'twbox: '+name+': input error\n';

test('wc counts are independent of read boundaries',{skip},()=>{
    const text = 'a\u00e9 \u6f22\t\u{1f600}\r\nlast\0 word';
    const bytes = Buffer.from(text);
    for (const read of [1,2,3,5,7,4096]) {
        same(run('wc',['-l'],{input:text,read}),0,'1\n');
        same(run('wc',['-w'],{input:text,read}),0,'5\n');
        same(run('wc',['-m'],{input:text,read}),0,[...text].length+'\n');
        same(run('wc',['-c'],{input:text,read,write:1}),0,bytes.length+'\n');
        same(run('wc',['-m'],{input:Buffer.from([0x61,0xe6,0xbc]),read}),1,'','twbox: invalid UTF-8\n');
    }
    same(run('wc',[]),0,'      0       0       0\n');
});

test('wc -m agrees with a strict decoder on every short sequence',{skip},()=>{
    const strict = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
    const edge = [0,0x7f,0x80,0x8f,0x90,0x9f,0xa0,0xbf,0xc0,0xc1,0xc2,0xdf,0xe0,0xe1,0xec,0xed,0xee,0xef,0xf0,0xf1,0xf3,0xf4,0xf5,0xff];
    const inputs = [];
    for (const a of edge) for (const b of edge) {
        inputs.push([a],[a,b]);
        if (a>=0xe0) for (const d of [0x41,0x7f,0x80,0xbf,0xc0]) inputs.push([a,b,d],[a,b,d,0x80],[a,b,d,0xbf,0x41]);
    }
    const files = Object.fromEntries(inputs.map((x,i)=>['f'+i,Buffer.from(x)]));
    for (const read of [1,4096]) {
        const names = Object.keys(files), got = run('wc',['-m',...names],{files,read});
        let out = '', err = '', total = 0;
        for (const name of names) {
            let n;
            try { n = [...strict.decode(files[name])].length; } catch { err += 'twbox: '+name+': invalid UTF-8\n'; continue; }
            total += n;
            out += String(n).padStart(7)+' '+name+'\n';
        }
        same(got,1,out+String(total).padStart(7)+' total\n',err);
        assert.deepEqual(got.closed,names);
    }
});

test('a failed input is reported once and later inputs continue',{skip},()=>{
    const files = {a:'x y\n',late:{data:'abc\ndef\n',failAt:4},shut:{data:'q\n',closeFails:true},z:'end'};
    const args = ['a','gone','late','shut','z'];
    let got = run('wc',['-l',...args],{files,read:4});
    same(got,1,'      1 a\n      0 z\n      1 total\n',['gone','late','shut'].map(inputError).join(''));
    assert.deepEqual(got.closed,['a','late','shut','z']);
    got = run('cat',args,{files,read:4});
    // Bytes copied before the failure cannot be recalled.
    same(got,1,'x y\nabc\nq\nend',['gone','late','shut'].map(inputError).join(''));
    assert.deepEqual(got.closed,['a','late','shut','z']);
    for (const app of ['wc','cat']) same(run(app,[],{read:-1}),1,'','twbox: I/O error\n');
});

test('a failed output stops the command and still closes the input',{skip},()=>{
    const files = {a:'first\n',b:'second\n'};
    for (const limit of [0,1,5,6,7,12]) {
        const cat = run('cat',['a','b'],{files,limit});
        same(cat,1,'first\nsecond\n'.slice(0,limit),'twbox: I/O error\n');
        assert.deepEqual(cat.closed,limit<6 ? ['a'] : ['a','b']);
    }
    const whole = run('wc',['a','b'],{files}).out;
    for (let limit=0;limit<whole.length;limit++) {
        const wc = run('wc',['a','b'],{files,limit});
        same(wc,1,whole.slice(0,limit),'twbox: I/O error\n');
    }
    same(run('cat',[],{input:'abc',write:0}),1,'','twbox: I/O error\n');
});

test('cat round trips binary data through odd transfers',{skip},()=>{
    const data = Buffer.from(Array.from({length:150001},(_,i)=>(i*i>>3)&255));
    for (const [read,write] of [[4096,4096],[1031,73],[1,4096]])
        same(run('cat',['-','f'],{input:data,files:{f:data},read,write}),0,Buffer.concat([data,data]).toString('latin1'));
});

test('argument limits match the documented workspace',{skip},()=>{
    const usage = 'twbox: invalid arguments\n';
    const longest = 'n'.repeat(65475);
    same(run('wc',['-lwmc',longest],{files:{[longest]:'a b'}}),0,'0 2 3 3 '+longest+'\n');
    same(run('cat',[longest],{files:{[longest]:'a b'}}),0,'a b');
    for (const app of ['wc','cat']) {
        same(run(app,[longest+'n']),2,'',usage);
        same(run(app,['x'.repeat(65537)]),2,'',usage);
        same(run(app,['-q']),2,'',usage);
    }
    same(run('wc',['--','-l'],{files:{'-l':'1\n'}}),0,'1 1 2 -l\n');
});

test('sort output does not depend on transfer sizes',{skip},()=>{
    const lines = Array.from({length:3000},(_,i)=>'k'+(i*7919%1009)+'\u00e9'.repeat(i%5));
    const input = lines.join('\n');
    const sorted = list=>list.map(x=>Buffer.from(x)).sort(Buffer.compare).map(b=>b.toString('latin1')+'\n');
    for (const [read,write] of [[1,4096],[3,1],[4095,4095],[4096,4096]]) {
        same(run('sort',[],{input,read,write}),0,sorted(lines).join(''));
        same(run('sort',['-r'],{input,read,write}),0,sorted(lines).reverse().join(''));
        same(run('sort',['-u'],{input,read,write}),0,sorted([...new Set(lines)]).join(''));
    }
    same(run('sort',['a','-','b'],{input:'m',files:{a:'z\na',b:'a\0\n\n'}}),0,'\na\na\0\nm\nz\n');
});

test('sort writes nothing when an input fails',{skip},()=>{
    const files = {a:'x\n',late:{data:'abc\ndef\n',failAt:4},shut:{data:'q\n',closeFails:true},z:'end'};
    for (const name of ['gone','late','shut']) {
        const got = run('sort',['a',name,'z'],{files,read:4});
        same(got,1,'',inputError(name));
        assert.deepEqual(got.closed,name==='gone' ? ['a'] : ['a',name]);
    }
    same(run('sort',[],{read:-1}),1,'','twbox: I/O error\n');
    for (let limit=0;limit<6;limit++)
        same(run('sort',['a','z'],{files,limit}),1,'end\nx\n'.slice(0,limit),'twbox: I/O error\n');
});

test('grep keeps earlier matches when an input fails',{skip},()=>{
    const files = {a:'hit 1\nmiss\n',late:{data:'hit 2\nhit 3\n',failAt:8},shut:{data:'hit 4\n',closeFails:true},z:'hit 5'};
    for (const read of [1,2,4096]) {
        // The unfinished line before a read failure is not reported.
        const late = read===4096 ? 'late:hit 2\nlate:hit 3\n' : 'late:hit 2\n';
        const got = run('grep',['hit','a','gone','late','shut','z'],{files,read});
        same(got,2,'a:hit 1\n'+late+'shut:hit 4\nz:hit 5\n',['gone','late','shut'].map(inputError).join(''));
        assert.deepEqual(got.closed,['a','late','shut','z']);
    }
    same(run('grep',['x'],{read:-1}),2,'','twbox: I/O error\n');
    for (let limit=0;limit<6;limit++)
        same(run('grep',['hit','a'],{files,limit,write:2}),2,'hit 1\n'.slice(0,limit),'twbox: I/O error\n');
    // Quiet stops at the first match without opening what follows.
    const quiet = run('grep',['-q','hit','a','gone'],{files});
    same(quiet,0,'');
    assert.deepEqual(quiet.closed,['a']);
});

test('grep output does not depend on transfer sizes',{skip},()=>{
    const lines = Array.from({length:4000},(_,i)=>'n'.repeat(i%13)+(i%7 ? 'needl' : 'needle')+i);
    const want = lines.map((x,i)=>[x,i+1]).filter(([x])=>x.includes('needle')).map(([x,i])=>i+':'+x+'\n').join('');
    for (const [read,write] of [[1,1],[3,4096],[4095,5],[4096,4096]])
        same(run('grep',['-n','needle'],{input:lines.join('\n'),read,write}),0,want);
});

test('grep expressions keep their state across reads and lines',{skip},()=>{
    const lines = Array.from({length:3000},(_,i)=>'x'.repeat(i%9)+(i*7919%1009)+(i%3 ? 'ab' : 'ba').repeat(i%4));
    const cases = [['-E','^x{2,4}[1-5]+(ab)+$',/^x{2,4}[1-5]+(ab)+$/],['-n','x[0-9]*b',/x[0-9]*b/],['-E','(1|9)$|^$',/(1|9)$|^$/]];
    for (const [option,pattern,js] of cases) for (const read of [1,3,4095,4096]) {
        const want = lines.map((x,i)=>[x,i+1]).filter(([x])=>js.test(x)).map(([x,i])=>(option==='-n' ? i+':' : '')+x+'\n').join('');
        same(run('grep',[option,pattern],{input:lines.join('\n'),read}),0,want);
    }
    same(run('grep',['-E','a('],{input:'a('}),2,'','twbox: invalid or unsupported pattern\n');
});

test('tail survives odd transfers and reports failures once',{skip},()=>{
    const text = Array.from({length:2500},(_,i)=>i+'x'.repeat(i%17)).join('\n');
    const lines = text.split('\n');
    for (const [read,write] of [[1,1],[3,4096],[4095,7],[4096,4096]]) {
        same(run('tail',[],{input:text,read,write}),0,lines.slice(-10).join('\n'));
        same(run('tail',['-n+2400'],{input:text,read,write}),0,lines.slice(2399).join('\n'));
        same(run('tail',['-c','777'],{input:text,read,write}),0,text.slice(-777));
    }
    const files = {a:'1\n2\n',late:{data:'3\n4\n5\n',failAt:4},shut:{data:'6\n',closeFails:true},z:'7'};
    // The last lines read before a failure are not the last lines.
    const got = run('tail',['-n1','a','gone','late','shut','z'],{files,read:2});
    same(got,1,'==> a <==\n2\n\n==> late <==\n\n==> shut <==\n6\n\n==> z <==\n7',['gone','late','shut'].map(inputError).join(''));
    assert.deepEqual(got.closed,['a','late','shut','z']);
    const whole = '==> a <==\n2\n\n==> z <==\n7';
    for (let limit=0;limit<whole.length;limit++) {
        const cut = run('tail',['-n1','a','z'],{files,limit});
        same(cut,1,whole.slice(0,limit),'twbox: I/O error\n');
        assert.deepEqual(cut.closed,limit<=whole.indexOf('\n\n') ? ['a'] : ['a','z']);
    }
    same(run('tail',[],{read:-1}),1,'','twbox: I/O error\n');
});

test('both commands agree with the existing TWBox applets',{skip},()=>{
    const files = {a:'x y\n',bad:Buffer.from([0x61,0xff]),e:'',late:{data:'abcdef',failAt:3}};
    const cases = [[],['a'],['-'],['a','-','e'],['gone','a'],['late','a'],['bad','a'],['--','a'],['--'],['-x']];
    const variants = [...cases.map(x=>['cat',x])];
    for (const o of ['-l','-w','-m','-c','-lw','-mc','-lwmc','-clc']) for (const x of cases) variants.push(['wc',[o,...x]]);
    for (const x of cases) variants.push(['wc',x]);
    for (const [app,args] of variants) for (const read of [1,3,4096])
        assert.deepEqual(run(app,args,{files,read,input:'in p\u00fat'}),
            run(old,[app,...args],{files,read,input:'in p\u00fat'}),app+' '+args.join(' '));
});
