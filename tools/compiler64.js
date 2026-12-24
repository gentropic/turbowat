// Stage zero runs the same driver emitter and linker as native rebuilds.
const {backend,units} = require('../compiler');
const {share} = require('../compiler/host');

function linkCompiler(modules,emitter=backend('x86_64',modules),
                      linker=backend('link64',modules),host=backend('driver64',modules),
                      external=false) {
    const parts = [];
    for (const id of Object.keys(units)) parts.push(Buffer.from(id+'\n'),modules[id]);
    parts.push(Buffer.from('EMIT\n'),emitter,Buffer.from('HOST\n'),host,
               Buffer.from('LINK\n'),linker,Buffer.from('END\n'));
    const input = Buffer.concat(parts);
    const emit = new WebAssembly.Instance(new WebAssembly.Module(emitter)).exports;
    const {memory} = emit;
    // An external driver supplies the two entry slots and two service jumps
    // itself. Leave the same 24-byte interface in front of the graph.
    const driver = external ? {run:()=>24} :
        new WebAssembly.Instance(new WebAssembly.Module(share(host)),{platform:{memory}}).exports;
    const link = new WebAssembly.Instance(new WebAssembly.Module(share(linker)),
        {EMIT:emit,HOST:driver,platform:{memory}}).exports;
    const end = 4096+input.length;
    if (end>0x7fff0000) throw Error('Compiler bundle exceeds signed workspace');
    if (end>memory.buffer.byteLength) memory.grow(Math.ceil((end-memory.buffer.byteLength)/65536));
    const bytes = Buffer.from(memory.buffer);
    input.copy(bytes,4096);
    const size = link.run(input.length);
    if (size<=0) throw Error('Compiler link failed: '+(-size));
    const result = Buffer.from(memory.buffer);
    const out = result.readUInt32LE(4);
    if (out!==end || out+size>result.length) throw Error('Invalid compiler output extent');
    const image = result.subarray(out,out+size);
    if (!external) return image;
    // Discard LINK's ELF header. Keep relative displacements intact.
    const graph = image.subarray(232);
    if (graph.length<=24 || graph[0]!==0xe9 || graph[5]!==0xe9)
        throw Error('Invalid external compiler entry table');
    return graph;
}
module.exports = linkCompiler;
