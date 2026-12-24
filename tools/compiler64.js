// Stage zero. GNU tools assemble the syscall driver only. The same
// TurboWAT linker emits both this image and all native generations.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {backend,units} = require('../compiler');
const {share} = require('../compiler/host');

function driver() {
    const cwd = fs.mkdtempSync(path.join(os.tmpdir(),'tw-compiler-'));
    try {
        execFileSync(process.env.AS || 'as',['--64','-o','driver.o',
            path.join(__dirname,'../runtime/compiler64.s')],{cwd});
        execFileSync(process.env.LD || 'ld',['-m','elf_x86_64','--oformat','binary',
            '-Ttext','0x4000e8','-Tbss','0x300000','-o','driver.bin','driver.o'],{cwd});
        return fs.readFileSync(path.join(cwd,'driver.bin'));
    } finally {
        fs.rmSync(cwd,{recursive:true,force:true});
    }
}

function linkCompiler(modules,emitter=backend('x86_64',modules),
                      linker=backend('link64',modules)) {
    const parts = [];
    for (const id of Object.keys(units)) parts.push(Buffer.from(id+'\n'),modules[id]);
    parts.push(Buffer.from('EMIT\n'),emitter,Buffer.from('LINK\n'),linker,Buffer.from('END\n'));
    const input = Buffer.concat(parts);
    const host = driver();
    const emit = new WebAssembly.Instance(new WebAssembly.Module(emitter)).exports;
    const {memory} = emit;
    const link = new WebAssembly.Instance(new WebAssembly.Module(share(linker)),
        {EMIT:emit,platform:{memory}}).exports;
    const end = 4096+host.length+input.length;
    if (end>0x7fff0000) throw Error('Compiler bundle exceeds signed workspace');
    if (end>memory.buffer.byteLength) memory.grow(Math.ceil((end-memory.buffer.byteLength)/65536));
    const bytes = Buffer.from(memory.buffer);
    bytes.writeUInt32LE(host.length,1116);
    host.copy(bytes,4096);
    input.copy(bytes,4096+host.length);
    const size = link.run(input.length);
    if (size<=0) throw Error('Compiler link failed: '+(-size));
    const result = Buffer.from(memory.buffer);
    const out = result.readUInt32LE(4);
    if (out!==end || out+size>result.length) throw Error('Invalid compiler output extent');
    return result.subarray(out,out+size);
}
module.exports = linkCompiler;
