// Closed-program linking for the cross-builder. Only the direct-call,
// private-memory TurboWAT subset is supported. Validate every edge before
// discarding any code. Never alter a reusable object or its interface.
const {createHash} = require('node:crypto');
const {checkUnits} = require('./interface');

function uint(n) {
    if (!Number.isSafeInteger(n) || n<0 || n>0xffffffff) throw Error('Invalid Wasm index or length');
    const bytes = [];
    while (n>=128) {
        bytes.push(128+n%128);
        n = Math.floor(n/128);
    }
    return Buffer.from([...bytes,n]);
}
function sized(data) { return Buffer.concat([uint(data.length),data]); }
function section(id,items) {
    return Buffer.concat([Buffer.of(id),sized(Buffer.concat([uint(items.length),...items]))]);
}

// The input is already engine-validated. Preserve all non-call immediates,
// including the padded signed constants used by the bootstrap compiler.
function reader(bytes) {
    let p = 0;
    function byte() { return bytes.readUInt8(p++); }
    function number() {
        let n = 0;
        for (let scale=1;scale<=2**28;scale*=128) {
            const b = byte();
            n += (b&127)*scale;
            if (b<128) return n;
        }
        throw Error('Unsupported Wasm integer');
    }
    // Decode signed LEB as the unsigned bit pattern of an i32.
    function i32() {
        const start = p, n = number(), bits = 7*(p-start);
        return (bits<32 && (bytes[p-1]&64) ? n-2**bits : n)>>>0;
    }
    function take(n) {
        const start = p;
        p += n;
        if (p>bytes.length) throw Error('Truncated Wasm record');
        return bytes.subarray(start,p);
    }
    function blob() { return take(number()); }
    function vector(item) {
        for (let n=number();n;n--) item();
        if (p!==bytes.length) throw Error('Unexpected Wasm section data');
    }
    return {byte,number,i32,take,blob,vector,pos:()=>p,more:()=>p<bytes.length};
}

function calls(body,visit,instruction) {
    const r = reader(body);
    for (let n=r.number();n;n--) { r.number(); r.byte(); }
    while (r.more()) {
        const pos = r.pos(), op = r.byte();
        let arg;
        if (op===16) {
            const start = r.pos();
            const index = r.number();
            visit(index,start,r.pos());
        } else if (op===14) {
            for (let n=r.number();n;n--) r.number();
            r.number(); // default
        } else if ([2,3,4,12,13,32,33,34,35,36,63,64,65,66].includes(op)) {
            arg = op===65 ? r.i32() : r.number();
        } else if (op>=40 && op<=62) { r.number(); r.number(); }
        else if (![0,1,5,11,15,26,27].includes(op) &&
                 !(op>=69 && op<=79) && !(op>=103 && op<=120) &&
                 ![126,127,128,129,130,132,134,136,167,173].includes(op))
            throw Error('Unsupported opcode in closed Wasm graph: '+op);
        if (instruction) instruction(op,arg,pos);
    }
}

