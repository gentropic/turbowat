const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

module.exports = function assemble(body,source,bits,file,elf=false) {
    const cwd = fs.mkdtempSync(path.join(os.tmpdir(),'tw-area-'));
    try {
        fs.writeFileSync(path.join(cwd,'body.bin'),body);
        file ??= bits===64 ? 'area64.s' : 'dos/area86.s';
        const runtime = fs.readFileSync(path.join(__dirname,'../runtime',file),'utf8');
        execFileSync(process.env.AS || 'as',['--'+bits,'-o','bridge.o','-'],
            {cwd,input:runtime+'\n'+source.join('\n')+'\n'});
        const format = elf ? ['-s','-z','noexecstack','-e','_start'] :
            ['--oformat','binary','-Ttext','0','-e','0'];
        execFileSync(process.env.LD || 'ld',['-m',bits===64 ? 'elf_x86_64' : 'elf_i386',
            ...format,'bridge.o','-o','image.bin'],{cwd});
        return fs.readFileSync(path.join(cwd,'image.bin'));
    } finally {
        fs.rmSync(cwd,{recursive:true,force:true});
    }
};
