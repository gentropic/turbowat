// Native graph linker. Map records go to stderr and binary code to stdout.
const fs = require('node:fs');
let plan = fs.readFileSync(0);
const width = Number(process.argv[3]);
// Keep the bootstrap's raw streaming path. Typed builds validate the
// whole graph before emission and feed the linker exactly those bytes.
const elf = process.argv.includes('--elf64');
const pe = process.argv.includes('--pe64');
const dos = process.argv.includes('--dos-streams');
if (pe && elf) throw Error('Choose one executable format');
const x64 = elf || pe || process.argv.includes('--x86-64');
// The DOS kit always links freshly built raw units. Collect the near
// emitter's numeric events directly instead of reparsing diagnostics.
const kit = process.argv.includes('--dos-kit');
const prune = process.argv.includes('--prune');
if (prune && (kit || elf || pe)) throw Error('--prune selects a closed raw graph');
let bridge;
function checkedInputs() {
    const names = plan.toString('latin1').split(/\r?\n/);
    if (names.at(-1)==='') names.pop();
    const paths = names.map(line=>line.replace(/^=/,''));
    if (dos && (x64 || process.argv.includes('--gnu-reference')))
        throw Error('Choose one DOS stream or native graph target');
    const typed = dos || prune || x64 || process.argv.includes('--typed');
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
    let input = new Map(entries.map(([name])=>[name,specs[name]]));
    if (dos || prune) {
        input = require('../compiler/prune')(input,{streams:dos});
        if (!x64) plan = Buffer.from([...input.keys()].join('\n')+'\n');
    }
    const checked = require('../compiler/interface').checkUnits(input,{streams:elf || pe || dos});
    const selected = Object.fromEntries(input);
    if (x64) {
        if ((elf || pe) && process.argv.includes('--gnu-reference')) throw Error('GNU reference supports raw code only');
        const link = process.argv.includes('--gnu-reference') ? require('../tests/area64-gnu') : require('./area64');
        return link(checked,selected,fs.readFileSync(process.argv[2]),pe ? 'pe' : elf ? 'elf' : 'raw');
    }
    if (dos) bridge = require('./area86')(checked,true,input);
    else if (Array.from(checked.values()).some(unit=>unit.frameBytes)) {
        for (const name of input.keys()) {
            const {min,max} = specs[name].interface.memory;
            if (min!==2 || max!==2) throw Error(name+': 8086 near linking requires two fixed pages');
        }
        const link = process.argv.includes('--gnu-reference') ? require('../tests/area86-gnu') : require('./area86');
        bridge = link(checked,dos);
    }
    return selected;
}
const checked = kit ? undefined : checkedInputs();
if (x64) return fs.writeFileSync(1,checked);

const grow = kit && process.argv[4]==='grow';
const capacity = grow ? 0x7fffffff-2912 : Number(dos ? 65536 : process.argv[4]==='--typed' ? 65535 : process.argv[4] || 65535);
try {
    const image = require('./near')(fs.readFileSync(process.argv[2]),plan,
        {width,checked,bridge,kit,grow,capacity});
    fs.writeFileSync(1,image);
} catch (e) {
    if (!e.status) throw e;
    process.exitCode = e.status;
}
