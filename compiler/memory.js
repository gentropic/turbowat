// Read the declared limits without instantiating the application.
function limits(wasm) {
    let p = 8;
    function u32() {
        let n = 0;
        for (let shift=0;shift<=28;shift+=7) {
            const b = wasm.readUInt8(p++);
            n += (b&127)*2**shift;
            if (b<128 && n<2**32) return n;
        }
        throw Error('Invalid unsigned length');
    }
    while (p<wasm.length) {
        const start = p, id = wasm[p++];
        const length = u32(), end = p+length;
        if (end>wasm.length) throw Error('Truncated section');
        if (id===5) {
            if (u32()!==1) throw Error('Expected one memory');
            const flags = u32();
            if (flags!==1 && flags!==5) throw Error('Expected bounded private memory');
            const min = u32(), max = u32();
            if (p!==end || min>max || (flags===1 && max>65536)) throw Error('Invalid memory limits');
            return {min,max,start,end,wide:flags===5};
        }
        p = end;
    }
    throw Error('Missing memory declaration');
}

function nativeMemory(wasm) {
    const {min,max,wide} = limits(wasm);
    if (wide) throw Error('Memory64 currently requires a Wasm host');
    return {min,max};
}

function validateOutput(wasm) {
    if (WebAssembly.validate(wasm)) return;
    // Some engines cap Memory64 even at validation time. Check the real
    // limits separately, then validate the same code with a zero-page
    // i64 memory. The original output bytes remain untouched.
    const {wide,start,end} = limits(wasm);
    if (!wide || !WebAssembly.validate(Buffer.concat([
        wasm.subarray(0,start),Buffer.of(5,4,1,5,0,0),wasm.subarray(end)
    ]))) {
        // Ask the engine for its reason only on failure. Never publish
        // unvalidated bytes, including on a target capability mismatch.
        try { new WebAssembly.Module(wasm); }
        catch (cause) {
            const counts = /param count of (\d+) exceeds internal limit of (\d+)/.exec(cause.message);
            if (counts) throw Object.assign(Error('Wasm host rejected signature: '+cause.message,{cause}),{
                code:'TW_HOST_SIGNATURE',physical:Number(counts[1]),limit:Number(counts[2])
            });
            throw Error('Invalid Wasm: '+cause.message,{cause});
        }
        throw Error('Invalid Wasm');
    }
}
module.exports = {nativeMemory,limits,validateOutput};
