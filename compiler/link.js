// TurboWAT value ABI v1. Each unit has its own linear memory. The unit
// owner reserves a half-open scratch range for incoming calls.
const {isDeepStrictEqual} = require('node:util');

function size(type) {
    if (type==='i32') return 4;
    if (type && Object.hasOwn(type,'element')) {
        if (type.fields || type.name || !Number.isSafeInteger(type.count) || type.count<1)
            throw Error('Invalid fixed array');
        const stride = size(type.element);
        if (type.count>Math.floor(2**32/stride)) throw Error('Array exceeds wasm32');
        return type.count*stride;
    }
    if (!type || !/^[A-Za-z_]\w*\.[A-Za-z_]\w*$/.test(type.name) ||
        !Array.isArray(type.fields) || !type.fields.length) throw Error('Expected qualified record');
    let bytes = 0;
    const names = new Set();
    for (const [field,child] of type.fields) {
        if (!field || names.has(field)) throw Error('Invalid field in '+type.name);
        names.add(field);
        bytes += size(child);
        if (bytes>2**32) throw Error('Record exceeds wasm32');
    }
    return bytes;
}

const {inspect,checkUnits} = require('./interface');

function range(unit,p,n) {
    const buffer = unit.instance.exports.memory.buffer;
    if (p%4 || p+n>buffer.byteLength) throw new WebAssembly.RuntimeError('Invalid record address');
    return new Uint8Array(buffer,p,n);
}

function bridge(from,to,fn,signature,arity) {
    // Source-level record arguments arrive as ordered i32 leaves.
    // Require explicit agreement even for a one-word record, where
    // the Wasm signature alone cannot distinguish a value from a pointer.
    if (signature.passing==='flat') {
        const slots = signature.params.reduce((n,t)=>n+size(t)/4,0);
        if (signature.result!=='i32' || arity!==slots || to.exports.get(fn)!==slots)
            throw Error('Incompatible flat signature for '+fn);
        return (...args)=>to.instance.exports[fn](...args);
    }
    if (signature.passing!==undefined) throw Error('Unknown argument convention for '+fn);
    const result = signature.result==='i32' ? 0 : size(signature.result);
    const widths = signature.params.map(t=>t==='i32' ? 0 : size(t));
    const total = widths.reduce((sum,n)=>sum+n,result);
    if (arity!==widths.length+Number(!!result) || to.exports.get(fn)!==arity)
        throw Error('Incompatible lowered arity for '+fn);
    if (total>to.end-to.base) throw Error('Insufficient call storage for '+fn);
    return (...args)=>{
        const start = to.top;
        if (start+total>to.end) throw new WebAssembly.RuntimeError('Call storage exhausted');
        to.top += total;
        try {
            let next = start;
            if (result) {
                range(from,args[0]>>>0,result);
                range(to,start,result).fill(0);
                next += result;
            }
            const actual = args.slice();
            if (result) actual[0] = start;
            for (const [i,n] of widths.entries()) {
                if (!n) continue;
                const k = i+Number(!!result);
                range(to,next,n).set(range(from,args[k]>>>0,n));
                actual[k] = next;
                next += n;
            }
            const status = to.instance.exports[fn](...actual);
            // A nested call may have grown either memory. Reacquire both.
            if (result && status===0) range(from,args[0]>>>0,result).set(range(to,start,result));
            return status;
        } finally {
            to.top = start;
        }
    };
}

function link(units) {
    const typed = Object.values(units).some(spec=>Object.hasOwn(spec,'interface'));
    if (typed) checkUnits(units);
    const graph = new Map();
    for (const [name,spec] of Object.entries(units)) {
        const module = new WebAssembly.Module(spec.wasm);
        const [base,end] = spec.scratch || [0,0];
        if (![base,end].every(n=>Number.isInteger(n) && n>=0 && n%4===0) || end<base)
            throw Error('Invalid call storage for '+name);
        graph.set(name,{module,spec,base,end,top:base,...inspect(spec.wasm)});
    }
    for (const [name,from] of graph) {
        const bindings = Object.create(null);
        for (const {unit,fn,arity} of from.imports) {
            const to = graph.get(unit);
            if (to===from) throw Error('Value imports require distinct unit memories');
            bindings[unit] ??= Object.create(null);
            if (typed) {
                bindings[unit][fn] = (...args)=>to.instance.exports[fn](...args);
                continue;
            }
            const expected = from.spec.imports?.[unit]?.[fn];
            const provided = to?.spec.exports?.[fn];
            if (!expected || !provided || !isDeepStrictEqual(expected,provided))
                throw Error('Incompatible or missing interface '+name+' -> '+unit+'.'+fn);
            bindings[unit][fn] = bridge(from,to,fn,expected,arity);
        }
        from.instance = new WebAssembly.Instance(from.module,bindings);
        range(from,from.base,from.end-from.base);
    }
    return Object.fromEntries(Array.from(graph,([name,u])=>[name,u.instance.exports]));
}
module.exports = {link};
