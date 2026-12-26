// External interfaces for direct32 and generated area32 entries.
const {createHash} = require('node:crypto');
const {compile} = require('./host');
const {nativeMemory,validateOutput} = require('./memory');
const scalarBytes = new Map(Object.entries({void:4,bool:1,i8:1,u8:1,i16:2,u16:2,u32:4,i64:8,u64:8}));
const digest = wasm=>createHash('sha256').update(wasm).digest('hex');

// Read the TurboWAT subset after WebAssembly.Module has validated it.
// JS function imports alone would silently accept a wrong parameter count.
function inspect(bytes) {
    const types = [], imports = [], funcs = [], exports = new Map(), indices = new Map();
    let p = 8;
    function uint() {
        let n = 0, scale = 1;
        for (;;) {
            const b = bytes.readUInt8(p++);
            n += (b&127)*scale;
            if (b<128) return n;
            scale *= 128;
        }
    }
    function expect(b) {
        if (bytes[p++]!==b) throw Error('Expected TurboWAT i32 function ABI');
    }
    function name() {
        const n = uint();
        const start = p;
        p += n;
        return bytes.toString('utf8',start,p);
    }
    while (p<bytes.length) {
        const id = bytes[p++], length = uint(), end = p+length;
        if ([1,2,3,7].includes(id)) {
            for (let left=uint();left;left--) {
                if (id===1) {
                    expect(96);
                    const n = uint();
                    for (let i=0;i<n;i++) expect(127);
                    expect(1);
                    expect(127);
                    types.push(n);
                } else if (id===2) {
                    const unit = name(), fn = name();
                    expect(0);
                    const arity = types[uint()];
                    imports.push({unit,fn,arity});
                    funcs.push(arity);
                } else if (id===3) funcs.push(types[uint()]);
                else {
                    const fn = name(), kind = bytes[p++], index = uint();
                    if (kind===0) {
                        exports.set(fn,funcs[index]);
                        indices.set(fn,index);
                    }
                }
            }
        } else if (id===8) throw Error('Unit startup requires a linked graph');
        p = end;
    }
    return {imports,exports,indices};
}

function describe(unit,wasm,info) {
    const physical = inspect(wasm);
    const types = ['i32'], ids = new Map([[0,0]]);
    // Keep one entry per reachable shape, children before parents.
    // No recursive descent or expansion of repeated array elements.
    function intern(id) {
        const stack = [id];
        while (stack.length) {
            const t = stack.pop();
            if (ids.has(t)) continue;
            let desc;
            const shape = info.shape(t);
            if (scalarBytes.has(shape.kind)) desc = shape.kind;
            else if (shape.kind==='results') {
                const missing = shape.items.filter(child=>!ids.has(child));
                if (missing.length) { stack.push(t); for (const child of missing) stack.push(child); continue; }
                desc = {product:shape.items.map(child=>ids.get(child))};
            }
            else if (shape.kind==='record' || shape.kind==='enum') {
                const fields = shape.fields;
                const missing = fields.filter(([,child])=>child!==-1 && !ids.has(child));
                if (missing.length) {
                    stack.push(t);
                    for (const [,child] of missing) stack.push(child);
                    continue;
                }
                const members = fields.map(([key,child])=>[key,child===-1?null:ids.get(child)]);
                desc = shape.kind==='enum' ? {enum:shape.name,variants:members} : {record:shape.name,fields:members};
            } else {
                if (shape.kind!=='array') throw Error('Unsupported interface type '+shape.kind);
                const child = shape.element;
                if (!ids.has(child)) { stack.push(t,child); continue; }
                desc = {count:shape.count,element:ids.get(child)};
            }
            ids.set(t,types.length);
            types.push(desc);
        }
        return ids.get(id);
    }
    const hasVoid = i=>info.signature(i).result===1;
    const mixed = physical.imports.some((_,i)=>hasVoid(i)) ||
        Array.from(physical.indices.values()).some(hasVoid) || physical.imports.some((_,i)=>info.signature(i).form==='area32') ||
        Array.from(physical.indices.values()).some(i=>info.signature(i).form==='area32');
    let multiple = false;
    function signature(index,fn,arity) {
        const params = [], sourceParams = [];
        const sig = info.signature(index);
        for (let p=sig.first;p<sig.end;p++) {
            const {type,source} = info.parameter(p);
            params.push(intern(type));
            sourceParams.push(source);
        }
        // Source dependencies only. The binary linker still checks positional types.
        const entry = {fn,index,params,sourceParams,arity,result:0};
        if (mixed) {
            entry.form = sig.form;
            const shape = info.shape(sig.result);
            if (shape.kind==='results') {
                multiple = true;
                delete entry.result;
                entry.results = shape.items.map(intern);
            } else entry.result = intern(sig.result);
        }
        return entry;
    }
    const imports = physical.imports.map(({unit,fn,arity},index)=>
        ({unit,...signature(index,fn,arity)}));
    const exports = Array.from(physical.exports,([fn,arity])=>
        signature(physical.indices.get(fn),fn,arity));
    const typed = types.some(t=>scalarBytes.has(t));
    const format = types.includes('void') || types.some(t=>t.product) ? 'tw.interface/3.2' : types.some(t=>t.enum) ? 'tw.interface/3.1' : typed ? 'tw.interface/3.0' : multiple ? 'tw.interface/2.1' : 'tw.interface/2.0';
    const abi = mixed ? {format,frameBytes:info.frames} :
        {format:'tw.interface/1.0',form:'direct32'};
    return {...abi,unit,wasmSHA256:digest(wasm),
        memory:nativeMemory(wasm),types,imports,exports};
}

