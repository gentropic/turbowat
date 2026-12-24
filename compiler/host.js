const {limits,validateOutput} = require('./memory');
// Dependencies must be instantiated before their callers even if a
// host supplies the compiled modules in a different property order.
const units = {STREAM:'stream', LEX:'lexer', SHAPE:'shapes', CALL:'calls', EXPR:'expressions',
    VALUE:'values', STMT:'statements', MODULE:'module'};

function lengthSlot(n) {
    return Buffer.of(n|128,(n>>>7)|128,(n>>>14)|128,(n>>>21)|128,n>>>28);
}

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
        chunks.push(Buffer.of(id),lengthSlot(bytes.length),bytes);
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
    const {start,end} = limits(wasm);
    let added = false;
    for (let p=8; p<wasm.length;) {
        const id = wasm[p];
        let n = 0;
        for (let i=0;i<5;i++) {
            const b = wasm.readUInt8(p+1+i);
            if ((b<128)!==(i===4)) throw Error('Unexpected section size');
            n += (b&127)*2**(7*i);
        }
        const next = p+6+n;
        if (id===2) {
            const entry = Buffer.concat([Buffer.from('\x08platform\x06memory\x02'),
                wasm.subarray(start+7,end)]);
            let first = p+6;
            let count = wasm[first++];
            if (count>=128) count = (count&127)+128*wasm[first++];
            count++;
            const encoded = count<128 ? Buffer.of(count) : Buffer.of(count|128,count>>>7);
            parts.push(Buffer.of(2),lengthSlot(next-first+encoded.length+entry.length),
                       encoded,wasm.subarray(first,next),entry);
            added = true;
        } else if (id===5) {
            if (!added || p!==start || next!==end)
                throw Error('Unexpected memory declaration');
        } else parts.push(wasm.subarray(p,next));
        p = next;
    }
    return Buffer.concat(parts);
}

function recordStore() {
    // Allocate each column independently in pages. Missing cells read zero.
    const columns = new Map();
    let selected = 0;
    return function access(p,b) {
        if (p===-3) {
            if (b<0) throw Error('Invalid record row');
            selected = b;
        } else if (p<0) {
            const col = (-p-4)>>>2, row = p&1 ? selected : b;
            if (row<0) throw Error('Invalid record row');
            const key = row>>>8;
            let pages = columns.get(col);
            if (!(p&1)) return pages?.get(key)?.[row&255] ?? 0;
            if (!pages) columns.set(col,pages=new Map());
            let page = pages.get(key);
            if (!page) pages.set(key,page=new Int32Array(256));
            page[row&255] = b;
        }
        return 0;
    };
}

function explainSignature(err,get,input,base,count,importCount,frames) {
    for (let i=0;i<count;i++) {
        if (get(i,28)!==err.physical) continue;
        const start = get(i,20)-base;
        const name = input.toString('ascii',start,start+get(i,24));
        const logical = get(i,120)-(i ? get(i-1,120) : 0);
        const hidden = frames && i>=importCount && !get(i,32);
        Object.assign(err,{logical,fn:name,form:'direct32',hiddenFrame:!!hidden});
        err.message = name+' (direct32): '+logical+' logical parameters, '+err.physical+
            ' physical'+(hidden?' including the frame base':'')+
            ', Node limit '+err.limit+'. '+err.message;
        break;
    }
}

function compile(input, modules, block=64, layout, onComplete, {directLimit=0}={}) {
    const sourceBase = 2896;
    if (!Number.isInteger(block) || block<1) throw Error('Invalid block');
    if (input.length>0x7ffffffe-sourceBase) throw Error('Source exceeds signed compiler offsets');
    if (!Number.isInteger(directLimit) || directLimit<0 || directLimit>0x7fffffff)
        throw Error('Invalid target direct parameter budget');
    const ranges = Object.values(modules).map(limits);
    const initial = Math.max(...ranges.map(r=>r.min));
    const maximum = Math.min(...ranges.map(r=>r.max));
    if (ranges.some(r=>r.wide) || initial>maximum || initial*65536<sourceBase+block)
        throw Error('Incompatible compiler workspaces');
    const memory = new WebAssembly.Memory({initial,maximum});
    const bytes = Buffer.from(memory.buffer);
    let body = Buffer.alloc(4096);
    const prefix = [];
    let pos = 0, used = 0;
    function refill(n) {
        const got = input.copy(bytes,sourceBase,pos,pos+n);
        pos += got;
        return got;
    }
    const records = recordStore();
    function write(p,b) {
        if (p===-1) {
            if (b<0 || b>1280) throw Error('Invalid prefix');
            prefix.push(Buffer.from(bytes.subarray(32,32+b)));
        } else if (p===0) {
            return input.readUInt8(b);
        } else if (p===-2) {
            return records(-3,b);
        } else if (p<0) {
            return records(p,b);
        } else {
            if (p<32 || p-32>used) throw Error('Invalid patch');
            if (p-32===body.length) {
                const next = Buffer.alloc(body.length*2);
                body.copy(next);
                body = next;
            }
            body[p-32] = b;
            used = Math.max(used,p-31);
        }
        return 0;
    }
    const imports = {platform:{memory,refill,write}};
    for (const unit of Object.keys(units)) {
        let wasm = modules[unit];
        if (unit==='STREAM') wasm = bind(wasm,['refill','write']);
        imports[unit] = new WebAssembly.Instance(new WebAssembly.Module(share(wasm)),imports).exports;
    }
    bytes.writeUInt32LE(sourceBase,0);
    bytes.writeUInt32LE(32,4);
    bytes.writeUInt32LE(0x7fffffff-32,8);
    bytes.writeUInt32LE(directLimit,1232);
    bytes.writeUInt32LE(block,1296);
    let n = imports.MODULE.run(input.length);
    if (n<0) throw Object.assign(Error('Compiler error '+(-n)+' at byte '+bytes.readUInt32LE(24)),{status:-n});
    const tail = n-used-prefix.reduce((sum,b)=>sum+b.length,0);
    if (pos!==input.length || tail<0 || tail>1280) throw Error('Invalid output');
    const result = Buffer.concat([...prefix,bytes.subarray(32,32+tail),body.subarray(0,used)]);
    try { validateOutput(result); }
    catch (err) {
        if (err.code==='TW_HOST_SIGNATURE')
            explainSignature(err,imports.STREAM.get,input,sourceBase,bytes.readUInt32LE(924),
                bytes.readUInt32LE(1280),bytes.readUInt32LE(28));
        throw err;
    }
    if (layout) layout.rawOrigin = bytes.readUInt32LE(28);
    if (onComplete) onComplete(result,imports.STREAM.get,sourceBase,bytes.readUInt32LE(28));
    return result;
}

module.exports = {bind,compile,recordStore,units};
