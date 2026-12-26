// Run the edition 0.9 stream programs as Wasm with controlled
// transfers and injected failures. Set TWMAKE to a native tool built from this tree.
//
//     TWMAKE=build/twmake.exe node --test tests/apps09.test.js
//
const test = require('node:test');
const assert = require('node:assert/strict');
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

// Read only standard Wasm sections. Never infer a signature from
// application names, export order, or a private compiler cache.
function unpack(bytes) {
    const mod = new WebAssembly.Module(bytes);
    const sections = key=>WebAssembly.Module.customSections(mod,key).map(b=>Buffer.from(b));
    const dependencies = sections('tw.module');
    const interfaces = sections('tw.interface').map(b=>JSON.parse(b));
    assert.equal(interfaces.length,dependencies.length+1);
    assert.equal(interfaces.at(-1).unit,'MAIN');
    const units = Object.create(null);
    for (const [i,info] of interfaces.entries()) {
        const wasm = dependencies[i] ?? bytes.subarray(0,info.wasmBytes);
        assert.equal(wasm.length,info.wasmBytes);
        assert.ok(!Object.hasOwn(units,info.unit));
        units[info.unit] = {wasm,interface:info};
    }
    return units;
}

function load(name) {
    const out = fs.mkdtempSync(path.join(os.tmpdir(),'tw09-'));
    try {
        const file = path.join(out,name+'.wasm');
        execFileSync(tool,['--make','--wasm',file,'src/'+name+'.tw'],
            {cwd:root,stdio:['ignore','ignore','inherit']});
        const bytes = fs.readFileSync(file);
        const units = unpack(bytes);
        for (const [id,provider] of Object.entries({'libwat.stdio':library,'libwat.blocks':blocks,regex})) {
            if (units[id]) assert.ok(units[id].wasm.equals(provider.wasm),id+' differs from independent build');
        }
        return units;
    } finally { fs.rmSync(out,{recursive:true}); }
}

test('libwat.fs requires capabilities and reports errors without losing handles',{skip},()=>{
    const dir = fs.mkdtempSync(path.join(os.tmpdir(),'tw-files-'));
    let units;
    try {
        fs.mkdirSync(path.join(dir,'libwat'));
        for (const name of ['fs.tw','stdio.tw','pathio.tw','blocks.tw','blockio.tw','memory.tw'])
            fs.copyFileSync(path.join(root,'src/libwat',name),path.join(dir,'libwat',name));
        fs.copyFileSync(path.join(__dirname,'filesystem.tw'),path.join(dir,'filesystem.tw'));
        execFileSync(tool,['--make','--wasm','fs.wasm','filesystem.tw'],{cwd:dir});
        units = unpack(fs.readFileSync(path.join(dir,'fs.wasm')));
    } finally { fs.rmSync(dir,{recursive:true}); }
    function call(args,io={},status=0,output='') {
        const bytes = [];
        const result = execute.units(units,args,{
            write(b) { bytes.push(Buffer.from(b)); return b.length; }, ...io
        });
        assert.equal(result,status,args.join(' '));
        assert.deepEqual(Buffer.concat(bytes),Buffer.from(output));
    }
    for (const op of 'msclruovpk') call([op,'x','y'],{},20);
    call(['b','x\\y'],{},0,'x\\y');
    call(['b','x\\y'],{windowsPaths:true},0,'y');
    call(['d','C:\\a'],{windowsPaths:true},0,'C:\\');
    call(['j','a/','/b'],{},0,'a/b');
    call(['j','C:','name'],{windowsPaths:true},0,'C:name');
    call(['d','\\\\server\\share\\file'],{windowsPaths:true},0,'\\\\server\\share');
    call(['d','\\\\server\\share'],{windowsPaths:true},0,'\\\\server\\share');
    const fail = code=>{throw Object.assign(Error(),{code});};
    call(['o','x'],{open:()=>fail('EACCES')},13);
    call(['o','x'],{open:()=>null},11);
    call(['I','stdout'],{},20);
    call(['I','stdout'],{standardInfo(fd) {
        assert.equal(fd,1);
        return {kind:1,dev:42,ino:3n};
    }},1);
    call(['P','paths']);
    call(['k','link'],{statLink:()=>({kind:4,dev:1,ino:6n})},4);
    call(['k','link'],{stat:()=>({kind:1,dev:1,ino:6n})},20);
    call(['p','private'],{createExclusive:()=>fail('EACCES')},20);
    const parts=[];
    call(['B','blocks'],{createExclusive:()=>({
        write(b) { parts.push(Buffer.from(b.subarray(0,3))); return Math.min(3,b.length); },
        close() {}
    })});
    assert.deepEqual(Buffer.concat(parts),Buffer.from(Array.from({length:4099},(_,i)=>i&255)));
    for (const written of [0,-1,4097]) {
        let closes=0;
        call(['B','blocks'],{createExclusive:()=>({
            write(){ return written; },close(){ closes++; }
        })},71);
        assert.equal(closes,1);
    }
    call(['s','x'],{stat:()=>({kind:1,dev:12,ino:5n,size:1n<<45n})},4);
    call(['s','x'],{stat:()=>({kind:1,dev:12,ino:5n,size:1,mode:420,
        mtimeNs:1234567890123456789n,atimeNs:2000000000n})});
    call(['s','x'],{stat:()=>({kind:1,dev:12,ino:2**55})},10);
    let closed = 0;
    const disk = new Map([['old','original']]);
    const host = {
        createExclusive(p) {
            const name = p.toString();
            if (disk.has(name)) fail('EEXIST');
            disk.set(name,'');
            return {write(b){ disk.set(name,disk.get(name)+b.toString()); return b.length; },
                close(){ closed++; }};
        },
        rename(a,b) {
            if (!disk.has(String(a))) fail('ENOENT');
            disk.set(String(b),disk.get(String(a)));
            disk.delete(String(a));
        },
        remove(p) { if (!disk.delete(String(p))) fail('ENOENT'); }
    };
    call(['c','old'],host,12);
    call(['c','tmp'],host);
    assert.equal(closed,1);
    call(['v','tmp','a\0b'],host,10);
    call(['v','tmp','old'],{rename:()=>fail('EXDEV')},17);
    assert.deepEqual([...disk],[['old','original'],['tmp','A']]);
    call(['v','tmp','old'],host);
    assert.deepEqual([...disk],[['old','A']]);
    call(['u','old'],host);
    assert.equal(disk.size,0);
    call(['c','tmp'],{createExclusive:()=>({write:()=>0,close(){closed++;}})},53);
    assert.equal(closed,2);
    for (const [names,status,out] of [
        [[],0,''],[['.','..','two words','\u03c0'],0,'two words\0\u03c0\0'],
        [['a\0b'],10,''],[[false],13,''],[['ok',false],13,'ok\0']
    ]) {
        closed=0;
        call(['l','folder'],{openDir:()=>({
            read() { const n=names.shift(); return n===false ? fail('EACCES') : n??null; },
            close() { closed++; }
        })},status,out);
        assert.equal(closed,1);
    }
});