function compileUnit(unit,input,modules,block=64,options) {
    if (typeof unit!=='string' || !unit) throw Error('Expected a unit name');
    let manifest;
    const wasm = compile(input,modules,block,undefined,(wasm,_get,_base,_frames,info)=>{
        manifest = describe(unit,wasm,info);
    },options);
    return {wasm,interface:manifest};
}

function checkUnit(name,{wasm,interface:m}) {
    function requireMatch(condition,message) {
        if (!condition) throw Error(name+': '+message);
    }
    requireMatch(m && m.unit===name,'missing or misnamed interface');
    const unitResult = m.format==='tw.interface/3.2';
    const enums = unitResult || m.format==='tw.interface/3.1';
    const typed = enums || m.format==='tw.interface/3.0';
    const mixed = typed || m.format==='tw.interface/2.0' || m.format==='tw.interface/2.1';
    requireMatch(mixed ? m.form===undefined :
        m.format==='tw.interface/1.0' && m.form==='direct32','unsupported interface version or form');
    requireMatch(m.wasmSHA256===digest(wasm),'stale interface for this Wasm');
    validateOutput(wasm);
    const {min,max} = nativeMemory(wasm);
    const frameBytes = mixed ? m.frameBytes : 0;
    if (mixed) requireMatch(Number.isInteger(frameBytes) && (frameBytes>0 || (unitResult && frameBytes===0)) && frameBytes%4===0 &&
        frameBytes<=Math.min(0x7fffffff,min*65536),'invalid frame partition');
    requireMatch(m.memory?.min===min && m.memory?.max===max,'memory declaration mismatch');
    const physical = inspect(wasm);
    requireMatch(Array.isArray(m.types) && m.types[0]==='i32','expected type zero to be i32');
    const bytes = [4], packed = [false], names = new Set();
    function width(id) {
        requireMatch(m.types[id]!=='void','void is only valid as a result');
        requireMatch(Number.isInteger(id) && id>=0 && id<bytes.length,'invalid or cyclic type reference');
        return bytes[id];
    }
    const identifier = s=>typeof s==='string' && /^[a-zA-Z_]\w*$/.test(s);
    // Native project interfaces qualify nominal types with the owning
    // unit. Fields, variant labels and structural sums remain unqualified.
    const nominal = s=>identifier(s) || (unitResult && typeof s==='string' && s.split('.').every(identifier));
    for (const t of m.types.slice(1)) {
        if (typed && scalarBytes.has(t)) {
            requireMatch(t!=='void' || unitResult,'unsupported void type');
            bytes.push(scalarBytes.get(t));
            packed.push(true);
            continue;
        }
        let size = 0, hasTypedLeaf = false;
        if (unitResult && t && Array.isArray(t.product)) {
            requireMatch(Object.keys(t).length===1 && t.product.length>=2,'invalid product');
            for (const child of t.product) size += 4*Math.ceil(width(child)/4);
            requireMatch(size<=0x7fffffff,'type exceeds signed byte layout');
            bytes.push(size);
            packed.push(t.product.some(child=>packed[child]));
            continue;
        }
        requireMatch(t && typeof t==='object' && Object.keys(t).length===2,'invalid type entry');
        if (enums && Object.hasOwn(t,'enum')) {
            requireMatch((nominal(t.enum) || t.enum==='$Option' || t.enum==='$Result') && t.enum!=='i32' && !scalarBytes.has(t.enum) && !names.has(t.enum) &&
                Array.isArray(t.variants) && t.variants.length,'invalid or duplicate enum');
            if (t.enum.startsWith('$')) {
                const expected=t.enum==='$Option'?['None','Some']:['Ok','Err'];
                requireMatch(t.variants.length===2 && t.variants.every((v,i)=>v?.[0]===expected[i] &&
                    (expected[i]==='Ok' || (v[1]===null)===(expected[i]==='None'))),'invalid structural sum');
            } else names.add(t.enum);
            const seen = new Set();
            for (const variant of t.variants) {
                requireMatch(Array.isArray(variant) && variant.length===2 && identifier(variant[0]) &&
                    !seen.has(variant[0]),'invalid variant in '+t.enum);
                seen.add(variant[0]);
                if (variant[1]!==null) size = Math.max(size,width(variant[1]));
            }
            size = 4+4*Math.ceil(size/4);
            hasTypedLeaf = true;
        } else if (Object.hasOwn(t,'record')) {
            requireMatch(nominal(t.record) && t.record!=='i32' && !scalarBytes.has(t.record) && !names.has(t.record) &&
                Array.isArray(t.fields) && t.fields.length,'invalid or duplicate record');
            names.add(t.record);
            const seen = new Set();
            for (const field of t.fields) {
                requireMatch(Array.isArray(field) && field.length===2 && identifier(field[0]) &&
                    !seen.has(field[0]),'invalid field in '+t.record);
                seen.add(field[0]);
                size += width(field[1]);
                hasTypedLeaf ||= packed[field[1]];
            }
        } else {
            requireMatch(Number.isSafeInteger(t.count) && t.count>0,'invalid array count');
            size = t.count*width(t.element);
            hasTypedLeaf = packed[t.element];
        }
        requireMatch(size<=0x7fffffff,'type exceeds signed byte layout');
        bytes.push(size);
        packed.push(hasTypedLeaf);
    }
    // Components are word-aligned independently. Field offsets and
    // array strides inside each component are exact byte counts.
    const slots = id=>Math.ceil(width(id)/4);
    function verify(sig,index,fn,arity) {
        const message = 'incompatible physical signature for '+fn;
        requireMatch(sig?.fn===fn && sig.index===index && sig.arity===arity &&
            Array.isArray(sig.params),message);
        const inputs = sig.params.reduce((n,id)=>n+slots(id),0);
        if (mixed && sig.form==='area32') {
            const list = Object.hasOwn(sig,'results');
            if (!list) requireMatch(Number.isInteger(sig.result),message);
            if (list) requireMatch((typed || m.format==='tw.interface/2.1') && Array.isArray(sig.results) &&
                sig.results.length>=2 && !Object.hasOwn(sig,'result'),message);
            const results = list ? sig.results : [sig.result];
            const output = !list && m.types[sig.result]==='void' ? 1 : results.reduce((n,id)=>n+slots(id),0);
            requireMatch(arity===2,message);
            requireMatch((inputs+output)*4<=frameBytes,'insufficient frame storage for '+fn);
            return {...sig,results,inputBytes:inputs*4,outputBytes:output*4};
        }
        requireMatch((mixed ? sig.form==='direct32' && (unitResult || index>=physical.imports.length) :
            sig.form===undefined) && !Object.hasOwn(sig,'results') && (sig.result===0 || (Number.isInteger(sig.result) && m.types[sig.result]==='void')) &&
            !sig.params.some(id=>packed[id]) && inputs===arity,message);
        return {...sig,results:[sig.result],form:'direct32'};
    }
    requireMatch(Array.isArray(m.imports) && m.imports.length===physical.imports.length &&
        Array.isArray(m.exports) && m.exports.length===physical.exports.size,'symbol count mismatch');
    const imports = physical.imports.map(({unit,fn,arity},i)=>{
        requireMatch(m.imports[i]?.unit===unit,'import unit mismatch for '+fn);
        return verify(m.imports[i],i,fn,arity);
    });
    const exports = new Map();
    for (const [fn,arity] of physical.exports) {
        const sig = m.exports[exports.size];
        exports.set(fn,verify(sig,physical.indices.get(fn),fn,arity));
    }
    return {types:m.types,imports,exports,frameBytes,memory:m.memory};
}

