const {recordStore,outputStore,metadata} = require('./workspace');
const {limits,validateOutput} = require('./memory');
// Dependencies must be instantiated before their callers even if a
// host supplies the compiled modules in a different property order.
const units = {STREAM:'stream', LEX:'lexer', WIDE:'wide', TYPES:'types', FOLD:'fold', NUM:'numbers', PREFIX:'prefix', PCKD:'packed', SHAPE:'shapes', INIT:'initializers', CALL:'calls', EXPR:'expressions',
    VALUE:'values', SLICE:'slices', STMT:'statements', MODULE:'module'};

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
        if (id===3 && !added) {
            // A leaf backend may declare no function imports.
            const entry = Buffer.concat([Buffer.from('\x01\x08platform\x06memory\x02'),
                wasm.subarray(start+7,end)]);
            parts.push(Buffer.of(2),lengthSlot(entry.length),entry);
            added = true;
        }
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

function explainSignature(err,info) {
    for (let i=0;i<info.functions;i++) {
        const {name,physical,first,end,hiddenFrame:hidden,form} = info.signature(i);
        if (physical!==err.physical) continue;
        const logical = end-first;
        Object.assign(err,{logical,fn:name,form,hiddenFrame:hidden});
        err.message = name+' ('+form+'): '+logical+' logical parameters, '+err.physical+
            ' physical'+(hidden?' including the frame base':'')+
            ', Node limit '+err.limit+'. '+err.message;
        break;
    }
}

function compile(input, modules, block=64, layout, onComplete, {directLimit=0,stats,constants={},file,diagnostics}={}) {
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
    const output = outputStore(bytes,stats);
    let pos = 0;
    function refill(n) {
        const got = input.copy(bytes,sourceBase,pos,pos+n);
        pos += got;
        return got;
    }
    const records = recordStore(stats);
    const reports = [];
    function write(p,b) {
        if (p===-6) { reports.push(bytes.toString('utf8',16384,16384+b)); return 0; }
        if (p===0) return input.readUInt8(b);
        if (p===-2) return records(-3,b);
        if (p<-2) return records(p,b);
        return output.write(p,b);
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
    const settings = Object.entries(constants);
    if (settings.length) {
        // Local column zero belongs to INIT until declarations finish.
        let row = 0;
        function put(value) {
            if (row>=0x7fffffff) throw Error("Build constants exceed signed record indices");
            records(-3,row++);
            records(-5,value);
        }
        put(settings.length);
        for (const [name,value] of settings) {
            if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name) || (value|0)!==value)
                throw Error('Expected a named i32 constant');
            put(name.length);
            put(value);
            for (const c of name) put(c.charCodeAt(0));
        }
        put(0);
    }
    bytes.writeUInt32LE(directLimit+(settings.length ? 0x80000000 : 0),1232);
    bytes.writeUInt32LE(block,1296);
    bytes.writeUInt32LE(Number(file!==undefined),1312);
    let n = imports.MODULE.run(input.length);
    if (n<0) {
        const offset = bytes.readUInt32LE(24);
        const detail = bytes.toString('ascii',32,32+bytes.readUInt32LE(1252));
        // Reuse the retired input window, including for full-page refills.
        if (file!==undefined) {
            if (file.length>=32768) throw Error('Diagnostic filename exceeds the UTF-16 workspace');
            bytes.write(file+'\0',65536,'utf16le');
            imports.PREFIX.render(diagnostics==='json' ? 4 : 3);
        }
        const size = bytes.readUInt32LE(1260);
        const message = size ? reports.join('')+bytes.toString('utf8',16384,16384+size-1)
            : 'Compiler error '+(-n)+' at byte '+offset+detail;
        throw Object.assign(Error(message),{status:-n,offset,renderedJSON:!!size && diagnostics==='json'});
    }
    if (settings.length && bytes.readInt32LE(1232)<0) throw Error('Unresolved build constant');
    if (pos!==input.length) throw Error('Incomplete input');
    const result = output.finish(n);
    const info = ()=>metadata(bytes,imports.STREAM.get,input,sourceBase);
    try { validateOutput(result); }
    catch (err) {
        if (err.code==='TW_HOST_SIGNATURE')
            explainSignature(err,info());
        throw err;
    }
    if (layout) layout.rawOrigin = bytes.readUInt32LE(28);
    if (onComplete) onComplete(result,imports.STREAM.get,sourceBase,bytes.readUInt32LE(28),info());
    return result;
}

module.exports = {bind,share,compile,recordStore,units};