test('TWMAKE publishes deterministic, linked Wasm interfaces with an empty PATH',{skip},()=>{
    const {link} = require('../compiler/link');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(),'tw portable '));
    const file = path.join(dir,'combined.wasm');
    const env = {...process.env,PATH:''};
    const build = (...args)=>execFileSync(tool,['--make','--wasm',file,...args],
        {cwd:root,env,stdio:'pipe'});
    try {
        build('examples/iteration.tw');
        const single = fs.readFileSync(file);
        assert.equal(new WebAssembly.Instance(new WebAssembly.Module(single)).exports.run(3),29);
        assert.equal(link(unpack(single)).MAIN.run(0),19);
        const inputs = ['PARTS=examples/abi/parts.tw','MAIN=examples/abi/combine.tw'];
        build(...inputs);
        const bytes = fs.readFileSync(file), units = unpack(bytes);
        assert.deepEqual(Object.keys(units),['PARTS','MAIN']);
        assert.deepEqual(units.PARTS.interface.exports[0].results,[0,0]);
        assert.equal(link(units).MAIN.run(40),42);
        build(...inputs);
        assert.ok(bytes.equals(fs.readFileSync(file)));
        assert.deepEqual(fs.readdirSync(dir),['combined.wasm']);
        assert.throws(()=>build('MAIN=examples/abi/combine.tw'));
        assert.ok(bytes.equals(fs.readFileSync(file)));
        const bad = path.join(dir,'bad.tw');
        fs.writeFileSync(bad,'export fn run(n:i32)->i32 {return unknown}');
        assert.throws(()=>build(bad));
        assert.ok(bytes.equals(fs.readFileSync(file)));
        units.MAIN.wasm[8] ^= 1;
        assert.throws(()=>link(units),/stale interface/);
    } finally { fs.rmSync(dir,{recursive:true}); }
});

test('public interfaces retain signed defaults, wide values and packed records',{skip},()=>{
    const {link} = require('../compiler/link');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(),'tw default '));
    const src = path.join(dir,'provider.tw'), file = path.join(dir,'provider.wasm');
    try {
        fs.writeFileSync(src,'edition 0.9\nframes area32 auto\nstruct R{v:u8}\n'+
            'export area32 fn f(x:i32=-7,w:u64=5u64,r:R=R{v:2})->(u64,R){return w,r}');
        execFileSync(tool,['--make','--wasm',file,'P='+src],{cwd:root});
        const bytes = fs.readFileSync(file), mod = new WebAssembly.Module(bytes);
        const [desc] = WebAssembly.Module.customSections(mod,'tw.interface');
        const info = JSON.parse(Buffer.from(desc));
        assert.equal(info.unit,'P');
        const expected = c.compileUnit('P',fs.readFileSync(src),modules);
        assert.deepEqual(info.exports[0].sourceParams,expected.interface.exports[0].sourceParams);
        assert.ok(bytes.subarray(0,info.wasmBytes).equals(expected.wasm));
        assert.ok(link({P:{interface:info,wasm:expected.wasm}}).P.f);
    } finally { fs.rmSync(dir,{recursive:true}); }
});

const apps = tool ? {wc:load('wc'),cat:load('cat'),sort:load('sort'),grep:load('grep'),tail:load('tail'),tee:load('tee'),cp:load('cp'),uniq:load('uniq'),cut:load('cut'),ls:load('ls'),find:load('find'),mkdir:load('mkdir')} : {};

