// Exercise AWP with the same window and random-access output as DOS.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {bind} = require('./refill');
const wasm = bind(fs.readFileSync(process.argv[2]),['refill','write']);
const src = fs.readFileSync(0), out = Buffer.alloc(655360);
const width = Number(process.argv[3] || 512);
let pos=0, used=0;
function refill(n) {
    assert(n>0 && n<=512);
    const got = src.copy(mem,36,pos,pos+Math.min(n,width));
    pos+=got;
    return got;
}
function write(p,b) {
    p-=548;
    assert(p>=0 && p<=used && p<out.length);
    out[p]=b;
    used=Math.max(used,p+1);
    return 0;
}
const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform:{refill,write}}).exports;
const mem = Buffer.from(memory.buffer);
[36,548,out.length].forEach((v,j)=>mem.writeUInt32LE(v,4*j));
mem.writeUInt32LE(512,32);
const size = run(src.length);
if (size<0) process.exitCode=-size;
else {
    assert.equal(size,used);
    fs.writeFileSync(1,out.subarray(0,size));
}