function parse(spec) {
    const {wasm,interface:m} = spec;
    const src = reader(wasm);
    const header = src.take(8);
    const types = [], imports = [], bodies = [], signatures = [], names = new Map();
    let memory, temporary;
    while (src.more()) {
        const id = src.byte(), data = src.blob(), r = reader(data);
        if (id===1) r.vector(()=>{
            const start = r.pos();
            r.byte();
            r.take(r.number());
            r.take(r.number());
            types.push(data.subarray(start,r.pos()));
        });
        else if (id===2) r.vector(()=>{
            const start = r.pos();
            r.blob(); r.blob(); r.byte();
            imports.push(data.subarray(start,r.pos()));
            signatures.push(r.number());
        });
        else if (id===3) r.vector(()=>signatures.push(r.number()));
        else if (id===5) memory = Buffer.concat([Buffer.of(5),sized(data)]);
        else if (id===6 && data.equals(Buffer.of(1,126,1,66,0,11)))
            temporary = Buffer.concat([Buffer.of(6),sized(data)]);
        else if (id===7) r.vector(()=>{
            const start = r.pos(), name = r.blob().toString();
            const kind = r.byte();
            names.set(name,{prefix:data.subarray(start,r.pos()),kind,index:r.number()});
        });
        else if (id===10) r.vector(()=>bodies.push(r.blob()));
        else throw Error('Unsupported section in closed Wasm graph: '+id);
    }
    const live = new Set(), visible = new Set();
    function trace(index,enqueue) {
        if (index<imports.length) {
            const sig = m.imports[index];
            enqueue(sig.unit,sig.fn);
        } else calls(bodies[index-imports.length],callee=>enqueue(m.unit,null,callee));
    }
    function emit() {
        const ids = new Map(), typeIds = new Map(), used = [];
        const external = [], functions = [], code = [], exports = [];
        for (const [index,type] of signatures.entries()) {
            if (!live.has(index)) continue;
            ids.set(index,ids.size);
            if (!typeIds.has(type)) {
                typeIds.set(type,used.length);
                used.push(types[type]);
            }
            const sig = uint(typeIds.get(type));
            if (index<imports.length) external.push(Buffer.concat([imports[index],sig]));
            else functions.push(sig);
        }
        let wide = false;
        for (const [i,body] of bodies.entries()) {
            if (!live.has(i+imports.length)) continue;
            const parts = [];
            let p = 0;
            calls(body,(callee,start,end)=>{
                parts.push(body.subarray(p,start),uint(ids.get(callee)));
                p = end;
            },op=>{ if (op===35 || op===36) wide = true; });
            parts.push(body.subarray(p));
            code.push(sized(Buffer.concat(parts)));
        }
        for (const [name,{prefix,kind,index}] of names) {
            if (kind===2) exports.push(Buffer.concat([prefix,uint(index)]));
            else if (visible.has(name)) exports.push(Buffer.concat([prefix,uint(ids.get(index))]));
        }
        const wasm = Buffer.concat([header,section(1,used),...(external.length?[section(2,external)]:[]),
            section(3,functions),memory,...(wide?[temporary]:[]),section(7,exports),section(10,code)]);
        const reindex = sig=>({...sig,index:ids.get(sig.index)});
        return {wasm,interface:{...m,wasmSHA256:createHash('sha256').update(wasm).digest('hex'),
            imports:m.imports.filter(sig=>live.has(sig.index)).map(reindex),
            exports:m.exports.filter(sig=>visible.has(sig.fn)).map(reindex)}};
    }
    return {trace,emit,live,visible,bodies,signatures,types};
}

module.exports = function prune(specs,{streams=false}={}) {
    const input = specs instanceof Map ? specs : new Map(Object.entries(specs));
    const graph = checkUnits(input,{streams});
    const units = new Map(), pending = [];
    function enqueue(name,fn,index) {
        if (streams && name==='platform' && !input.has(name)) return;
        if (!units.has(name)) units.set(name,parse(input.get(name)));
        const unit = units.get(name);
        if (fn!==null) {
            const sig = graph.get(name).exports.get(fn);
            if (!sig) throw Error('Missing entry '+name+'.'+fn);
            index = sig.index;
            unit.visible.add(fn);
        }
        if (!unit.live.has(index)) {
            unit.live.add(index);
            pending.push([unit,index]);
        }
    }
    if (!input.size) throw Error('Empty graph');
    enqueue([...input.keys()].at(-1),'run');
    while (pending.length) {
        const [unit,index] = pending.pop();
        unit.trace(index,enqueue);
    }
    const out = new Map();
    for (const name of input.keys()) if (units.has(name)) out.set(name,units.get(name).emit());
    checkUnits(out,{streams});
    return out;
};

module.exports.decode = {parse,reader,calls};
