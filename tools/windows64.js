// Stage zero only. The resulting compiler runs without Node or LLVM.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {execFileSync} = require('node:child_process');
const link = require('./compiler64');

module.exports = function windows64(modules, output, emitter, linker, host) {
    const graph = link(modules,emitter,linker,host,true);
    const runtime = path.resolve(__dirname,'../runtime');
    const cwd = fs.mkdtempSync(path.join(os.tmpdir(),'twc-win-'));
    const run = (tool,args)=>execFileSync(tool,args,{cwd,stdio:'inherit'});
    try {
        fs.writeFileSync(path.join(cwd,'graph.bin'),graph);
        run('clang',['--target=x86_64-pc-windows-msvc','-c',path.join(runtime,'windows64.s'),'-o','gate.obj']);
        run('clang-cl',['--target=x86_64-pc-windows-msvc','-fuse-ld=lld','/O2','/MT','/W4','/WX',
            path.join(runtime,'windows64.c'),'gate.obj','/Fe:twc.exe','/link','/Brepro','/stack:8388608']);
        fs.copyFileSync(path.join(cwd,'twc.exe'),output);
    } finally {
        fs.rmSync(cwd,{recursive:true,force:true});
    }
};
