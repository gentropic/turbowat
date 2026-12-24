// Single-unit application linker. The two native emitters supply all
// guest code. Fixed-size calls and jumps bind to a small platform shim.
const {filter} = require('../compiler');
const assemble = require('./assemble');
const near = require('./near');

function emit(body,sites,bits,extra=[],windows=false) {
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
    if (windows) return assemble(body,source,64,'streams-win64.s');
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

// WIN shares its PE32+ header and import builder with the
// compiler. The linker leaves a 232-byte prefix ahead of the raw code.
function windowsImage(tool,code) {
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(tool)).exports;
    const out = 4096, end = out+2048+code.length;
    if (end>memory.buffer.byteLength) memory.grow(Math.ceil((end-memory.buffer.byteLength)/65536));
    const bytes = Buffer.from(memory.buffer);
    bytes.writeUInt32LE(out,4);
    bytes.writeUInt32LE(code.length,8);
    code.copy(bytes,out+232);
    const n = run(-1);
    if (n<1536+code.length || out+n>end) throw Error('Invalid Windows stream image');
    return bytes.subarray(out,out+n);
}

function bindings(unit) {
    const {imports,exports,frameBytes,memory} = unit.interface;
    const run = exports.find(e=>e.fn==='run');
    if ((imports.length && frameBytes!==65536) || memory.min!==2 || memory.max!==2 ||
        (run?.form ?? unit.interface.form)!=='direct32' || run.arity!==1 || run.params[0]!==0 || run.result!==0) throw Error('Expected a framed stream application');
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
    return {names,run};
}

function object64(unit,tools,{names,run}) {
    const {code,offsets} = filter(tools.x64,unit.wasm,'-c');
    const jumps = names.map((name,i)=>[offsets[i],name]);
    const labels = ['image:', '.set guest_run,image+'+offsets[run.index]];
    return {code,jumps,labels,entry:offsets[run.index]};
}

function windows({code,jumps,labels},tools) {
    return windowsImage(tools.win64,emit(code,jumps,64,labels,true));
}

module.exports = function images(unit,tools) {
    const {names,run} = bindings(unit);
    let site;
    const sites = [];
    const bridge = {
        begin(){}, site(p){ site=p; }, arity(){ return 2; }, define(){ return 0; },
        relocate(i){ sites.push([site,names[i]]); return 0; },
        finish(body){ return emit(body,sites,32); }
    };
    const dos = near(tools.near,Buffer.from('BOX\n'),{checked:{BOX:unit},bridge});
    const obj = object64(unit,tools,{names,run});
    const linux = emit(obj.code,obj.jumps,64,obj.labels);
    return {dos,linux,windows:windows(obj,tools)};
};

// The CLI uses the same binding table and PE emitter as native TW and
// TWMAKE. Keep the all-target builder above as an assembly oracle.
module.exports.windows = (unit,tools)=>{
    const {code,jumps,entry} = object64(unit,tools,bindings(unit));
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(tools.win64)).exports;
    const table = 4096, src = table+16*jumps.length, out = src+code.length;
    let cap = 4096;
    for (;;) {
        if (out+cap>0x7fff0000) throw Error('Windows stream image too large');
        if (out+cap>memory.buffer.byteLength)
            memory.grow(Math.ceil((out+cap-memory.buffer.byteLength)/65536));
        const bytes = Buffer.from(memory.buffer);
        [table,out,cap,jumps.length,entry,src,code.length].forEach((x,i)=>bytes.writeUInt32LE(x,i*4));
        jumps.forEach(([offset,name],i)=>{
            if (offset!==5*i) throw Error('Invalid platform relocation');
            const p = table+16*i;
            bytes.write(name,p);
            bytes.writeUInt32LE(name.length,p+8);
            bytes.writeUInt32LE(unit.interface.imports[i].params.length,p+12);
        });
        code.copy(bytes,src);
        const n = run(-2);
        if (n===-15) { cap *= 2; continue; }
        if (n<1536+code.length || n>cap) throw Error('Invalid Windows stream image');
        return bytes.subarray(out,out+n);
    }
};
