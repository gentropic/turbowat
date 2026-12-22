// Exercise native AWL's stream contract from Wasm. Only the test host
// collects all output, so it can check bounds and inspect every fixup.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {bind} = require('../../tools/refill');
const [file,cap,width,fault] = process.argv.slice(2);
const wasm = bind(fs.readFileSync(file));
const plan = fs.readFileSync(0);
let i=0, fd, bytes=Buffer.alloc(0);
const blocks=[], patches=[];
function refill(n) {
    if (n===-1) return i===plan.length ? -1 : plan[i++];
    if (n===0) {
        const path = mem.toString('ascii',2656,mem.indexOf(0,2656));
        assert.match(path,/^[A-Z0-9_]{1,8}\.WAS$/);
        try { fd=fs.openSync(path,'r'); } catch { return -1; }
        return 0;
    }
    if (n===-2) {
        fs.closeSync(fd);
        fd=undefined;
        return 0;
    }
    if (n===-3) {
        const count=mem.readUInt32LE(1268);
        assert(count>0 && count<=65536);
        if (fault==='append') return -1;
        blocks.push(count);
        bytes=Buffer.concat([bytes,mem.subarray(65536,65536+count)]);
        return 0;
    }
    if (n===-4) {
        const p=mem.readUInt32LE(1272);
        assert(p+4<=bytes.length);
        if (fault==='patch') return -1;
        patches.push(p);
        bytes.writeUInt32LE(mem.readUInt32LE(1276),p);
        return 0;
    }
    assert(n>0 && n<=256);
    return fs.readSync(fd,mem,2656,Math.min(n,Number(width)),null);
}
const {memory,run}=new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform:{refill}}).exports;
const mem=Buffer.from(memory.buffer);
[2656,65536,Number(cap)].forEach((x,j)=>mem.writeUInt32LE(x,4*j));
const n=run(0);
if (fd!==undefined) fs.closeSync(fd);
if (n<0) process.exitCode=-n;
else {
    // E45 can also run here for byte comparison with the resident path.
    if (!blocks.length) bytes=mem.subarray(65536,65536+n);
    assert.equal(bytes.length,n);
    fs.writeFileSync(1,bytes);
}
console.error(JSON.stringify({blocks,patches}));
