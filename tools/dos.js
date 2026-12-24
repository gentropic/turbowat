// File adapter for the two DOS filters. NEAR supplies the unit and
// call map. LOADER86 owns placement, patching, code and MZ headers.
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {filter} = require('../compiler');

module.exports = function dos(dir,plan,stream,tools,write) {
    const loader = tools.loader86;
    for (const [target,modes] of [['near','L'],['loader86','PBE'],['disk86','X']]) {
        const raw = filter(tools.i8086,tools[target],'-Oz');
        if (target==='near') {
            const adapter = filter(tools.streams86,Buffer.alloc(0));
            write('AWS.EXE',filter(tools.disk86,Buffer.concat([Buffer.from('S'),raw,adapter])));
        }
        for (const mode of modes)
            write('AW'+mode+'.EXE',filter(tools.disk86,Buffer.concat([Buffer.from(mode),raw])));
    }
    const mapped = execFileSync(process.execPath,
        [path.join(__dirname,'link.js'),'near.wasm','256','grow','--dos-kit'],
        {cwd:dir,input:plan,maxBuffer:0x7fffffff});
    const count = mapped.readUInt32LE(8);
    if (count!==plan.trim().split('\n').length) throw Error('Incomplete DOS unit map');
    const header = Buffer.alloc(16);
    header.writeUInt32LE(69);
    header.writeUInt32LE(stream.length,4);
    const compiler = filter(loader,mapped);
    const emitter = filter(loader,Buffer.concat([header,stream]));
    for (const [name,image] of [['AWC',compiler],['TWE',emitter]]) {
        const end = 8+image.readUInt32LE(4);
        write(name+'.EXE',image.subarray(8,end));
        write(name+'.BIN',image.subarray(end));
    }
    // Report the actual file positions for the emulator's read checks.
    const bounds = [0];
    for (let i=2;i<count;i++) bounds.push(mapped.readUInt32LE(16+4*i));
    bounds.push(mapped.readUInt32LE(4));
    return {bounds,slot:compiler.readUInt32LE(0)};
};
