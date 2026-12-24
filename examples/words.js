// Minimal stdin/stdout adapter for words.tw. Run from any directory.
const fs = require('node:fs');
const {build,compile} = require('../compiler');
const source = fs.readFileSync(require.resolve('./words.tw'));
const moduleBytes = compile(source,build());
const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(moduleBytes),{
    platform:{
        read(p,n) { return fs.readSync(0,new Uint8Array(memory.buffer,p,n)); },
        write(p,n) { return fs.writeSync(1,new Uint8Array(memory.buffer,p,n)); }
    }
}).exports;
process.exitCode = run(0);
