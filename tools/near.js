// Shared streaming near emitter for disk kits and linked applications.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {bind,recordStore} = require('../compiler/host');

module.exports = function near(tool,plan,{width=256,checked,bridge,kit=false,grow=false,capacity=65535}) {
    const wasm = bind(tool,['refill','write']);
    const records = recordStore();
    const starts = [], calls = [];
    let out = Buffer.alloc(grow ? 65536 : capacity);
    let i=0, fd, pos;

    function refill(n) {
        if (n===-1) {
            assert.equal(fd,undefined);
            return i===plan.length ? -1 : plan[i++];
        }
        if (n===0) {
            assert.equal(fd,undefined);
            const file = mem.toString('ascii',2656,mem.indexOf(0,2656));
            assert.match(file,/^[A-Z0-9_]{1,8}\.WAS$/);
            if (checked) {
                fd = checked[file.slice(0,-4)].wasm;
                pos = 0;
                return 0;
            }
            try { fd = fs.openSync(file,'r'); } catch { return -1; }
            return 0;
        }
        assert.notEqual(fd,undefined);
        if (n===-2) {
            if (!checked) fs.closeSync(fd);
            fd = undefined;
            return 0;
        }
        assert(n>0 && n<=256);
        if (checked) {
            const got = fd.copy(mem,2656,pos,pos+Math.min(width,n));
            pos += got;
            return got;
        }
        const got = fs.readSync(fd,mem,2656,Math.min(width,n),null);
        return got;
    }
    function write(p,b) {
        if (bridge) {
            if (p===-2) bridge.begin();
            if (p===-1) bridge.site(b-2912);
            if (p===-32) return bridge.arity(b);
            if (p===-33) return bridge.define(b,records(-4,b));
            if (p===-34) return bridge.relocate(b);
        }
        // -35 prefixes one call site. -36 closes an extended map with
        // the high word for the implicit entry call.
        if (grow && (p===-35 || p===-36)) {
            calls.push(p===-35 ? -b : b);
            return 0;
        }
        if (p<=-3) return records(p,b);
        if ((p===-1 || p===-2)) {
            if (kit) (p===-2 ? starts : calls).push(b-2912);
            else if (!bridge) console.error(p,b-2912);
            return 0;
        }
        assert(p>=2912 && p<2912+capacity);
        if (p-2912>=out.length) {
            const next = Buffer.alloc(Math.min(capacity,2*out.length));
            out.copy(next);
            out = next;
        }
        out[p-2912]=b;
        return 0;
    }
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(wasm),{platform:{refill,write}}).exports;
    const mem = Buffer.from(memory.buffer);
    [2656,2912,capacity].forEach((v,j)=>mem.writeUInt32LE(v,4*j));
    const size = run(bridge ? -32 : grow ? -33 : 0);
    if (size<0) {
        if (!checked && fd!==undefined) fs.closeSync(fd);
        throw Object.assign(Error('Near emitter error '+(-size)+' at byte '+mem.readUInt32LE(28)),{status:-size});
    } else {
        assert.equal(fd,undefined);
        const body = out.subarray(0,size);
        if (kit) {
            const map = Buffer.alloc(16+4*(starts.length+calls.length));
            let p = 0;
            for (const fields of [[67,size,starts.length,calls.length],starts,calls])
                for (const x of fields) p = map.writeUInt32LE(x>>>0,p);
            return Buffer.concat([map,body]);
        }
        return bridge ? bridge.finish(body,out.length) : body;
    }
};
