// Translate a checked interface graph to numeric object records. No
// application names or source text enter the native linker.
const {filter,backend,build,compile,read} = require('../compiler');
const {share} = require('../compiler/host');

// Reuse the native TWMAKE packer. APP records absolute unit and edge
// addresses in the plan, so all three emitters share one workspace.
function streamPE(plan,modules) {
    const APP = new WebAssembly.Instance(new WebAssembly.Module(backend('app64',modules))).exports;
    const {memory} = APP;
    const imports = {APP,platform:{memory}};
    function load(code) {
        return new WebAssembly.Instance(new WebAssembly.Module(share(code)),imports).exports;
    }
    imports.WIN = load(backend('win64',modules));
    imports.PACK = load(backend('pe64',modules));
    const pack = load(compile(read('make/winpack.tw'),modules));
    const out = 4096+plan.length, limit = 0x7fff0000-out;
    for (let cap=Math.min(4096,limit); cap>0; cap=Math.min(cap*2,limit)) {
        if (out+cap>memory.buffer.byteLength)
            memory.grow(Math.ceil((out+cap-memory.buffer.byteLength)/65536));
        const buf = Buffer.from(memory.buffer);
        [4096,out,cap].forEach((v,i)=>buf.writeUInt32LE(v,4*i));
        plan.copy(buf,4096);
        const size = pack.run(plan.length);
        if (size>0 && size<=cap) return buf.subarray(out,out+size);
        if (size!==-15) throw Error('Windows stream link failure '+size);
        if (cap===limit) break;
    }
    throw Error('Windows stream image exceeds signed workspace');
}

function makePlan(graph,specs,emitter,format,modules) {
    const units = [...graph.values()], root = units.at(-1);
    const run = root.exports.get('run');
    if (run?.form!=='direct32' || run.arity!==1)
        throw Error('Final unit needs a direct run(i32) entry');
    const prune = units.length>1 && format!=='raw';
    const indices = new Map(), objects = [];
    for (const [name] of graph) {
        indices.set(name,objects.length);
        objects.push(filter(emitter,specs[name].wasm,prune?'-gc':'-c'));
    }
    const plan = Buffer.alloc(12+40*units.length);
    plan.writeUInt32LE(units.length);
    plan.writeUInt32LE(objects.at(-1).offsets[run.index],4);
    plan.writeUInt32LE(Number(format==='elf'),8);
    const chunks = [plan];
    let streams = false;
    for (const [name,u] of graph) {
        const i = indices.get(name), obj = objects[i];
        const {min,max} = specs[name].interface.memory;
        [obj.code.length,u.imports.length,min,max,u.frameBytes].forEach((v,j)=>
            plan.writeUInt32LE(v,12+i*40+j*4));
        const edges = Buffer.alloc(16*u.imports.length);
        for (const [j,sig] of u.imports.entries()) {
            if (obj.offsets[j]!==5*j) throw Error('Invalid import relocation');
            const k = indices.get(sig.unit);
            if (k===undefined && sig.unit==='platform' && format!=='raw') {
                const field = require('../compiler/interface').serviceName(specs[name],sig);
                streams = true;
                edges.write(field,16*j);
                edges.writeInt32LE(units.length===1 ? field.length : -field.length,16*j+8);
                edges.writeUInt32LE(sig.params.length,16*j+12);
                continue;
            }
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
    if (streams) {
        if (run.params.length!==1 || run.params[0]!==0 || run.result!==0)
            throw Error('Stream entry must be run(i32) -> i32');
        plan.writeUInt32LE(units.length===1 ? 2 : 3,8);
    }
    if (prune) {
        const kind = plan.readUInt32LE(8);
        plan.writeUInt32LE(5,8);
        const compact = filter(backend('app64',modules),Buffer.concat(chunks));
        compact.writeUInt32LE(kind,8);
        return compact;
    }
    return Buffer.concat(chunks);
}

module.exports = function area64(graph,specs,emitter,format='raw',modules=build()) {
    const plan = makePlan(graph,specs,emitter,format,modules);
    if (format==='pe' && plan.readUInt32LE(8)>=2) return streamPE(plan,modules);
    const image = filter(backend('app64',modules),plan);
    let bytes = 0;
    for (let i=0;i<plan.readUInt32LE(0);i++) {
        bytes += 8+65536*plan.readUInt32LE(24+40*i);
        if (!Number.isSafeInteger(bytes)) throw Error('Native memory layout overflow');
    }
    if (format==='pe') {
        const memory = Buffer.alloc(8);
        memory.writeBigUInt64LE(BigInt(bytes));
        return filter(backend('pe64',modules),Buffer.concat([memory,image]));
    }
    if (plan.readUInt32LE(8)<2) console.error('memory bytes',bytes);
    return image;
};
module.exports.makePlan = makePlan;
