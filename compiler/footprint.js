// Physical backing for closed, validated DOS links only. Logical bounds
// remain those of the Wasm module. Unknown values are undefined.
const {parse,reader,calls} = require('./prune').decode;
const page = 65536;

function footprint(unit,spec,graph) {
    const full = Array(unit.memory.min).fill(page);
    const sizes = full.map(()=>16);
    const {bodies,signatures,types} = parse(spec);
    // Walk callers before callees. Forward and recursive calls can
    // reach an already analyzed body, so start those targets unknown.
    const unknown = new Set();
    const assigned = bodies.map((body,i)=>{
        const writes = new Set();
        calls(body,j=>{ if (j>=unit.imports.length+i) unknown.add(j); },j=>writes.add(j));
        return writes;
    });
    const entries = new Map();
    // APP86 stages incoming area calls at top zero in an acyclic graph.
    // Local callers, including recursive ones, have no such guarantee.
    for (const sig of unit.exports.values()) {
        if (sig.form!=='area32') continue;
        if (!reserve(0,sig.inputBytes+sig.outputBytes) || entries.has(sig.index)) return full;
        entries.set(sig.index,[0,sig.inputBytes ? sig.outputBytes : 0]);
    }

    for (const sig of unit.exports.values()) if (sig.form!=='area32') unknown.add(sig.index);
    for (const index of unknown) entries.set(index,[]);

    function reserve(addr,n) {
        if (addr===undefined || n===undefined || addr+n>sizes.length*page) return false;
        for (let i=0;i<sizes.length;i++) {
            if (addr>=(i+1)*page) continue;
            const end = Math.min(page,addr+n-i*page);
            sizes[i] = Math.max(sizes[i],16*Math.ceil(end/16));
        }
        return true;
    }

    for (let i=bodies.length-1;i>=0;i--) {
        const body = bodies[i];
        const r = reader(body), stack = [], words = new Map();
        const params = entries.get(i+unit.imports.length) || [];
        const locals = new Map(params.entries());
        for (let n=r.number();n;n--) { r.number(); r.byte(); }
        while (r.more()) {
            const op = r.byte();
            if (op===11 && !r.more()) break;
            if (op===4 && body.length-r.pos()>=4 && body.readUInt32BE(r.pos())===0x4005000b) {
                // if {} else { unreachable } end has only one continuation.
                r.take(4);
                stack.pop();
            } else if ([2,3,4,5,11,12,13,15].includes(op)) {
                // Forget the entire operand prefix at joins. Subsequent
                // pops of omitted values produce unknown. Only parameters
                // never assigned in this function survive a back edge.
                if (op>=2 && op<=4 && r.byte()!==64) return full;
                if (op===12 || op===13) r.number();
                stack.length = 0;
                words.clear();
                locals.clear();
                params.forEach((v,j)=>{ if (!assigned[i].has(j)) locals.set(j,v); });
            } else if (op===63 || op===64) {
                if (r.number()!==0) return full;
                if (op===64) stack.pop();
                stack.push(undefined);
            } else if (op===65) {
                const start = r.pos(), n = r.number(), bits = 7*(r.pos()-start);
                stack.push((bits<32 && (body[r.pos()-1]&64) ? n-2**bits : n)>>>0);
            } else if (op===32) stack.push(locals.get(r.number()));
            else if (op===33) locals.set(r.number(),stack.pop());
            else if (op===34) locals.set(r.number(),stack.at(-1));
            else if (op===26) stack.pop();
            else if (op===69 || (op>=103 && op<=105)) {
                stack.pop();
                stack.push(undefined);
            } else if ((op>=70 && op<=79) || (op>=106 && op<=120)) {
                const b = stack.pop(), a = stack.pop();
                stack.push(op===106 && a!==undefined && b!==undefined ? (a+b)>>>0 : undefined);
            } else if ([40,45,54,58].includes(op)) {
                r.number();
                const offset = r.number(), store = op>=54, width = op===40 || op===54 ? 4 : 1;
                const value = store ? stack.pop() : undefined;
                const base = stack.pop();
                if (base===undefined) {
                    if (offset<page || sizes.length!==2) return full;
                    sizes[1] = page;
                } else if (!reserve(base+offset,width)) return full;
                if (store) {
                    // Only DS words are used to prove platform buffer ranges.
                    if (offset<page) {
                        const addr = base+offset;
                        for (let k=addr-3;k<addr+width;k++) words.delete(k);
                        if (width===4 && addr<=page-4 && value!==undefined) words.set(addr,value);
                    }
                } else stack.push(undefined);
            } else if (op===16) {
                const index = r.number(), sig = unit.imports[index];
                const type = reader(types[signatures[index]]);
                type.byte();
                const arity = type.number();
                type.take(arity);
                if (stack.length<arity) return full;
                const args = stack.splice(stack.length-arity,arity);
                if (!sig) {
                    const old = entries.get(index);
                    entries.set(index,old ? old.map((v,j)=>v===args[j] ? v : undefined) : args);
                }
                if (sig?.form==='area32') {
                    const [out,input] = args;
                    if (!reserve(out,sig.outputBytes) ||
                        (sig.inputBytes && !reserve(input,sig.inputBytes))) return full;
                    if (!graph.has(sig.unit)) {
                        // DOS service record pointers are 16-bit DS offsets.
                        if (out+sig.outputBytes>page || (sig.inputBytes && input+sig.inputBytes>page))
                            return full;
                        if (!['more','close'].includes(sig.fn)) {
                            if (sizes.length!==2) return full;
                            const p = words.get(input), n = words.get(input+4);
                            if (p===undefined || n===undefined ||
                                !reserve(page+p,n+Number(sig.fn==='open'))) sizes[1] = page;
                        }
                    }
                }
                words.clear();
                for (let n=type.number();n;n--) stack.push(undefined);
            } else return full;
        }
    }
    return sizes;
}

module.exports = function backing(graph,specs) {
    const prior = new Set();
    for (const [name,u] of graph) {
        if (!specs || u.imports.some(s=>graph.has(s.unit) && !prior.has(s.unit)))
            return [...graph.values()].flatMap(v=>Array(v.memory.min).fill(page));
        prior.add(name);
    }
    return [...graph].flatMap(([name,u])=>footprint(u,specs.get(name),graph));
};
