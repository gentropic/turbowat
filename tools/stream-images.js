// Single-unit application linker. The two native emitters supply all
// guest code. Fixed-size calls and jumps bind to a small platform shim.
const {filter} = require('../compiler');
const assemble = require('./assemble');
const near = require('./near');

function emit(body,sites,bits,extra=[]) {
    const source = [...extra];
    let p = 0;
    function copy(end) {
        if (end<p || end>body.length) throw Error('Invalid relocation order');
        if (end>p) source.push('.incbin "body.bin",'+p+','+(end-p));
    }
    for (const [site,name] of sites) {
        copy(site);
        if (body[site] !== (bits===64 ? 0xe9 : 0xe8)) throw Error('Bad platform relocation');
        source.push(bits===64 ? '.byte 0xe9\n.long host_'+name+'-.-4' : 'call host_'+name);
        p = site+(bits===64 ? 5 : 3);
    }
    copy(body.length);
    if (bits===64) return assemble(body,source,64,'streams64.s',true);
    source.push('.balign 16');
    const image = assemble(body,source,32,'dos/streams86.s');
    if (image.length>65536) throw Error('DOS application exceeds one code segment');
    const size = image.length+32;
    const header = Buffer.alloc(32);
    // Two zeroed pages and a separate 4 KiB stack above the load image.
    [0x5a4d,size%512,Math.ceil(size/512),0,2,8448,8448,image.length/16+8192,
        4096,0,0,0,28].forEach((n,i)=>header.writeUInt16LE(n,2*i));
    return Buffer.concat([header,image]);
}

module.exports = function images(unit,tools) {
    const {imports,exports,frameBytes,memory} = unit.interface;
    const run = exports.find(e=>e.fn==='run');
    if ((imports.length && frameBytes!==65536) || memory.min!==2 || memory.max!==2 ||
        (run?.form ?? unit.interface.form)!=='direct32' || run.arity!==1) throw Error('Expected a framed stream application');
    // The physical area32 call always carries two offsets, including
    // for a source signature with zero or three arguments.
    const arities = new Map(Object.entries({
        arg:2,read:2,write:2,error:2,more:0,open:2,readFile:3,close:1
    }));
    const names = imports.map(sig=>{
        if (sig.unit!=='platform' || sig.params.length!==arities.get(sig.fn) ||
            sig.form!=='area32' || sig.params.some(t=>t!==0) || sig.result!==0)
            throw Error('Invalid platform signature');
        return sig.fn;
    });
    let site;
    const sites = [];
    const bridge = {
        begin(){}, site(p){ site=p; }, arity(){ return 2; }, define(){ return 0; },
        relocate(i){ sites.push([site,names[i]]); return 0; },
        finish(body){ return emit(body,sites,32); }
    };
    const dos = near(tools.near,Buffer.from('BOX\n'),{checked:{BOX:unit},bridge});
    const {code,offsets} = filter(tools.x64,unit.wasm,'-c');
    const linux = emit(code,names.map((name,i)=>[offsets[i],name]),64,
        ['image:', '.set guest_run,image+'+offsets[run.index]]);
    return {dos,linux};
};
