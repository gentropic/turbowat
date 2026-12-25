// Translate the verified interface graph and near emitter events into
// numeric records. APP86 owns gate layout, code emission and relocation.
const {filter,backend,build} = require('../compiler');

module.exports = function area86(graph,streams=false,specs) {
    const units = [...graph.values()], root = units.at(-1);
    const run = root.exports.get('run');
    if (run?.form!=='direct32' || run.arity!==1)
        throw Error('Final unit needs a direct run(i32) entry');
    if (units.length*6+8>65536) throw Error('Unit descriptors exceed the 8086 stack segment');
    for (const [i,u] of units.entries()) {
        u.index = i;
        u.entries = new Map();
        for (const sig of u.imports)
            if (graph.get(sig.unit)===u) throw Error('Value imports require distinct unit memories');
    }
    const modules = build();
    let layout = units.length;
    if (streams) {
        if (units.length>15) throw Error('DOS image exceeds the 8086 address space');
        units.forEach(({memory:{min,max}},i)=>{
            if (min!==max || (min!==1 && min!==2)) throw Error('DOS streams need one or two fixed pages');
            if (min===1) layout |= 256<<i;
        });
    }
    // The upper byte disables unused services. Unset bits keep the
    // single-unit recovery adapter's full dictionary compatible.
    if (streams && units.length) {
        const names = ['more','close','open','readFile','read','write','error','arg'];
        let omitted = 255;
        for (const u of units) for (const sig of u.imports) {
            if (sig.unit==='platform' && !graph.has('platform')) {
                const index = names.indexOf(sig.fn);
                if (index<0) throw Error('Unbound DOS service '+sig.fn);
                omitted &= ~(1<<index);
            }
        }
        layout = (layout | (omitted<<24))>>>0;
    }
    const sizes = streams && require('../compiler/footprint')(graph,specs);
    const adapter = streams && require('./stream-images').dosAdapter(
        backend('streams86',modules),layout,sizes.some(n=>n<65536) ? sizes : []);
    if (streams && (run.params.length!==1 || run.params[0]!==0 || run.result!==0))
        throw Error('Stream entry must be run(i32) -> i32');
    const hosted = sig=>adapter && sig.unit==='platform' && !graph.has(sig.unit);
    let index = 0, current, site;
    const refs = new Map(), sites = [];
    return {
        sizes,
        begin() { current = units[index++]; },
        site(p) { site = p; },
        arity(i) {
            const sig = current.imports[i];
            return hosted(sig) ? adapter.binding(sig.fn) : sig.arity;
        },
        define(i,p) { current.entries.set(i,p); return 0; },
        relocate(i) {
            const sig = current.imports[i];
            if (hosted(sig)) return 0;
            if (!refs.has(sig)) refs.set(sig,{from:current,index:refs.size});
            sites.push([site,refs.get(sig).index]);
            return 0;
        },
        finish(body,capacity) {
            const plan = Buffer.alloc(16+body.length+4*units.length+20*refs.size+8*sites.length);
            let p = 0;
            function put(n) {
                if (!Number.isInteger(n)) throw Error('Unresolved native target');
                p = plan.writeInt32LE(n,p);
            }
            put(body.length);
            put(root.entries.get(run.index));
            put(units.length);
            put(refs.size);
            p += body.copy(plan,p);
            for (const u of units) put(u.frameBytes);
            for (const [sig,{from}] of refs) {
                const to = graph.get(sig.unit);
                put(from.index);
                put(to.index);
                put(to.entries.get(to.exports.get(sig.fn).index));
                const area = sig.form==='area32';
                put(area ? sig.inputBytes+sig.outputBytes : 4*sig.arity);
                put(area ? sig.outputBytes : -1);
            }
            for (const [offset,edge] of sites) {
                put(offset);
                put(edge);
            }
            const image = filter(backend('app86',modules),plan,{parameter:adapter ? adapter.prefix : 0});
            if (image.length>capacity) throw Error('Native area32 code exceeds image capacity');
            return adapter ? adapter.finish(image) : image;
        }
    };
};
