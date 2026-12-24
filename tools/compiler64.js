// Bootstrap only. The compiler units are trusted peers in one workspace.
// Their import stubs jump directly to the same stack ABI, including the
// two STREAM hooks. Never use this path for ordinary application graphs.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {backend,filter,units} = require('../compiler');
const {bind} = require('../compiler/host');
const {inspect} = require('../compiler/interface');
const {nativeMemory} = require('../compiler/memory');

function linkCompiler(modules,emitter=backend('x86_64',modules)) {
    const objects = new Map(), source = [];
    for (const id of Object.keys(units)) {
        const w = id==='STREAM' ? bind(modules[id],['refill','write']) : modules[id];
        const {min,max} = nativeMemory(w);
        if (min!==2 || max!==2) throw Error(id+': expected fixed compiler memory');
        new WebAssembly.Module(w);
        objects.set(id,{...inspect(w),...filter(emitter,w,'-c')});
    }
    function target(unit,fn,arity) {
        const o = objects.get(unit);
        if (!o || o.exports.get(fn)!==arity)
            throw Error('Missing or incompatible compiler function '+unit+'.'+fn);
        const offset = o.offsets[o.indices.get(fn)];
        if (!Number.isInteger(offset) || offset<0 || offset>=o.code.length)
            throw Error('Invalid compiler entry');
        return 'unit_'+unit+'+'+offset;
    }
    source.push('.text','compiler_run: jmp '+target('MODULE','run',1));
    let start = 0;
    const parts = [];
    for (const [id,o] of objects) {
        source.push('unit_'+id+':');
        for (const [i,{unit,fn,arity}] of o.imports.entries()) {
            if (o.offsets[i]!==5*i || o.code[5*i]!==0xe9)
                throw Error('Invalid compiler import relocation');
            let entry;
            if (unit==='platform') {
                if (id!=='STREAM' || !(fn==='refill' && arity===1 || fn==='write' && arity===2))
                    throw Error('Invalid compiler service');
                entry = 'host_'+fn;
            } else entry = target(unit,fn,arity);
            source.push('.byte 0xe9','.long '+entry+'-.-4');
        }
        const skip = o.imports.length*5;
        source.push('.incbin "compiler.bin",'+(start+skip)+','+(o.code.length-skip));
        start += o.code.length;
        if (start>0x7fffffff) throw Error('Compiler exceeds relative call range');
        parts.push(o.code);
    }
    const cwd = fs.mkdtempSync(path.join(os.tmpdir(),'tw-compiler-'));
    try {
        const host = fs.readFileSync(path.join(__dirname,'../runtime/compiler64.s'),'utf8');
        fs.writeFileSync(path.join(cwd,'compiler.bin'),Buffer.concat(parts));
        execFileSync(process.env.AS || 'as',['--64','-o','compiler.o','-'],
            {cwd,input:host+'\n'+source.join('\n')+'\n'});
        execFileSync(process.env.LD || 'ld',['-m','elf_x86_64','-static','-s','-z','noexecstack',
            '-o','twc','compiler.o'],{cwd});
        return fs.readFileSync(path.join(cwd,'twc'));
    } finally {
        fs.rmSync(cwd,{recursive:true,force:true});
    }
}
module.exports = linkCompiler;
