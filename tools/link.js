// Run the near linker. Map records go to stderr and binary code to stdout.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {bind,recordStore} = require('../compiler/host');
const records = recordStore();
const plan = fs.readFileSync(0), width = Number(process.argv[3]);
const wasm = bind(fs.readFileSync(process.argv[2]),['refill','write']);
const out = Buffer.alloc(Number(process.argv[4] || 65535));
let i=0, fd;

function refill(n) {
    if (n===-1) {
        assert.equal(fd,undefined);
        return i===plan.length ? -1 : plan[i++];
    }
    if (n===0) {
        assert.equal(fd,undefined);
        const file = mem.toString('ascii',2656,mem.indexOf(0,2656));
        assert.match(file,/^[A-Z0-9_]{1,8}\.WAS$/);
        try { fd = fs.openSync(file,'r'); } catch { return -1; }
        return 0;
    }
    assert.notEqual(fd,undefined);
    if (n===-2) {
        fs.closeSync(fd);
        fd = undefined;
        return 0;
    }
    assert(n>0 && n<=256);
    const got = fs.readSync(fd,mem,2656,Math.min(width,n),null);
    return got;
}
function write(p,b) {
    if (p<=-3) return records(p,b);
    if ((p===-1 || p===-2)) {
        console.error(p,b-2912);
        return 0;
    }
    assert(p>=2912 && p<2912+out.length);
    out[p-2912]=b;
    return 0;
}
const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform:{refill,write}}).exports;
const mem = Buffer.from(memory.buffer);
[2656,2912,out.length].forEach((v,j)=>mem.writeUInt32LE(v,4*j));
const size = run(0);
if (size<0) {
    if (fd!==undefined) fs.closeSync(fd);
    process.exitCode = -size;
} else {
    assert.equal(fd,undefined);
    fs.writeFileSync(1,out.subarray(0,size));
}