// Compare IDs only within one unit. Across an edge, record names are
// interpreted in the provider's namespace. Visit shared subgraphs once.
function checkCall(from,expected,to,label) {
    const actual = to?.exports.get(expected.fn);
    if (!actual) throw Error(label+': missing provider');
    if (expected.form!==actual.form) throw Error(label+': calling convention mismatch');
    if (expected.params.length!==actual.params.length) throw Error(label+': parameter count mismatch');
    if (expected.results.length!==actual.results.length) throw Error(label+': result count mismatch');
    const seen = new Set();
    const kind = t=>typeof t==='string' ? t : t.product ? 'product' : t.enum ? 'enum '+t.enum : t.record ?? '['+t.count+']';
    for (let i=0;i<expected.params.length+expected.results.length;i++) {
        const j = i-expected.params.length;
        const pending = j>=0 ? [[expected.results[j],actual.results[j],
            expected.results.length===1 ? 'result' : 'result '+(j+1)]] :
            [[expected.params[i],actual.params[i],'argument '+(i+1)]];
        while (pending.length) {
            const [a,b,path] = pending.pop(), key = a+','+b;
            if (seen.has(key)) continue;
            seen.add(key);
            const x = from.types[a], y = to.types[b];
            const fail = (l,r)=>{ throw Error(label+' '+path+': expected '+l+', got '+r); };
            if (a===null || b===null) {
                if (a!==b) fail(a===null?'no payload':kind(x),b===null?'no payload':kind(y));
                continue;
            }
            if (kind(x)!==kind(y)) fail(kind(x),kind(y));
            if (typeof x==='string') continue;
            if (x.product) {
                if (x.product.length!==y.product.length) fail(x.product.length+' items',y.product.length+' items');
                for (let j=x.product.length-1;j>=0;j--) pending.push([x.product[j],y.product[j],path+'.'+j]);
            } else if (x.enum) {
                if (x.variants.length!==y.variants.length) fail(x.variants.length+' variants',y.variants.length+' variants');
                for (let j=x.variants.length-1;j>=0;j--) {
                    const [name,child] = x.variants[j];
                    if (name!==y.variants[j][0]) fail(name,y.variants[j][0]);
                    pending.push([child,y.variants[j][1],path+'.'+name]);
                }
            } else if (x.record) {
                if (x.fields.length!==y.fields.length) fail(x.fields.length+' fields',y.fields.length+' fields');
                for (let j=0;j<x.fields.length;j++)
                    if (x.fields[j][0]!==y.fields[j][0]) fail(x.fields[j][0],y.fields[j][0]);
                for (let j=x.fields.length-1;j>=0;j--) {
                    const [field,child] = x.fields[j];
                    pending.push([child,y.fields[j][1],path+'.'+field]);
                }
            } else pending.push([x.element,y.element,path+'[]']);
        }
    }
}

