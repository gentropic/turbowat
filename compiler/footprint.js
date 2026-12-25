// Physical backing for closed, validated DOS links only. Logical bounds
// remain those of the Wasm module. Unknown values are undefined.
const {parse,reader,calls} = require('./prune').decode;
const page = 65536;

// Exact u32, an unsigned interval [0,max], or unknown. A range is
// never evidence of an exact word address or exact buffer length.
const upper = v=>v?.max ?? v;
function join(a,b) {
    if (a===b) return a;
    if (a===undefined || b===undefined) return undefined;
    return {max:Math.max(upper(a),upper(b))};
}
function add(a,b) {
    if (a===undefined || b===undefined) return undefined;
    const max = upper(a)+upper(b);
    if (typeof a==='number' && typeof b==='number') return max>>>0;
    if (max<=0xffffffff) return {max};
}

// Collect facts at instruction boundaries, never by matching bytes in
// immediates. Only unchanged locals survive control flow. For each outer
// block, discard all locals assigned anywhere in it, including back edges.
function facts(body,call) {
    const writes = new Set(), blocks = new Map(), bounds = new Map(), tail = [];
    let depth = 0, changed, exits = false;
    calls(body,call,(op,arg,pos)=>{
        if (op===14 || op===15 || ((op===12 || op===13) && arg===depth)) exits = true;
        if (op>=2 && op<=4) {
            if (!depth) {
                changed = new Set();
                blocks.set(pos,changed);
            }
            depth++;
        }
        if (op===33 || op===34) {
            writes.add(arg);
            if (depth) changed.add(arg);
        }
        // On fallthrough from br_if (!(i <u limit)), i is bounded.
        if (op===13 && tail.length===4 && tail[0].op===32 && [32,65].includes(tail[1].op) &&
            tail[2].op===73 && tail[3].op===69) {
            bounds.set(pos,{index:tail[0].arg,limit:tail[1]});
        }
        if (op===11) {
            if (!depth) return;
            depth--;
        }
        if (tail.length===4) tail.shift();
        tail.push({op,arg});
    });
    // Aggregate returns commonly leave 0 + hidden frame parameter
    // on the stack. A branch to the function label could bypass it.
    const [zero,get,sum] = tail.slice(-3);
    let result;
    if (!exits && zero?.op===65 && zero.arg===0 && get?.op===32 &&
        sum?.op===106 && !writes.has(get.arg)) result = get.arg;
    return {blocks,bounds,result};
}

function footprint(unit,spec,graph) {
    const full = Array(unit.memory.min).fill(page);
    const sizes = full.map(()=>16);
    const {bodies,signatures,types} = parse(spec);
    // Walk callers before callees. Forward and recursive calls can
    // reach an already analyzed body, so start those targets unknown.
    const unknown = new Set();
    const info = bodies.map((body,i)=>facts(body,j=>{
        if (j>=unit.imports.length+i) unknown.add(j);
    }));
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

    function reserve(addr,n,offset=0) {
        const end = upper(addr);
        if (!Number.isInteger(end) || !Number.isInteger(n) || end+offset+n>sizes.length*page) return false;
        for (let i=0;i<sizes.length;i++) {
            if ((typeof addr==='number' ? addr : 0)+offset>=(i+1)*page) continue;
            const bytes = Math.min(page,end+offset+n-i*page);
            sizes[i] = Math.max(sizes[i],16*Math.ceil(bytes/16));
        }
        return true;
    }

    for (let i=bodies.length-1;i>=0;i--) {
        const body = bodies[i];
        const r = reader(body), stack = [], words = new Map();
        const params = entries.get(i+unit.imports.length) || [];
        let locals = new Map(params.entries()), stable, depth = 0;
        for (let n=r.number();n;n--) { r.number(); r.byte(); }
        while (r.more()) {
            const pos = r.pos(), op = r.byte();
            if (op===11 && !r.more()) break;
            if (op===4 && body.length-r.pos()>=4 && body.readUInt32BE(r.pos())===0x4005000b) {
                // if {} else { unreachable } end has only one continuation.
                r.take(4);
                stack.pop();
            } else if ([2,3,4,5,11,12,13,14,15].includes(op)) {
                // Forget the entire operand prefix at joins. Subsequent
                // pops of omitted values produce unknown.
                const changed = info[i].blocks.get(pos);
                if (changed) {
                    stable = new Map(locals);
                    for (const index of changed) stable.delete(index);
                }
                if (op>=2 && op<=4) {
                    if (r.byte()!==64) return full;
                    depth++;
                }
                if (op===12 || op===13) r.number();
                if (op===14) {
                    for (let n=r.number();n;n--) r.number();
                    r.number();
                }
                const bound = info[i].bounds.get(pos);
                const limit = bound?.limit;
                const max = limit?.op===32 ? upper(locals.get(limit.arg)) : limit?.arg;
                stack.length = 0;
                words.clear();
                if (depth) locals = new Map(stable);
                if (op===11) depth--;
                if (max>0) locals.set(bound.index,{max:max-1});
            } else if (op===63 || op===64) {
                if (r.number()!==0) return full;
                if (op===64) stack.pop();
                stack.push(undefined);
            } else if (op===65) {
                stack.push(r.i32());
            } else if (op===32) stack.push(locals.get(r.number()));
            else if (op===33) locals.set(r.number(),stack.pop());
            else if (op===34) locals.set(r.number(),stack.at(-1));
            else if (op===26) stack.pop();
            else if (op===69 || (op>=103 && op<=105)) {
                stack.pop();
                stack.push(undefined);
            } else if ((op>=70 && op<=79) || (op>=106 && op<=120)) {
                const b = stack.pop(), a = stack.pop();
                if (op===106) stack.push(add(a,b));
                else if (op===108 && upper(a)*upper(b)<=0xffffffff) {
                    const max = upper(a)*upper(b);
                    stack.push(typeof a==='number' && typeof b==='number' ? max : {max});
                } else stack.push(undefined);
            } else if ([40,45,54,58].includes(op)) {
                r.number();
                const offset = r.number(), store = op>=54, width = op===40 || op===54 ? 4 : 1;
                const value = store ? stack.pop() : undefined;
                const base = stack.pop();
                if (base===undefined) {
                    if (offset<page || sizes.length!==2) return full;
                    sizes[1] = page;
                } else if (!reserve(base,width,offset)) return full;
                if (store) {
                    // Only DS words are used to prove platform buffer ranges.
                    if (offset<page && typeof base!=='number') words.clear();
                    else if (offset<page) {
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
                    entries.set(index,old ? old.map((v,j)=>join(v,args[j])) : args);
                }
                if (sig?.form==='area32') {
                    const [out,input] = args;
                    if (!reserve(out,sig.outputBytes) ||
                        (sig.inputBytes && !reserve(input,sig.inputBytes))) return full;
                    if (!graph.has(sig.unit)) {
                        // DOS service record pointers are 16-bit DS offsets.
                        if (upper(out)+sig.outputBytes>page || (sig.inputBytes && upper(input)+sig.inputBytes>page))
                            return full;
                        if (!['more','close'].includes(sig.fn)) {
                            if (sizes.length!==2) return full;
                            const p = words.get(input), n = words.get(input+4);
                            if (typeof input!=='number' || typeof p!=='number' || typeof n!=='number' ||
                                !reserve(page+p,n+Number(sig.fn==='open'))) sizes[1] = page;
                        }
                    }
                }
                words.clear();
                const result = info[index-unit.imports.length]?.result;
                for (let n=type.number();n;n--) stack.push(result===undefined ? undefined : args[result]);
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
