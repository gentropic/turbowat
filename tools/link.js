// Native graph linker. Map records go to stderr and binary code to stdout.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {bind,recordStore} = require('../compiler/host');
const records = recordStore();
const plan = fs.readFileSync(0), width = Number(process.argv[3]);
// Keep the bootstrap's raw streaming path. Typed builds validate the
// whole graph before emission and feed the linker exactly those bytes.
const elf = process.argv.includes('--elf64');
const pe = process.argv.includes('--pe64');
if (pe && elf) throw Error('Choose one executable format');
const x64 = elf || pe || process.argv.includes('--x86-64');
// The DOS kit always links freshly built raw units. Collect the near
// emitter's numeric events directly instead of reparsing diagnostics.
const kit = process.argv.includes('--dos-kit');
const starts = [], calls = [];
let bridge;
function checkedInputs() {
    const names = plan.toString('latin1').split(/\r?\n/);
    if (names.at(-1)==='') names.pop();
    const paths = names.map(line=>line.replace(/^=/,''));
    const typed = x64 || process.argv.includes('--typed');
    // Only the near linker consumes DOS filenames. An x64 line can
    // explicitly bind a logical import name to a local artifact stem.
    const entries = paths.map(line=>{
        if (!x64) return /^[A-Z0-9_]{1,8}$/.test(line) ? [line] : null;
        // Quoted names follow the source import grammar. Only the stem
        // ever reaches the filesystem, including on Windows.
        const match = /^(?:"([\x20-\x21\x23-\x5b\x5d-\x7e]+)"=|([A-Za-z0-9_]+)=)?([A-Za-z0-9_]+)$/.exec(line);
        if (!match) return null;
        const [,quoted,alias,stem] = match;
        if (process.platform==='win32' && /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i.test(stem)) return null;
        return [quoted || alias || stem,stem];
    });
    if (!entries.length || entries.includes(null)) {
        if (typed) throw Error('Invalid typed unit plan');
        return;
    }
    if (!typed && !paths.some(name=>fs.existsSync(name+'.WAS.twi'))) return;
    const specs = Object.create(null);
    for (const [name,stem=name] of entries) {
        if (specs[name]) throw Error('Duplicate unit '+name);
        const file = stem+'.WAS';
        specs[name] = {wasm:fs.readFileSync(file),interface:JSON.parse(fs.readFileSync(file+'.twi','utf8'))};
    }
    const checked = require('../compiler/interface').checkUnits(new Map(entries.map(([name])=>[name,specs[name]])));
    if (x64) {
        if ((elf || pe) && process.argv.includes('--gnu-reference')) throw Error('GNU reference supports raw code only');
        const link = process.argv.includes('--gnu-reference') ? require('../tests/area64-gnu') : require('./area64');
        return link(checked,specs,fs.readFileSync(process.argv[2]),pe ? 'pe' : elf ? 'elf' : 'raw');
    }
    if (Array.from(checked.values()).some(unit=>unit.frameBytes)) {
        for (const name of paths) {
            const {min,max} = specs[name].interface.memory;
            if (min!==2 || max!==2) throw Error(name+': 8086 near linking requires two fixed pages');
        }
        const link = process.argv.includes('--gnu-reference') ? require('../tests/area86-gnu') : require('./area86');
        bridge = link(checked);
    }
    return specs;
}
const checked = kit ? undefined : checkedInputs();
if (x64) return fs.writeFileSync(1,checked);
const wasm = bind(fs.readFileSync(process.argv[2]),['refill','write']);
const grow = kit && process.argv[4]==='grow';
const capacity = grow ? 0x7fffffff-2912 : Number(process.argv[4]==='--typed' ? 65535 : process.argv[4] || 65535);
let out = Buffer.alloc(grow ? 65536 : capacity);
let i=0, fd, pos;

function refill(n) {
    if (n===-1) {
        assert.equal(fd,undefined);
        return i===plan.length ? -1 : plan[i++];
    }
    if (n===0) {
        assert.equal(fd,undefined);
        const file = mem.toString('ascii',2656,mem.indexOf(0,2656));
        assert.match(file,/^[A-Z0-9_]{1,8}\.WAS$/);
        if (checked) {
            fd = checked[file.slice(0,-4)].wasm;
            pos = 0;
            return 0;
        }
        try { fd = fs.openSync(file,'r'); } catch { return -1; }
        return 0;
    }
    assert.notEqual(fd,undefined);
    if (n===-2) {
        if (!checked) fs.closeSync(fd);
        fd = undefined;
        return 0;
    }
    assert(n>0 && n<=256);
    if (checked) {
        const got = fd.copy(mem,2656,pos,pos+Math.min(width,n));
        pos += got;
        return got;
    }
    const got = fs.readSync(fd,mem,2656,Math.min(width,n),null);
    return got;
}
function write(p,b) {
    if (bridge) {
        if (p===-2) bridge.begin();
        if (p===-1) bridge.site(b-2912);
        if (p===-32) return bridge.arity(b);
        if (p===-33) return bridge.define(b,records(-4,b));
        if (p===-34) return bridge.relocate(b);
    }
    // -35 prefixes one call site. -36 closes an extended map with
    // the high word for the implicit entry call.
    if (grow && (p===-35 || p===-36)) {
        calls.push(p===-35 ? -b : b);
        return 0;
    }
    if (p<=-3) return records(p,b);
    if ((p===-1 || p===-2)) {
        if (kit) (p===-2 ? starts : calls).push(b-2912);
        else console.error(p,b-2912);
        return 0;
    }
    assert(p>=2912 && p<2912+capacity);
    if (p-2912>=out.length) {
        const next = Buffer.alloc(Math.min(capacity,2*out.length));
        out.copy(next);
        out = next;
    }
    out[p-2912]=b;
    return 0;
}
const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform:{refill,write}}).exports;
const mem = Buffer.from(memory.buffer);
[2656,2912,capacity].forEach((v,j)=>mem.writeUInt32LE(v,4*j));
const size = run(bridge ? -32 : grow ? -33 : 0);
if (size<0) {
    if (!checked && fd!==undefined) fs.closeSync(fd);
    process.exitCode = -size;
} else {
    assert.equal(fd,undefined);
    const body = out.subarray(0,size);
    if (kit) {
        const map = Buffer.alloc(16+4*(starts.length+calls.length));
        let p = 0;
        for (const fields of [[67,size,starts.length,calls.length],starts,calls])
            for (const x of fields) p = map.writeUInt32LE(x>>>0,p);
        fs.writeFileSync(1,map);
    }
    fs.writeFileSync(1,bridge ? bridge.finish(body,out.length) : body);
}
