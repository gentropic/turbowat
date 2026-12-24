// Translate a checked interface graph to numeric object records. No
// application names or source text enter the native linker.
const {filter,backend,build} = require('../compiler');

module.exports = function area64(graph,specs,emitter,format='raw',modules=build()) {
    const units = [...graph.values()], root = units.at(-1);
    const run = root.exports.get('run');
    if (run?.form!=='direct32' || run.arity!==1)
        throw Error('Final unit needs a direct run(i32) entry');
    const indices = new Map(), objects = [];
    let bytes = 0;
    for (const [name] of graph) {
        indices.set(name,objects.length);
        objects.push(filter(emitter,specs[name].wasm,'-c'));
        bytes += 8+65536*specs[name].interface.memory.max;
        if (!Number.isSafeInteger(bytes)) throw Error('Native memory layout overflow');
    }
    const plan = Buffer.alloc(12+40*units.length);
    plan.writeUInt32LE(units.length);
    plan.writeUInt32LE(objects.at(-1).offsets[run.index],4);
    plan.writeUInt32LE(Number(format==='elf'),8);
    const chunks = [plan];
    for (const [name,u] of graph) {
        const i = indices.get(name), obj = objects[i];
        const {min,max} = specs[name].interface.memory;
        [obj.code.length,u.imports.length,min,max,u.frameBytes].forEach((v,j)=>
            plan.writeUInt32LE(v,12+i*40+j*4));
        const edges = Buffer.alloc(16*u.imports.length);
        for (const [j,sig] of u.imports.entries()) {
            if (obj.offsets[j]!==5*j) throw Error('Invalid import relocation');
            const k = indices.get(sig.unit);
            if (k===i) throw Error('Value imports require distinct unit memories');
            const entry = objects[k].offsets[units[k].exports.get(sig.fn).index];
            const area = sig.form==='area32';
            edges.writeUInt32LE(k,16*j);
            edges.writeUInt32LE(entry,16*j+4);
            edges.writeUInt32LE(area ? sig.inputBytes+sig.outputBytes : 8*sig.arity,16*j+8);
            edges.writeInt32LE(area ? sig.outputBytes : -1,16*j+12);
        }
        chunks.push(edges,obj.code);
    }
    const image = filter(backend('app64',modules),Buffer.concat(chunks));
    if (format==='pe') {
        const memory = Buffer.alloc(8);
        memory.writeBigUInt64LE(BigInt(bytes));
        return filter(backend('pe64',modules),Buffer.concat([memory,image]));
    }
    console.error('memory bytes',bytes);
    return image;
};