const arities = new Map(Object.entries({
    arg:2,read:2,write:2,error:2,more:0,open:2,readFile:3,close:1,create:3,putFile:3,fs:3
}));
function serviceName(unit,sig) {
    const {frameBytes,memory} = unit.interface;
    if (sig.unit!=='platform' || sig.params.length!==arities.get(sig.fn) ||
        sig.form!=='area32' || sig.params.some(t=>t!==0) || sig.result!==0 ||
        frameBytes!==65536 || memory.min!==2 || memory.max!==2)
        throw Error('Invalid platform signature');
    return sig.fn;
}

function checkUnits(specs,{streams=false}={}) {
    const graph = new Map();
    const entries = specs instanceof Map ? specs : Object.entries(specs);
    for (const [name,spec] of entries) graph.set(name,checkUnit(name,spec));
    for (const [name,from] of graph)
        for (const sig of from.imports) {
            if (streams && sig.unit==='platform' && !graph.has(sig.unit)) {
                serviceName(specs instanceof Map ? specs.get(name) : specs[name],sig);
                continue;
            }
            checkCall(from,sig,graph.get(sig.unit),name+' -> '+sig.unit+'.'+sig.fn);
        }
    return graph;
}

module.exports = {compileUnit,inspect,checkUnits,serviceName};
