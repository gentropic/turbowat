// Single-unit application linker. The two native emitters supply all
// guest code. Fixed-size calls and jumps bind to a small platform shim.
const {filter} = require('../compiler');

function emit(body,sites,bits,extra=[],windows=false) {
    const assemble = require('./assemble');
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

const {serviceName} = require('../compiler/interface');

function bindings(unit) {
    const {imports,exports,frameBytes,memory} = unit.interface;
    const run = exports.find(e=>e.fn==='run');
    if ((imports.length && frameBytes!==65536) || memory.min!==2 || memory.max!==2 ||
        (run?.form ?? unit.interface.form)!=='direct32' || run.arity!==1 || run.params[0]!==0 || run.result!==0) throw Error('Expected a framed stream application');
    // The physical area32 call always carries two offsets, including
    // for a source signature with zero or three arguments.
    const names = imports.map(sig=>serviceName(unit,sig));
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

// Pass the same single-unit plan and service records as native TWMAKE.
function linuxImage(unit,tools,obj) {
    const {code,jumps,entry} = obj;
    const plan = Buffer.alloc(52+16*jumps.length);
    [1,entry,2,code.length,jumps.length,2,2,65536].forEach((v,i)=>plan.writeUInt32LE(v,4*i));
    records(plan,52,unit,jumps);
    return filter(tools.app64,Buffer.concat([plan,code]));
}

function records(bytes,table,unit,jumps) {
    jumps.forEach(([offset,name],i)=>{
        if (offset!==5*i) throw Error('Invalid platform relocation');
        const p = table+16*i;
        bytes.write(name,p);
        bytes.writeUInt32LE(name.length,p+8);
        bytes.writeUInt32LE(unit.interface.imports[i].params.length,p+12);
    });
}

function dosAdapter(tool,count,sizes=[]) {
    const table = Buffer.alloc(4*sizes.length);
    sizes.forEach((bytes,i)=>table.writeUInt32LE(bytes/16,4*i));
    const parameter = sizes.length ? (count | 0x800000)>>>0 : count;
    const template = filter(tool,table,{parameter});
    const end = template.length-2;
    const services = new Map();
    for (let p=template.readUInt16LE(end); p<end; p+=11)
        services.set(template.toString('ascii',p+1,p+1+template[p]),template.readUInt16LE(p+9));
    return {
        prefix:template.readUInt16LE(end),
        binding(name){
            const offset = services.get(name);
            if (offset===undefined) throw Error('Unbound DOS service');
            return (offset<<16)|2;
        },
        finish(body){ return filter(tool,Buffer.concat([table,body]),{parameter}); }
    };
}
function dosImage(unit,tools,names) {
    const adapter = dosAdapter(tools.streams86,1);
    const bridge = {
        begin(){}, site(){}, define(){return 0;}, relocate(){return 0;},
        arity(i){ return adapter.binding(names[i]); },
        finish:adapter.finish
    };
    return require('./near')(tools.near,Buffer.from('BOX\n'),{checked:{BOX:unit},bridge});
}

function referenceDOS(unit,tools,names) {
    let site;
    const sites = [];
    const bridge = {
        begin(){}, site(p){ site=p; }, arity(){ return 2; }, define(){ return 0; },
        relocate(i){ sites.push([site,names[i]]); return 0; },
        finish(body){ return emit(body,sites,32); }
    };
    return require('./near')(tools.near,Buffer.from('BOX\n'),{checked:{BOX:unit},bridge});
}

// Each target is linked only when requested. Share the x64 object between
// PE and ELF without making either format depend on the other's packer.
module.exports = function images(unit,tools,reference=false) {
    const spec = bindings(unit);
    let obj;
    return {
        get linux() {
            obj ??= object64(unit,tools,spec);
            return reference ? emit(obj.code,obj.jumps,64,obj.labels) : linuxImage(unit,tools,obj);
        },
        get windows() {
            obj ??= object64(unit,tools,spec);
            return reference ? windows(obj,tools) : windowsNative(unit,tools,obj);
        },
        get dos() {
            const build = reference ? referenceDOS : dosImage;
            // Discard unreachable writable services from legacy stdio.
            // Reachable unsupported services still fail to bind.
            if (spec.names.includes('create') || spec.names.includes('putFile')) {
                const id = unit.interface.unit;
                const live = require('../compiler/prune')({[id]:unit},{streams:true}).get(id);
                return build(live,tools,bindings(live).names);
            }
            return build(unit,tools,spec.names);
        }
    };
};

// The CLI uses the same binding table and PE emitter as native TW and
// TWMAKE. Select the assembly oracle explicitly with --reference.
module.exports.windows = (unit,tools)=>module.exports(unit,tools).windows;
function windowsNative(unit,tools,{code,jumps,entry}) {
    const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(tools.win64)).exports;
    const table = 4096, src = table+16*jumps.length, out = src+code.length;
    let cap = 4096;
    for (;;) {
        if (out+cap>0x7fff0000) throw Error('Windows stream image too large');
        if (out+cap>memory.buffer.byteLength)
            memory.grow(Math.ceil((out+cap-memory.buffer.byteLength)/65536));
        const bytes = Buffer.from(memory.buffer);
        [table,out,cap,jumps.length,entry,src,code.length].forEach((x,i)=>bytes.writeUInt32LE(x,i*4));
        records(bytes,table,unit,jumps);
        code.copy(bytes,src);
        const n = run(-2);
        if (n===-15) { cap *= 2; continue; }
        if (n<1536+code.length || n>cap) throw Error('Invalid Windows stream image');
        return bytes.subarray(out,out+n);
    }
};
module.exports.dosAdapter = dosAdapter;
