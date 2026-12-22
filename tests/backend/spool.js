const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {run} = require('../../tools/spool');
const {compile} = require('../../tools/output17');
const file = name=>path.join(process.argv[2],name);
const modules = Object.fromEntries(['twc','emit86','pack86'].map(t=>[t,compile(t)]));
const resident = (tool,input,...args)=>execFileSync(process.execPath,['tools/'+tool+'.js',...args],
    {input:fs.readFileSync(input)});
let count = 0;
function check(tool,input,expected,options={}) {
    const output = file(String(count++));
    const stats = run(tool,input,output,{guard:true,wasm:modules[tool],...options});
    assert.deepEqual(fs.readFileSync(output),expected);
    assert.equal(stats.outputBytes,expected.length);
    assert.ok(stats.guestBytes+stats.bufferBytes<=3880);
    if (options.log) assert.equal(stats.randomWrites,stats.patches);
    else assert.ok(stats.randomWrites<=stats.patches);
    if (tool==='pack86') assert.equal(stats.patches,0);
    if (tool==='emit86') assert.equal(stats.scratchBytes,options.log?3*stats.patches:0);
    for (const ext of ['.bodies','.patches']) assert.ok(!fs.existsSync(output+ext));
    if (stats.block===512) console.log(path.basename(input),options.mode||'',JSON.stringify(stats));
    return output;
}

const short = {
    ...fs,
    writeSync:(fd,b,i,n,p)=>fs.writeSync(fd,b,i,Math.min(3,n),p),
    readSync:(fd,b,i,n,p)=>fs.readSync(fd,b,i,Math.min(7,n),p),
};
for (const input of ['src/frontend/module.tw','src/backend/emit86.tw','src/backend/pack86.tw']) {
    const expected = resident('twc',input);
    const wasm = check('twc',input,expected);
    check('twc',input,expected,{block:1});
    check('twc',input,expected,{block:31,io:short});
    for (const mode of ['-O0','-Os','-Oz','-O2']) {
        const image = resident('emit86',wasm,mode);
        const raw = check('emit86',wasm,image,{mode});
        check('emit86',wasm,image,{mode,log:true});
        check('emit86',wasm,image,{mode,block:1});
        check('emit86',wasm,image,{mode,block:31,log:true,io:short});
        const exe = resident('pack86',raw);
        check('pack86',raw,exe);
        check('pack86',raw,exe,{block:1});
        check('pack86',raw,exe,{block:31,io:short});
    }
}
const far = file('far.wasm');
const image = resident('emit86',far,'-Oz');
assert.ok(image.length>32768);
for (const log of [false,true]) check('emit86',far,image,{log,block:7});

// Stress the maximum prefix of 48 definitions and all 9 arities.
const full = file('full.tw');
let text = '';
for (let i=0;i<47;i++) {
    const args = Array.from({length:i%9},(_,j)=>'a'+j+':i32').join(',');
    text += 'fn f'+i+'('+args+')->i32{return 0}\n';
}
fs.writeFileSync(full,text+'export fn run(x:i32)->i32{return x}');
check('twc',full,resident('twc',full),{block:1});

const src = 'src/frontend/module.tw', wasm = 'bootstrap/module.wasm';
const out = file('failure');
function reject(tool,input,io,pattern,log=false) {
    assert.throws(()=>run(tool,input,out,{io,log,wasm:modules[tool]}),pattern);
    for (const ext of ['','.bodies','.patches']) assert.ok(!fs.existsSync(out+ext));
}
for (const [tool,input,log] of [['twc',src,false],['emit86',wasm,true],['emit86',wasm,false],
                                 ['pack86','tests/fixtures/module86d.bin',false]]) {
    let writes = 0;
    reject(tool,input,{...fs,writeSync(...args) {
        if (++writes===3) throw Error('ENOSPC');
        return fs.writeSync(...args);
    }},/ENOSPC/,log);
    reject(tool,input,{...fs,writeSync:()=>0},/Short write/,log);
    reject(tool,input,{...fs,closeSync(fd) {
        fs.closeSync(fd);
        throw Error('close failed');
    }},/close failed/,log);
    if (tool==='twc'||log) reject(tool,input,{...fs,readSync(fd,b,i,n,p) {
        return p===null ? fs.readSync(fd,b,i,n,p) : 0;
    }},/Truncated scratch/,log);
}
// Fail while copying the spool to the final output and during patch replay.
for (const [tool,input,log] of [['twc',src,false],['emit86',wasm,true]]) {
    let replay = false;
    reject(tool,input,{...fs,readSync(fd,b,i,n,p) {
        if (p!==null) replay = true;
        return fs.readSync(fd,b,i,n,p);
    },writeSync(...args) {
        if (replay) throw Error('ENOSPC');
        return fs.writeSync(...args);
    }},/ENOSPC/,log);
}
const huge = file('huge.tw');
fs.writeFileSync(huge,'export fn run(x:i32)->i32{'+ 'x=x+1 '.repeat(10000)+'return x}');
reject('twc',huge,fs,/twc error 6 /);
const bad = file('bad.wasm');
fs.writeFileSync(bad,fs.readFileSync(wasm).subarray(0,-1));
reject('emit86',bad,fs,/emit86 error/);
fs.writeFileSync(out+'.bodies','keep');
assert.throws(()=>run('twc',src,out,{wasm:modules.twc}),/EEXIST/);
assert.equal(fs.readFileSync(out+'.bodies','utf8'),'keep');
assert.ok(!fs.existsSync(out));
fs.writeFileSync(out,'keep');
assert.throws(()=>run('twc',src,out,{wasm:modules.twc}),/EEXIST/);
assert.equal(fs.readFileSync(out,'utf8'),'keep');
