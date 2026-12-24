// Link the typed graph into a position-independent System V image.
// The emitter keeps all internal calls relative to their unit.
const {filter} = require('../compiler');
const assemble = require('../tools/assemble');

module.exports = function area64(graph,specs,backend) {
    const units = [...graph.values()], root = units.at(-1);
    const run = root.exports.get('run');
    if (run?.form!=='direct32' || run.arity!==1)
        throw Error('Final unit needs a direct run(i32) entry');
    const parts = [], source = ['boot:','push rbp','mov r11,rsp','mov r9,rsi'];
    let bytes = 0, size = 0;
    for (const [name,u] of graph) {
        const {min,max} = specs[name].interface.memory;
        const obj = filter(backend,specs[name].wasm,'-c');
        u.slot = 8*(parts.length+1);
        u.label = 'unit'+parts.length;
        u.base = bytes+8;
        u.min = min;
        u.offsets = obj.offsets;
        bytes = u.base+max*65536;
        size += obj.code.length;
        if (!Number.isSafeInteger(bytes) || size>0x7fffffff)
            throw Error('Native object layout overflow');
        parts.push(obj.code);
        source.push('push 0','select_unit '+u.base+','+min,
            'cmp dword ptr [rsi-4],'+(max-min),'ja trap');
    }
    source.push('select_unit '+root.base+','+root.min,'push rdi',
        'call '+root.label+'+'+root.offsets[run.index],'mov rsp,r11','pop rbp','ret');
    let offset = 0;
    for (const [i,u] of units.entries()) {
        source.push(u.label+':');
        for (const [j,sig] of u.imports.entries()) {
            if (u.offsets[j]!==5*j) throw Error('Invalid import relocation');
            source.push('.byte 0xe9','.long gate'+i+'_'+j+'-.-4');
        }
        const skip = 5*u.imports.length;
        source.push('.incbin "body.bin",'+(offset+skip)+','+(parts[i].length-skip));
        offset += parts[i].length;
    }
    for (const [i,from] of units.entries()) {
        for (const [j,sig] of from.imports.entries()) {
            const to = graph.get(sig.unit);
            if (to===from) throw Error('Value imports require distinct unit memories');
            const fn = to.exports.get(sig.fn);
            const entry = to.label+'+'+to.offsets[fn.index];
            source.push('gate'+i+'_'+j+':');
            const args = [to.base,to.min,to.slot,from.min,entry];
            if (sig.form==='area32') {
                const total = sig.outputBytes+sig.inputBytes;
                source.push('area '+args.concat(from.slot,sig.outputBytes,total,
                    from.frameBytes-total,to.frameBytes-total).join(','));
            } else source.push('direct '+args.concat(8*sig.arity).join(','));
        }
    }
    const image = assemble(Buffer.concat(parts),source,64);
    if (image.length>0x7fffffff) throw Error('Native relative call range exceeded');
    console.error('memory bytes',bytes);
    return image;
};
