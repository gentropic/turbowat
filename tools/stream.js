const fs = require('node:fs');
const {create,compile,bind} = require('./refill');
const layouts = {twc:[2672,2624,24], emit86:[608,592,28], pack86:[36,32,28]};
function main(args) {
    const tool = args.shift();
    const usage = 'usage: stream.js twc|emit86|pack86 [-O0|-Os|-Oz|-O2] [--chunk N] (file | --length N -)';
    if (!Object.hasOwn(layouts,tool)) throw Error(usage);
    const compiler = tool==='twc';
    const [base,capacity,offset] = layouts[tool];
    let flag = '-O0', block = 512, size;
    if (tool==='emit86' && args[0]?.startsWith('-O')) flag = args.shift();
    if (args[0]==='--chunk') { args.shift(); block = Number(args.shift()); }
    if (args[0]==='--length') { args.shift(); size = Number(args.shift()); }
    if (!['-O0','-Os','-Oz','-O2'].includes(flag) || !Number.isInteger(block) || block<1 || block>65536-base ||
        args.length!==1 || (args[0]==='-') !== (size!==undefined)) {
        throw Error(usage);
    }
    const file = args[0]!=='-';
    const fd = file ? fs.openSync(args[0],'r') : 0;
    try {
        if (file) {
            const stat = fs.fstatSync(fd);
            if (!stat.isFile()) throw Error('Use --length N - for a pipe');
            size = stat.size;
        }
        if (!Number.isInteger(size) || size<0 || size>0x7fffffff-base-Number(compiler)) throw Error('Invalid input length');
        const {bytes,run} = create(buf => fs.readSync(fd,buf,0,buf.length,null),bind(compile(tool)));
        [base,base+block,65536,0x4f540000].forEach((x,i)=>bytes.writeUInt32LE(x,i*4));
        if (tool==='emit86') {
            bytes[36] = 3;
            bytes.write(flag,37);
        }
        bytes.writeUInt32LE(block,capacity);
        const n = run(size);
        if (n<0) {
            console.error(tool+' error',-n,'at byte',bytes.readUInt32LE(offset));
            process.exitCode = -n;
        } else {
            const output = bytes.subarray(base+block,base+block+n);
            if (compiler && !WebAssembly.validate(output)) throw Error('Invalid compiler output');
            fs.writeFileSync(1,output);
        }
    } finally {
        if (file) fs.closeSync(fd);
    }
}

try { main(process.argv.slice(2)); }
catch (e) { console.error(e.message); process.exitCode = 16; }
