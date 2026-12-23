const fs = require('node:fs');
const path = require('node:path');
const {compile} = require('./host');
const read = file => fs.readFileSync(path.join(__dirname,file));
const units = {STREAM:'stream', LEX:'lexer', EXPR:'expressions', STMT:'statements', MODULE:'module'};
const targets = ['i8086','x86_64','stream','dos','near','pack86','pack64','decode'];

function filter(tool,input,option) {
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(tool)).exports;
    const bytes = Buffer.from(memory.buffer);
    if (input.length > 61440) throw Error('Resident input exceeds 61440 bytes');
    [4096,65536,65536].forEach((v,i)=>bytes.writeUInt32LE(v,4*i));
    if (option) {
        if (!['-Oz','-O2'].includes(option)) throw Error('Unknown optimization');
        bytes.writeUInt32LE(0x4f540000,12);
        bytes[36] = option.length;
        bytes.write(option,37);
    }
    input.copy(bytes,4096);
    const n = run(input.length);
    if (n<0) throw Object.assign(Error('Filter error '+(-n)+' at byte '+bytes.readUInt32LE(24)),{status:-n});
    return bytes.subarray(65536,65536+n);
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

module.exports = {read,units,targets,build,compile,backend,filter};
