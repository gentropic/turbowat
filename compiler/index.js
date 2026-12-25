const fs = require('node:fs');
const path = require('node:path');
const {compile,units} = require('./host');
const {compileUnit} = require('./interface');
const read = file => fs.readFileSync(path.join(__dirname,file));
const targets = ['i8086','x86_64','stream','dos','near','pack86','pack64','decode','link64','app86','loader86','disk86','streams86','app64','driver64','pe64','win64'];

function filter(tool,input,option,capacity=65536) {
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(tool)).exports;
    const out = Math.max(65536,4096+input.length);
    const pages = Math.ceil((out+capacity)/65536);
    if (pages>=32768) throw Error('Resident workspace exceeds signed byte offsets');
    const current = memory.buffer.byteLength/65536;
    if (pages>current) {
        try { memory.grow(pages-current); }
        catch { throw Error('Cannot reserve '+pages+' pages for this resident tool'); }
    }
    let bytes = Buffer.from(memory.buffer);
    [4096,out,capacity].forEach((v,i)=>bytes.writeUInt32LE(v,4*i));
    // Target-specific filter parameter (DOS unit count or CS prefix).
    if (Number.isInteger(option?.parameter)) bytes.writeUInt32LE(option.parameter,12);
    else if (option==='-gc') bytes.writeUInt32LE(0x47434f,12);
    else if (option==='-c') bytes.writeUInt32LE(0x4f424a,12);
    else if (option && typeof option==='object') {
        const {min,max} = option;
        if (!Number.isInteger(min) || !Number.isInteger(max) || min<2 || max<min || max>65536)
            throw Error('Resident filters require at least two initial pages');
        bytes.writeUInt32LE(0x4d454d,12);
        bytes.writeUInt32LE(min,16);
        bytes.writeUInt32LE(max,20);
    } else if (option) {
        if (!['-O0','-Os','-Oz','-O2'].includes(option)) throw Error('Unknown optimization');
        bytes.writeUInt32LE(0x4f540000,12);
        bytes[36] = option.length;
        bytes.write(option,37);
    }
    input.copy(bytes,4096);
    const n = run(input.length);
    bytes = Buffer.from(memory.buffer);
    if (n===-15 && require('./memory').nativeMemory(tool).max>pages) {
        const next = Math.min(capacity*2,32767*65536-out);
        if (next>capacity) return filter(tool,input,option,next);
    }
    if (n<0) throw Object.assign(Error('Filter error '+(-n)+' at byte '+bytes.readUInt32LE(24)),{status:-n});
    const code = bytes.subarray(out,out+n);
    if (option==='-c' || option==='-gc') {
        const offsets = [], end = bytes.readUInt32LE(172);
        for (let p=bytes.readUInt32LE(168);p<end;p+=8) offsets.push(bytes.readUInt32LE(p+4));
        return {code,offsets};
    }
    return code;
}

function build() {
    const bridge = filter(read('../bootstrap/module.wasm'),read('../bootstrap/bridge.tw'));
    const modules = {};
    for (const [id,file] of Object.entries(units))
        modules[id] = filter(bridge,read('frontend/'+file+'.tw'));
    return modules;
}

function backend(name,modules) {
    if (!targets.includes(name)) throw Error('Unknown backend '+name);
    return compile(read('backend/'+name+'.tw'),modules);
}

module.exports = {read,units,targets,build,compile,compileUnit,backend,filter};
