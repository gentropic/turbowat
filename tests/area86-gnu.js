// Native relocation for a checked graph. Only integer offsets and widths
// enter the assembler. Names stay in the verified interface maps.
const assemble = require('../tools/assemble');

module.exports = function area86(graph) {
    const units = [...graph.values()], root = units.at(-1);
    const run = root.exports.get('run');
    if (run?.form!=='direct32' || run.arity!==1)
        throw Error('Final unit needs a direct run(i32) entry');
    if (units.length*6>=65536) throw Error('Unit descriptors exceed the 8086 stack segment');
    for (const [i,u] of units.entries()) {
        u.slot = 6*i;
        u.entries = new Map();
        for (const sig of u.imports)
            if (graph.get(sig.unit)===u) throw Error('Value imports require distinct unit memories');
    }
    let index = 0, current, site;
    const refs = new Map();
    return {
        begin() { current = units[index++]; },
        site(p) { site = p; },
        arity(i) { return current.imports[i].arity; },
        define(i,p) { current.entries.set(i,p); return 0; },
        relocate(i) {
            const sig = current.imports[i];
            if (!refs.has(sig)) refs.set(sig,{from:current,sites:[]});
            refs.get(sig).sites.push(site);
            return 0;
        },
        finish(body,capacity) {
            const source = ['boot:', 'mov word ptr ss:['+root.slot+'],ds',
                'mov word ptr ss:['+(root.slot+2)+'],es',
                'mov bx,4','xor ax,ax','clear_tops:', 'mov ss:[bx],ax',
                'add bx,6','cmp bx,'+(root.slot+4),'jbe clear_tops',
                'jmp image+'+root.entries.get(run.index)];
            const patches = [[2]];
            for (const [sig,{from,sites}] of refs) {
                const to = graph.get(sig.unit), fn = to.exports.get(sig.fn);
                const target = to.entries.get(fn.index);
                if (target===undefined) throw Error('Unresolved native target');
                source.push('gate'+patches.length+':');
                if (sig.form==='area32') {
                    const output = sig.outputBytes/4, total = output+sig.inputBytes/4;
                    source.push('area '+[from.slot,to.slot,target,output,total,
                        from.frameBytes/4-total,to.frameBytes/4-total].join(','));
                } else source.push('direct '+[to.slot,target,4*sig.arity].join(','));
                patches.push(sites);
            }
            // The temporary symbol vector is outside the executable image.
            source.push('.word boot');
            for (let i=1;i<patches.length;i++) source.push('.word gate'+i);
            const image = assemble(body,source,32);
            const size = image.length-2*patches.length;
            if (size>capacity || size>65536) throw Error('Native area32 code exceeds image capacity');
            for (const [i,sites] of patches.entries()) {
                const target = image.readUInt16LE(size+2*i);
                for (const p of sites) {
                    if (body[p]!==0xe8 || target<body.length || target>=size)
                        throw Error('Invalid native call relocation');
                    image.writeUInt16LE((target-p-3)&65535,p+1);
                }
            }
            return image.subarray(0,size);
        }
    };
};