// files maps a name to bytes, or to {data,failAt,closeFails}. outputs does the
// same for created files, with {limit,closeFails,refuse}, and collects results.
function run(app,args,{input='',files={},outputs={},directories=[],failAt=Infinity,read=4096,write=4096,limit=Infinity}={}) {
    const data = Buffer.from(input), out = [], err = [], closed = [], events = [];
    let pos = 0, written = 0;
    const ids = new Map();
    function info(name,file) {
        if (!ids.has(name)) ids.set(name,ids.size+1);
        return {kind:1,dev:1,ino:file.id ?? ids.get(name)};
    }
    const io = {
        stat(p) {
            const name = p.toString();
            if (directories.includes(name)) return {kind:2,dev:2,ino:5};
            return files[name] ? info(name,files[name]) : null;
        },
        openUpdate(p) {
            const name = p.toString(), file = outputs[name] ??= {};
            if (file.refuse) return null;
            events.push('update '+name);
            let at = 0;
            return {
                stat(){
                    if (file.statFails) throw Object.assign(Error('stat'),{code:'EIO'});
                    return info(name,file);
                },
                truncate(){
                    if (file.resetFails) return false;
                    events.push('truncate '+name);
                    file.data = '';
                },
                write(b) {
                    const n = Math.min(b.length,write,(file.limit ?? Infinity)-at);
                    if (n<=0) return -1;
                    file.data += Buffer.from(b.subarray(0,n)).toString('latin1');
                    at += n;
                    return n;
                },
                close() {
                    events.push('close '+name);
                    if (file.closeFails) throw Object.assign(Error('close'),{code:'EIO'});
                }
            };
        },
        open(p) {
            const name = p.toString();
            if (!Object.hasOwn(files,name)) return null;
            const file = Buffer.isBuffer(files[name]) || typeof files[name]==='string' ? {data:files[name]} : files[name];
            const bytes = Buffer.from(file.data);
            let at = 0;
            return {
                stat(){ return info(name,file); },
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
        create(p,append) {
            const name = p.toString(), file = outputs[name] ??= {};
            if (file.refuse) return null;
            assert.equal(typeof append,'boolean');
            events.push('create '+name);
            if (!append || !file.data) file.data = '';
            let at = 0;
            return {
                write(b) {
                    const n = Math.min(b.length,write,(file.limit ?? Infinity)-at);
                    if (n<=0) return -1;
                    file.data += Buffer.from(b.subarray(0,n)).toString('latin1');
                    at += n;
                    return n;
                },
                close() {
                    events.push('close '+name);
                    if (file.closeFails) throw Object.assign(Error('close'),{code:'EIO'});
                }
            };
        },
        read(b) {
            events.push('read');
            if (read<0 || pos>=failAt) return -1;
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
    return {status,out:Buffer.concat(out).toString('latin1'),err:Buffer.from(err).toString(),closed,events};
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

const outputError = name=>'twbox: '+name+': output error\n';
const written = outputs=>Object.fromEntries(Object.entries(outputs).map(([k,f])=>[k,f.data]));
const reads = got=>got.events.filter(e=>e==='read').length;
const closes = got=>got.events.filter(e=>e.startsWith('close ')).map(e=>e.slice(6));

test('tee sends the same bytes everywhere for any transfer size',{skip},()=>{
    const data = Buffer.from(Array.from({length:20011},(_,i)=>(i*i>>3)&255)), text = data.toString('latin1');
    for (const [read,write] of [[1,1],[1031,73],[4096,4095],[4096,4096]]) {
        const outputs = {b:{data:'old'}};
        const got = run('tee',['a','b','-'],{input:data,outputs,read,write});
        same(got,0,text);
        assert.deepEqual(written(outputs),{b:text,a:text,'-':text});
        assert.deepEqual(closes(got),['a','b','-']);
    }
    for (const args of [['-a'],['-aa'],['-a','-a']]) {
        const outputs = {b:{data:'old '}};
        same(run('tee',[...args,'b','new'],{input:'more',outputs}),0,'more');
        assert.deepEqual(written(outputs),{b:'old more',new:'more'});
    }
    const outputs = {};
    same(run('tee',['--','-a','x'],{outputs}),0,'');
    assert.deepEqual(written(outputs),{'-a':'',x:''});
    same(run('tee',[],{input:'only stdout'}),0,'only stdout');
});

test('tee drops each failed output once and keeps the others whole',{skip},()=>{
    const input = 'x'.repeat(9000)+'end';
    for (const limit of [0,1,4095,4096,4097,9002]) for (const closeFails of [false,true]) {
        const outputs = {a:{},full:{limit,closeFails},z:{}};
        const got = run('tee',['a','full','z'],{input,outputs});
        same(got,1,input,outputError('full'));
        assert.deepEqual(written(outputs),{a:input,full:input.slice(0,limit),z:input});
        assert.deepEqual(closes(got).sort(),['a','full','z']);
    }
    let outputs = {no:{refuse:true},shut:{closeFails:true},z:{}};
    let got = run('tee',['no','shut','z'],{input,outputs});
    same(got,1,input,outputError('no')+outputError('shut'));
    assert.deepEqual(written(outputs),{no:undefined,shut:input,z:input});
    assert.deepEqual(closes(got),['shut','z']);
    // Stdout is one more output. The files still receive everything.
    for (const limit of [0,1,4096,9002]) {
        outputs = {};
        same(run('tee',['a'],{input,outputs,limit}),1,input.slice(0,limit),'twbox: I/O error\n');
        assert.deepEqual(written(outputs),{a:input});
    }
    // Two failures on one chunk are both named, after both were attempted.
    outputs = {a:{limit:0},b:{limit:0},c:{}};
    same(run('tee',['a','b','c'],{input,outputs}),1,input,outputError('a')+outputError('b'));
    assert.equal(outputs.c.data,input);
    // Nothing is left to feed, so stop reading.
    got = run('tee',['a'],{input,outputs:{a:{limit:0}},limit:0});
    same(got,1,'','twbox: I/O error\n'+outputError('a'));
    assert.equal(reads(got),1);
});

test('tee keeps what it read before an input failure',{skip},()=>{
    const outputs = {a:{},b:{}};
    const got = run('tee',['a','b'],{input:'abcdef',read:2,failAt:4,outputs});
    same(got,1,'abcd','twbox: I/O error\n');
    assert.deepEqual(written(outputs),{a:'abcd',b:'abcd'});
    assert.deepEqual(closes(got),['a','b']);
});

test('tee checks every argument before opening a file',{skip},()=>{
    const usage = 'twbox: invalid arguments\n';
    for (const args of [['-x','a'],['-ax','a'],['--append','a'],['a','b','n'.repeat(65476)],['a','n'.repeat(65537)]]) {
        const outputs = {a:{data:'precious'}}, got = run('tee',args,{input:'x',outputs});
        same(got,2,'',usage);
        assert.deepEqual(got.events,[]);
        assert.deepEqual(written(outputs),{a:'precious'});
    }
    // The names together outgrow the initial memory.
    const names = ['p','q','r','s','t'].map((c,i)=>c.repeat(65475-i)), outputs = {};
    same(run('tee',names,{input:'x',outputs}),0,'x');
    assert.deepEqual(Object.keys(outputs),names);
    const long = {[names[0]]:{limit:0}};
    same(run('tee',[names[0]],{input:'x',outputs:long}),1,'x',outputError(names[0]));
    // Every operand gets its own handle, even a repeated one.
    const many = Array.from({length:300},(_,i)=>'f'+i), all = {};
    const got = run('tee',many,{input:'y',outputs:all});
    same(got,0,'y');
    assert.deepEqual(closes(got),many);
});

// One set of names for reading and writing. Truncation is immediate, so a
// destination opened over its own source would lose the bytes.
function copying(args,disk,{refuse=[],limits={},options={}}={}) {
    const files = {}, outputs = {};
    for (const [name,data] of Object.entries(disk)) {
        files[name] = typeof data==='string' ? {data} : data;
        outputs[name] = files[name];
    }
    for (const name of refuse) outputs[name] = {refuse:true};
    for (const [name,limit] of Object.entries(limits)) outputs[name] = Object.assign(files[name] ?? {},{limit});
    const got = run('cp',args,{files,outputs,directories:['d','/'],...options});
    return {...got,created:got.events.filter(e=>e.startsWith('truncate ')).map(e=>e.slice(9)),outputs};
}

test('cp compares open file identities and streams each source once',{skip},()=>{
    const text = Buffer.from(Array.from({length:9001},(_,i)=>(i*i>>3)&255)).toString('latin1');
    const bytes = Buffer.from(text,'latin1');
    for (const [read,write] of [[1,4096],[7,3],[4095,4096],[4096,4096]]) {
        let got = copying(['a','new'],{a:{data:bytes}},{options:{read,write}});
        same(got,0,'');
        assert.equal(got.outputs.new.data,text);
        // Distinct files with equal bytes still copy without reading the destination.
        got = copying(['a','b'],{a:{data:bytes},b:{data:bytes}},{options:{read,write}});
        same(got,0,'');
        assert.deepEqual(got.created,['b']);
        assert.deepEqual(got.closed,['a']);
        for (const other of [bytes.subarray(0,9000),Buffer.concat([bytes,Buffer.from('x')]),Buffer.from(bytes).fill(1,9000),
                Buffer.from(bytes).fill(1,4096,4097),Buffer.alloc(0)]) {
            got = copying(['a','b'],{a:{data:bytes},b:{data:other}},{options:{read,write}});
            same(got,0,'');
            assert.deepEqual(got.created,['b']);
            assert.equal(got.outputs.b.data,text);
        }
    }
    same(copying(['a','a'],{a:'self'}),0,'');
    assert.deepEqual(copying(['a','a'],{a:'self'}).created,[]);
});

test('cp never opens a destination after an unreadable source',{skip},()=>{
    const disk = {b:'keep',bad:{data:'abc',failAt:0}};
    for (const from of ['gone','bad']) for (const to of ['b','new']) {
        const got = copying([from,to],disk);
        same(got,1,'',inputError(from));
        assert.deepEqual(got.created,[]);
    }
    // A later failure leaves the prefix already written.
    let got = copying(['late','b'],{b:'0123456789',late:{data:'0123456789',failAt:4}},{options:{read:4}});
    same(got,1,'',inputError('late'));
    assert.deepEqual(got.created,['b']);
    assert.equal(got.outputs.b.data,'0123');
    got = copying(['late','new'],{late:{data:'0123456789',failAt:4}},{options:{read:4}});
    same(got,1,'',inputError('late'));
    assert.equal(got.outputs.new.data,'0123');
    for (const error of ['statFails','resetFails']) {
        got = copying(['a','b'],{a:'new',b:{data:'keep',[error]:true}});
        same(got,1,'',outputError('b'));
        assert.deepEqual(got.created,[]);
        assert.equal(got.outputs.b.data,'keep');
        assert.ok(got.events.includes('close b'));
    }
    // Distinct names with the same full 128-bit file ID.
    const id = (1n<<110n)+3n;
    got = copying(['a','b'],{a:{data:'self',id},b:{data:'self',id}});
    same(got,0,'');
    assert.deepEqual(got.created,[]);
    got = copying(['a','b'],{a:{data:'new',id},b:{data:'old',id:3n}});
    same(got,0,'');
    assert.equal(got.outputs.b.data,'new');
});

test('cp recognizes a directory and names what failed',{skip},()=>{
    const disk = {'x/a':'one',b:'two'};
    let got = copying(['x/a','d'],disk,{refuse:['d']});
    same(got,0,'');
    assert.deepEqual(got.created,['d/a']);
    got = copying(['x/a','b','gone','d/'],disk,{limits:{'d/a':1}});
    same(got,1,'',outputError('d/a')+inputError('gone'));
    assert.deepEqual([got.outputs['d/a'].data,got.outputs['d/b'].data],['o','two']);
    same(copying(['b','d'],disk,{refuse:['d','d/b']}),1,'',outputError('d/b'));
    same(copying(['b','/'],disk),0,'');
    assert.deepEqual(copying(['b','/'],disk).created,['/b']);
    // An empty destination is not the root directory.
    got = copying(['b',''],disk);
    same(got,1,'',outputError(''));
    assert.deepEqual(got.created,[]);
    got = copying(['b','new'],disk,{limits:{new:3},options:{write:2}});
    same(got,0,'');
    got = run('cp',['b','new'],{files:{b:'two'},outputs:{new:{closeFails:true}}});
    same(got,1,'',outputError('new'));
    // Only the basename has to fit next to the destination directory.
    const long = 'n'.repeat(40000);
    const src = long+'/a', dir = 'd'.repeat(40000)+'/';
    got = copying([src,dir],{[src]:'data'});
    same(got,0,'');
    assert.equal(got.outputs[dir+'a'].data,'data');
    same(copying([long,dir],{[long]:'x'}),1,'','twbox: I/O error\n');
});

test('uniq output does not depend on transfer sizes',{skip},()=>{
    const lines = Array.from({length:4000},(_,i)=>'k'.repeat((i>>2)%37)+(i*i%7<3 ? 'a' : 'b'));
    lines.splice(1000,0,...Array(3).fill('w'.repeat(9000)),'w'.repeat(8999)+'x');
    const runs = [];
    for (const x of lines) if (runs.at(-1)?.[0]===x) runs.at(-1)[1]++; else runs.push([x,1]);
    const text = (keep,count)=>runs.filter(([,n])=>keep(n)).map(([x,n])=>(count ? String(n).padStart(7)+' ' : '')+x+'\n').join('');
    for (const [read,write] of [[1,4096],[3,1],[4095,4095],[4096,4096]]) {
        const input = lines.join('\n');
        same(run('uniq',['-c'],{input,read,write}),0,text(()=>true,true));
        same(run('uniq',['-d'],{input,read,write}),0,text(n=>n>1));
        same(run('uniq',['-u'],{input,read,write}),0,text(n=>n===1));
    }
});

test('uniq reports failures once and keeps finished runs',{skip},()=>{
    const files = {late:{data:'a\na\nb\nb\nb\n',failAt:7},shut:{data:'a\na\n',closeFails:true}};
    // The run cut short by the failure is not reported.
    let got = run('uniq',['-c','late'],{files,read:1});
    same(got,1,'      2 a\n',inputError('late'));
    assert.deepEqual(got.closed,['late']);
    got = run('uniq',['shut'],{files});
    same(got,1,'a\n',inputError('shut'));
    assert.deepEqual(got.closed,['shut']);
    same(run('uniq',[],{read:-1}),1,'','twbox: I/O error\n');
    for (let limit=0;limit<4;limit++) {
        got = run('uniq',['a'],{files:{a:'x\nx\ny'},limit});
        same(got,1,'x\ny\n'.slice(0,limit),'twbox: I/O error\n');
        assert.deepEqual(got.closed,['a']);
    }
});

test('cut splits characters and delimiters across any reads',{skip},()=>{
    const rows = Array.from({length:900},(_,i)=>['k'+i,'\u6f22'.repeat(i%4)+'x','\u00e9\u{1f600}'+i%7]);
    for (const [read,write] of [[1,1],[2,4096],[3,5],[4095,4095],[4096,4096]]) {
        const input = rows.map(r=>r.join('\u20ac')).join('\n');
        const want = f=>Buffer.from(rows.map(f).join('\n')+'\n').toString('latin1');
        same(run('cut',['-d\u20ac','-f2'],{input,read,write}),0,want(r=>r[1]));
        same(run('cut',['-f','3,1','-d','\u20ac'],{input,read,write}),0,want(r=>r[0]+'\u20ac'+r[2]));
        same(run('cut',['-c4-6'],{input,read,write}),0,want(r=>[...r.join('\u20ac')].slice(3,6).join('')));
    }
});

test('cut reports failures once and keeps finished lines',{skip},()=>{
    const files = {a:'12\n34\n',late:{data:'56\n78\n',failAt:4},shut:{data:'90\n',closeFails:true},z:'ab'};
    const got = run('cut',['-b2','a','gone','late','shut','z'],{files,read:1});
    same(got,1,'2\n4\n6\n0\nb\n',['gone','late','shut'].map(inputError).join(''));
    assert.deepEqual(got.closed,['a','late','shut','z']);
    same(run('cut',['-b1'],{read:-1}),1,'','twbox: I/O error\n');
    for (let limit=0;limit<4;limit++) {
        const cut = run('cut',['-b2','a','z'],{files,limit});
        same(cut,1,'2\n4\n'.slice(0,limit),'twbox: I/O error\n');
        assert.deepEqual(cut.closed,['a']);
    }
});

// A small disk that can refuse any one operation, or every write from one on.
// Names in links share one file, so writing through either changes both.
function onDisk(app,args,names,{input='',failAt=Infinity,full=Infinity,read=4096,swap=false,short=false}={}) {
    const disk = new Map(), ops = [];
    for (const [name,data] of Object.entries(names)) disk.set(name.split('=')[0],{data:Buffer.from(data)});
    for (const name of Object.keys(names)) if (name.includes('=')) for (const x of name.split('=')) disk.set(x,disk.get(name.split('=')[0]));
    const ids = new Map(), id = f=>ids.get(f) ?? (ids.set(f,ids.size+1),ids.get(f));
    const fail = code=>{ throw Object.assign(Error(code),{code}); };
    function step(op,name) {
        ops.push(op+' '+name);
        if (ops.length-1===failAt) fail('EIO');
    }
    function handle(name,file,writable) {
        let at = 0;
        return {
            stat() { step('info',name); return {kind:name==='null' ? 3 : 1,dev:1,ino:id(file),size:file.data.length}; },
            read(b) {
                step('read',name);
                if (short && name.includes('.twbox-') && at>0) return 0;
                const n = file.data.copy(b,0,at,at+Math.min(read,b.length));
                at += n;
                return n;
            },
            write(b) {
                assert.ok(writable);
                // Results pass only through files nobody else can open.
                assert.ok(file.private || !name.includes('.twbox-'),name);
                step('write',name);
                if (ops.filter(x=>x.startsWith('write')).length>full) fail('ENOSPC');
                file.data = Buffer.concat([file.data.subarray(0,at),b,file.data.subarray(at+b.length)]);
                at += b.length;
                // Someone else moves the temporary file and takes its name.
                if (swap && name.includes('.twbox-')) disk.set(name,{data:Buffer.from('decoy')});
                return b.length;
            },
            rewind() { step('rewind',name); at = 0; },
            truncate() { step('truncate',name); file.data = Buffer.alloc(0); at = 0; },
            close() { step('close',name); }
        };
    }
    const err = [], out = [];
    let pos = 0;
    const io = {
        open(p) { step('open',p); return disk.has(p.toString()) ? handle(p.toString(),disk.get(p.toString()),false) : null; },
        openUpdate(p) {
            step('update',p);
            const name = p.toString();
            if (!disk.has(name)) disk.set(name,{data:Buffer.alloc(0)});
            return handle(name,disk.get(name),true);
        },
        statLink(p) {
            step('stat',p);
            const file = disk.get(p.toString());
            return file ? {kind:1,dev:1,ino:id(file),size:file.data.length} : null;
        },
        createPrivate(p) {
            step('private',p);
            const name = p.toString();
            if (disk.has(name)) fail('EEXIST');
            disk.set(name,{data:Buffer.alloc(0),private:true});
            return handle(name,disk.get(name),true);
        },
        createExclusive(p) {
            step('create',p);
            const name = p.toString();
            if (disk.has(name)) fail('EEXIST');
            disk.set(name,{data:Buffer.alloc(0)});
            return handle(name,disk.get(name),true);
        },
        remove(p) { step('remove',p); if (!disk.delete(p.toString())) fail('ENOENT'); },
        read(b) { const n = Buffer.from(input).copy(b,0,pos,pos+b.length); pos += n; return n; },
        write(b) { out.push(Buffer.from(b)); return b.length; },
        error(b) { err.push(b[0]); return 1; }
    };
    const status = execute.units(apps[app],args,io);
    const files = Object.fromEntries([...disk].map(([k,f])=>[k,f.data.toString('latin1')]));
    return {status,files,ops,err:Buffer.from(err).toString(),out:Buffer.concat(out).toString('latin1')};
}

const manyLines = Array.from({length:900},(_,i)=>'line '+(i*7919%450>>1)+'\n').join('');
const sortedLines = manyLines.split('\n').slice(0,-1).sort().map(x=>x+'\n').join('');
const uniqLines = sortedLines.split('\n').filter((x,i,a)=>x && x!==a[i-1]).map(x=>x+'\n').join('');
const placements = [
    ['sort',['-o','x','x'],{x:manyLines},'x',sortedLines],
    ['sort',['-o','d/new','x'],{x:manyLines},'d/new',sortedLines],
    ['sort',['-o','y','x','y'],{x:manyLines.slice(0,3500),y:manyLines.slice(3500)},'y',null],
    ['uniq',['x','x'],{x:sortedLines},'x',uniqLines],
    ['uniq',['x','new'],{x:sortedLines},'new',uniqLines],
    ['uniq',['x','link'],{'x=link':sortedLines},'link',uniqLines],
];

test('sort and uniq can write over their own input',{skip},()=>{
    for (const [app,args,names,to,want] of placements) for (const read of [1000,4096]) {
        const got = onDisk(app,args,names,{read});
        assert.deepEqual([got.status,got.err,got.out],[0,'',''],args.join(' '));
        if (want!==null) assert.equal(got.files[to],want);
        // No temporary file remains, and links still share one file.
        assert.ok(!Object.keys(got.files).some(x=>x.includes('.twbox-')));
        if ('link' in got.files) assert.equal(got.files.x,want);
    }
    // Temporary names already in use are somebody else's.
    const busy = {x:'b\na\n','./.twbox-00':'mine','./.twbox-01':'also mine'};
    let got = onDisk('sort',['-o','x','x'],busy);
    assert.deepEqual([got.status,got.files],[0,{...busy,x:'a\nb\n'}]);
    const all = {x:'b\na\n'};
    for (let i=0;i<100;i++) all['./.twbox-'+String(i).padStart(2,'0')] = 'busy';
    got = onDisk('sort',['-o','x','x'],all);
    assert.deepEqual([got.status,got.err,got.files],[0,'',{...all,x:'a\nb\n'}]);
    const longName = 'n'.repeat(5000);
    got = onDisk('sort',['-o',longName,'x'],{x:'b\na\n',[longName]:'old'});
    assert.equal(got.status,0);
    assert.equal(got.files[longName],'a\nb\n');
    // A device gets the bytes directly.
    got = onDisk('sort',['-o','null','x'],{x:'b\na\n',null:''});
    assert.equal(got.status,0);
    assert.ok(!got.ops.some(x=>/twbox|truncate/.test(x)));
    got = onDisk('uniq',['x','-'],{x:'b\nb\n'});
    assert.deepEqual([got.status,got.out,got.files],[0,'b\n',{x:'b\nb\n'}]);
});

test('a replaced temporary name is neither trusted nor removed',{skip},()=>{
    for (const [app,args,names,to] of placements) {
        const clean = onDisk(app,args,names);
        if (!clean.ops.some(x=>x.startsWith('private'))) continue;
        let got = onDisk(app,args,names,{swap:true});
        assert.deepEqual([got.status,got.err],[0,'']);
        const {'./.twbox-00':decoy,...rest} = got.files;
        assert.equal(decoy,'decoy');
        assert.deepEqual(rest,clean.files);
        // When the final copy fails, the decoy is not called the result.
        got = onDisk(app,args,names,{swap:true,failAt:clean.ops.findIndex(x=>x==='write '+to)});
        assert.deepEqual([got.status,got.err],[1,outputError(to)]);
        assert.equal(got.files['./.twbox-00'],'decoy');
    }
});

test('a result that reads back short is kept and reported',{skip},()=>{
    const got = onDisk('uniq',['x','x'],{x:sortedLines+'more\n'.padStart(5000,'m')},{short:true});
    const kept = './.twbox-00', want = uniqLines+'more\n'.padStart(5000,'m');
    assert.deepEqual([got.status,got.err],[1,'twbox: '+kept+': complete result kept here\n'+outputError('x')]);
    assert.equal(got.files[kept],want);
});

test('no single failure loses the old contents and the new',{skip},()=>{
    for (const [app,args,names,to] of placements) {
        const clean = onDisk(app,args,names), before = onDisk('cat',[],names).files;
        const count = clean.ops.length;
        assert.ok(count>5);
        for (const [key,limit] of [['failAt',count],['full',clean.ops.filter(x=>x.startsWith('write')).length]]) for (let k=0;k<limit;k++) {
            const got = onDisk(app,args,names,{[key]:k}), what = `${app} ${args.join(' ')} ${key} ${k}: ${got.ops.at(-1)}`;
            const extra = Object.keys(got.files).filter(x=>x.includes('.twbox-'));
            if (got.status===0) {
                // The result is in place. At worst a temporary file remains.
                assert.equal(got.files[to],clean.files[to],what);
                assert.ok(key==='failAt' && got.ops.slice(0,k).includes('close '+to),what);
                continue;
            }
            assert.equal(got.status,1,what);
            assert.ok(got.err.length>0,what);
            const kept = extra.find(x=>got.err.includes('twbox: '+x+': complete result kept here\n'));
            if (kept) {
                assert.equal(got.files[kept],clean.files[to],what);
                continue;
            }
            assert.deepEqual(extra,[],what);
            assert.deepEqual(got.files,before,what);
        }
    }
});

// A tree is an object for a directory, a number for a file of that size and
// null for a link, which nothing may open.
function listing(args,tree,{failAt=Infinity,limit=Infinity,app='ls'}={}) {
    const ops = [], out = [], err = [], ids = new Map();
    let written = 0;
    function find(p) {
        const trail = [tree];
        for (const x of p.toString().split('/')) {
            if (x==='..') { if (trail.length>1) trail.pop(); }
            else if (x && x!=='.') trail.push(trail.at(-1)?.[x]);
        }
        return trail.at(-1);
    }
    function step(op,p) {
        ops.push(op+' '+p);
        if (ops.length-1===failAt) throw Object.assign(Error(op),{code:'EACCES'});
    }
    const io = {
        statLink(p) {
            step('stat',p);
            const node = find(p);
            if (node===undefined) return null;
            if (node===null) return {kind:4,dev:1,ino:999,mode:0o120777,size:1,mtimeNs:-1n};
            if (!ids.has(node) || typeof node!=='object') ids.set(node,ids.size+1);
            return {kind:typeof node==='object' ? 2 : 1,dev:1,ino:ids.get(node),mode:0o644+(typeof node==='object' ? 0o40000 : 0o100000),
                size:typeof node==='object' ? 0 : node,mtimeNs:-1n};
        },
        openDir(p) {
            step('open',p);
            assert.notEqual(find(p),null,'opened a link');
            const names = Object.keys(find(p)).reverse();
            return {read(){ step('next',p); return names.pop() ?? null; },close(){ step('close',p); }};
        },
        write(b) {
            if (written>=limit) return -1;
            const n = Math.min(b.length,limit-written);
            out.push(Buffer.from(b.subarray(0,n)));
            written += n;
            return n;
        },
        error(b) { err.push(b[0]); return 1; }
    };
    const status = execute.units(apps[app],args,io);
    return {status,ops,out:Buffer.concat(out).toString(),err:Buffer.from(err).toString()};
}

test('ls lists trees, stops at loops and survives any failure',{skip},()=>{
    const tree = {b:5,a:12345,d:{y:1,x:{deep:7}},'.h':1};
    tree.d.loop = tree;
    tree.d.x.up = tree.d;
    const whole = './d:\nloop\nx\ny\n\n./d/x:\ndeep\nup\n';
    let got = listing(['-R'],tree);
    same(got,0,'.:\na\nb\nd\n\n'+whole);
    // Every directory opened is closed.
    const tally = (g,op)=>g.ops.filter(x=>x.startsWith(op+' ')).length;
    assert.equal(tally(got,'open'),tally(got,'close'));
    assert.equal(tally(listing([],tree),'stat'),1);
    got = listing(['-l','a','b'],tree);
    same(got,0,'-rw-r--r-- 12345 1969-12-31T23:59:59Z a\n-rw-r--r--     5 1969-12-31T23:59:59Z b\n');
    for (const args of [['-R'],['-laR','d','b'],['-t'],['d','a']]) {
        const clean = listing(args,tree);
        for (let k=0;k<clean.ops.length;k++) {
            const bad = listing(args,tree,{failAt:k}), what = args.join(' ')+' '+clean.ops[k];
            assert.equal(bad.status,1,what);
            assert.equal(bad.status===1,bad.err.includes(': input error\n'),what);
            // A cursor whose close failed was still consumed.
            assert.equal(tally(bad,'open')-(clean.ops[k].startsWith('open')?1:0),tally(bad,'close'),what);
        }
        for (let limit=0;limit<clean.out.length;limit++)
            same(listing(args,tree,{limit}),1,clean.out.slice(0,limit),'twbox: I/O error\n');
    }
});

test('find walks trees, passes over links and survives any failure',{skip},()=>{
    const app = 'find', tree = {b:5,a:1025,d:{y:1,out:null,x:{deep:7,'\u00e9':1}},'.h':1};
    const all = '.\n./.h\n./a\n./b\n./d\n./d/out\n./d/x\n./d/x/deep\n./d/x/\u00e9\n./d/y\n';
    const cases = [
        [[],all],
        [['b','d/out','-print'],'b\nd/out\n'],
        [['-type','l'],'./d/out\n'],
        [['-name','?'],'.\n./a\n./b\n./d\n./d/x\n./d/x/\u00e9\n./d/y\n'],
        [['-name','??'],'./.h\n'],
        [['-name','[\u00e0-\u00ff]'],'./d/x/\u00e9\n'],
        [['-size','+2k','-o','-name','x','-prune','-o','-name','*e*','-print'],''],
        [['d','-name','x','-prune','-o','-print'],'d\nd/out\nd/y\n'],
        [['-size','-6c','-type','f','-print0'],'./.h\0./b\0./d/x/\u00e9\0./d/y\0'],
        [['-size','2k'],'./a\n'],
        [['-mindepth','1','-maxdepth','1','!','(','-name','a','-o','-name','.*',')'],'./b\n./d\n']
    ];
    const tally = (g,op)=>g.ops.filter(x=>x.startsWith(op+' ')).length;
    for (const [args,want] of cases) {
        const clean = listing(args,tree,{app});
        same(clean,0,want);
        assert.equal(tally(clean,'open'),tally(clean,'close'));
        for (let k=0;k<clean.ops.length;k++) {
            const bad = listing(args,tree,{app,failAt:k}), what = args.join(' ')+' '+clean.ops[k];
            assert.equal(bad.status,1,what);
            assert.ok(bad.err.startsWith('twbox: ') && bad.err.endsWith(': input error\n'),what);
            assert.equal(tally(bad,'open')-(clean.ops[k].startsWith('open')?1:0),tally(bad,'close'),what);
            // What remains is part of the full answer, in the same order.
            let at = 0;
            const lines = want.split('\n');
            for (const line of bad.out.split('\n')) { at = lines.indexOf(line,at); assert.ok(at>=0 || args.includes('-print0'),what); at++; }
        }
        for (let limit=0;limit<want.length;limit++) {
            const cut = listing(args,tree,{app,limit});
            assert.deepEqual([cut.status,cut.err],[1,'twbox: I/O error\n']);
        }
    }
    // Nothing is examined before the whole expression is accepted.
    for (const args of [['-name'],['-bad'],['('],[')'],['(',')'],['!'],['-a','-print'],['-print','-o'],['a','-print','b'],['-type','x'],['-type','ff'],
        ['-size',''],['-size','k'],['-size','+'],['-size','1x'],['-size','1kk'],['-maxdepth','-1'],['-maxdepth','x'],['-name','[[:alpha:]]'],
        ['-delete'],['-exec','x',';'],['-L'],Array(65).fill('(').concat('-print',Array(65).fill(')'))]) {
        const got = listing(args,tree,{app});
        same(got,2,'','twbox: invalid arguments\n');
        assert.deepEqual(got.ops,[]);
    }
});

test('mkdir -p survives other processes and reports any failure',{skip},()=>{
    // race: the k-th mkdir finds that someone else has just made it.
    function make(args,{failAt=Infinity,race=Infinity,code='EACCES'}={}) {
        const made = new Set(['.','old']), ops = [], err = [];
        const clean = p=>p.toString().split('/').filter((x,i)=>x && (x!=='.' || !i)).join('/') || '.';
        const io = {
            stat(p) { return made.has(clean(p)) ? {kind:2,dev:1,ino:1} : null; },
            mkdir(p) {
                const n = clean(p), up = n.includes('/') ? n.slice(0,n.lastIndexOf('/')) : '.', k = ops.length;
                ops.push(p.toString());
                const fail = c=>{ throw Object.assign(Error(c),{code:c}); };
                if (k===failAt) fail(code);
                if (made.has(n)) fail('EEXIST');
                if (!made.has(up)) fail('ENOENT');
                made.add(n);
                if (k===race) fail('EEXIST');
            },
            error(b) { err.push(b[0]); return 1; }
        };
        const status = execute.units(apps.mkdir,args,io);
        return {status,ops,made:[...made].sort(),err:Buffer.from(err).toString()};
    }
    const args = ['-p','old/a/b//c'], clean = make(args), whole = ['.','old','old/a','old/a/b','old/a/b/c'];
    assert.deepEqual([clean.status,clean.made,clean.err],[0,whole,'']);
    assert.deepEqual(clean.ops,['old/a/b//c','old/a/b','old/a','old/a/b','old/a/b//c']);
    for (let k=0;k<clean.ops.length;k++) {
        const raced = make(args,{race:k});
        assert.deepEqual([raced.status,raced.made,raced.err],[0,whole,'']);
        for (const code of ['EACCES','ENOSPC','EEXIST','ENOENT']) {
            const bad = make(args,{failAt:k,code}), what = code+' '+k;
            // ENOENT on the way up is the normal answer.
            if (code==='ENOENT' && k<2) { assert.equal(bad.status,0,what); continue; }
            if (bad.status===0) { assert.deepEqual(bad.made,whole,what); continue; }
            assert.equal(bad.status,1,what);
            assert.ok(bad.err.startsWith('twbox: '+clean.ops[k]+': '),what+bad.err);
        }
    }
    // Existing directories are accepted whatever the host answers.
    assert.deepEqual(make(['-p','old'],{failAt:0}).status,0);
    assert.deepEqual(make(['old'],{failAt:0}).err,'twbox: old: output error\n');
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

test('TWMAKE preserves product layout and keyword-only defaults in public Wasm', {skip},()=>{
    const dir=fs.mkdtempSync(path.join(os.tmpdir(),'tw-product-'));
    try {
        const header='edition 0.9\nframes area32 auto\n';
        fs.writeFileSync(path.join(dir,'options.tw'),header+
            'comptime fn square(x:i32)->i32{return x*x}\n'+
            'export area32 fn split(p:(u8,i64),*,bias:i32=square(3))->(i32,i32){'+
            'return i32(p.0)+bias,wrap32(p.1)}');
        fs.writeFileSync(path.join(dir,'main.tw'),header+'import options as opt\n'+
            'export fn run(n:i32)->i32{let p=opt.split((2,i64(n)));return p.0+p.1}');
        execFileSync(tool,['--make','--wasm','project.wasm','main.tw'],{cwd:dir});
        const units=unpack(fs.readFileSync(path.join(dir,'project.wasm')));
        const api=units.options.interface, fn=api.exports[0];
        assert.deepEqual(fn.sourceParams[1],{name:'bias',keywordOnly:true,default:9});
        assert.deepEqual(api.types[fn.params[0]].product.map(t=>api.types[t]),['u8','i64']);
        const {link}=require('../compiler/link');
        assert.equal(link(units).MAIN.run(31),42);
        api.types[fn.params[0]].product.reverse();
        assert.throws(()=>link(units),/argument 1\.0/);
    } finally { fs.rmSync(dir,{recursive:true}); }
});
