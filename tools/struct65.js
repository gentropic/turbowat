// Run the six unlinked E65 Wasm units with the same workspace and hooks
// as DOS. Only the test host rewrites the memory declaration.
const fs = require('node:fs');
const path = require('node:path');
const {bind} = require('./refill');

// E45 section lengths use five-byte slots. All six units already import
// functions after binding the STREAM and PREFIX hooks. Append an imported
// memory to each list. No function or memory index changes.
function share(wasm) {
    const parts = [wasm.subarray(0,8)];
    let added = false;
    for (let p=8; p<wasm.length;) {
        const id = wasm[p];
        if (wasm[p+3]!==128 || wasm[p+4]!==128 || wasm[p+5]!==0)
            throw Error('Unexpected E65 section size');
        const n = (wasm[p+1]&127)+128*(wasm[p+2]&127);
        const next = p+6+n;
        if (id===2) {
            const entry = Buffer.from('\x08platform\x06memory\x02\x01\x02\x02');
            const size = n+entry.length;
            if (wasm[p+6]>=127 || size>=16384) throw Error('E65 import table overflow');
            parts.push(Buffer.of(2,size|128,(size>>7)|128,128,128,0,wasm[p+6]+1),
                       wasm.subarray(p+7,next),entry);
            added = true;
        } else if (id===5) {
            if (!added || !wasm.subarray(p+6,next).equals(Buffer.of(1,1,2,2)))
                throw Error('Unexpected E65 memory declaration');
        } else parts.push(wasm.subarray(p,next));
        p = next;
    }
    return Buffer.concat(parts);
}

function compile(input, block=64, dir=path.join(__dirname,'../build/e65')) {
    if (!Number.isInteger(block) || block<1 || block>176) throw Error('Invalid block');
    const memory = new WebAssembly.Memory({initial:2,maximum:2});
    const bytes = Buffer.from(memory.buffer);
    const body = Buffer.alloc(65536);
    const prefix = [];
    let pos = 0, used = 0;
    function refill(n) {
        const got = input.copy(bytes,2896,pos,pos+n);
        pos += got;
        return got;
    }
    function write(p,b) {
        if (p===-1) {
            if (b<0 || b>1280) throw Error('Invalid prefix');
            prefix.push(Buffer.from(bytes.subarray(32,32+b)));
        } else if (p<0) {
            if (p===-2864 && b===-1) return 0;
            if (-p<32 || -p>=2864) throw Error('Invalid name offset');
            if (b===-1) return bytes[-p];
            bytes[-p] = b;
        } else {
            if (p<32 || p-32>used || p-32>=body.length) throw Error('Invalid patch');
            body[p-32] = b;
            used = Math.max(used,p-31);
        }
        return 0;
    }
    const imports = {platform:{memory,refill,write}};
    for (const unit of ['STREAM','LEX','EXPR','STMT','MODULE','PREFIX']) {
        let wasm = fs.readFileSync(path.join(dir,unit+'.WAS'));
        if (unit==='STREAM' || unit==='PREFIX') wasm = bind(wasm,['refill','write']);
        imports[unit] = new WebAssembly.Instance(new WebAssembly.Module(share(wasm)),imports).exports;
    }
    bytes.writeUInt32LE(2896,0);
    bytes.writeUInt32LE(32,4);
    bytes.writeUInt32LE(65535,8);
    bytes.writeUInt32LE(block,1296);
    let n = imports.MODULE.run(input.length);
    if (n>=0) n = imports.PREFIX.run(0);
    if (n<0) throw Object.assign(Error('E65 error '+(-n)),{status:-n});
    const tail = n-used-prefix.reduce((sum,b)=>sum+b.length,0);
    if (pos!==input.length || tail<0 || tail>1280) throw Error('Invalid E65 output');
    const result = Buffer.concat([...prefix,bytes.subarray(32,32+tail),body.subarray(0,used)]);
    if (!WebAssembly.validate(result)) throw Error('Invalid Wasm');
    return result;
}

if (require.main===module) {
    try {
        fs.writeFileSync(1,compile(fs.readFileSync(0),Number(process.argv[2]||64),process.argv[3]));
    } catch (err) {
        if (!err.status) throw err;
        console.error(err.message);
        process.exitCode = err.status;
    }
}
module.exports = {compile};
