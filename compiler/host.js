function bind(wasm, names=['refill']) {
    let pos = 8;
    const chunks = [wasm.subarray(0,pos)];
    function length() {
        let n = 0;
        for (let i=0; i<5; i++) {
            const b = wasm.readUInt8(pos++);
            if ((b<128) !== (i===4)) throw Error('Expected bootstrap length slot');
            n += (b&127)*2**(7*i);
        }
        return n;
    }
    function section(id, bytes) {
        const n = bytes.length;
        chunks.push(Buffer.from([id, n|128, (n>>7)|128, (n>>14)|128, 128, 0]),bytes);
    }
    for (const id of [1,3,5,7,10]) {
        if (wasm[pos++]!==id) throw Error('Unexpected bootstrap section');
        const n = length(), start = pos, end = start+n;
        const count = wasm[pos++];
        if (id===3) {
            const imports = [Buffer.of(names.length)];
            for (const name of names) {
                imports.push(Buffer.from('\x08platform'),Buffer.of(name.length),Buffer.from(name),
                             Buffer.of(0,wasm[pos++]));
            }
            section(2, Buffer.concat(imports));
        } else if (id===10) {
            for (const name of names) {
                const size = length();
                pos += size;
            }
        }
        if (id===3 || id===10) {
            section(id, Buffer.concat([Buffer.of(count-names.length),wasm.subarray(pos,end)]));
        } else section(id,wasm.subarray(start,end));
        pos = end;
    }
    if (pos!==wasm.length) throw Error('Unexpected bootstrap length');
    return Buffer.concat(chunks);
}

// Append a shared memory import without changing function indices.
function share(wasm) {
    const parts = [wasm.subarray(0,8)];
    let added = false;
    for (let p=8; p<wasm.length;) {
        const id = wasm[p];
        if (wasm[p+3]!==128 || wasm[p+4]!==128 || wasm[p+5]!==0)
            throw Error('Unexpected section size');
        const n = (wasm[p+1]&127)+128*(wasm[p+2]&127);
        const next = p+6+n;
        if (id===2) {
            const entry = Buffer.from('\x08platform\x06memory\x02\x01\x02\x02');
            const size = n+entry.length;
            if (wasm[p+6]>=127 || size>=16384) throw Error('import table overflow');
            parts.push(Buffer.of(2,size|128,(size>>7)|128,128,128,0,wasm[p+6]+1),
                       wasm.subarray(p+7,next),entry);
            added = true;
        } else if (id===5) {
            if (!added || !wasm.subarray(p+6,next).equals(Buffer.of(1,1,2,2)))
                throw Error('Unexpected memory declaration');
        } else parts.push(wasm.subarray(p,next));
        p = next;
    }
    return Buffer.concat(parts);
}

function compile(input, modules, block=64) {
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
    for (const unit of ['STREAM','LEX','EXPR','STMT','MODULE']) {
        let wasm = modules[unit];
        if (unit==='STREAM') wasm = bind(wasm,['refill','write']);
        imports[unit] = new WebAssembly.Instance(new WebAssembly.Module(share(wasm)),imports).exports;
    }
    bytes.writeUInt32LE(2896,0);
    bytes.writeUInt32LE(32,4);
    bytes.writeUInt32LE(65535,8);
    bytes.writeUInt32LE(block,1296);
    let n = imports.MODULE.run(input.length);
    if (n<0) throw Object.assign(Error('Compiler error '+(-n)+' at byte '+bytes.readUInt32LE(24)),{status:-n});
    const tail = n-used-prefix.reduce((sum,b)=>sum+b.length,0);
    if (pos!==input.length || tail<0 || tail>1280) throw Error('Invalid output');
    const result = Buffer.concat([...prefix,bytes.subarray(32,32+tail),body.subarray(0,used)]);
    if (!WebAssembly.validate(result)) throw Error('Invalid Wasm');
    return result;
}

module.exports = {bind,compile};
