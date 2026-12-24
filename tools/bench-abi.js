// Run from the repository root with node tools/bench-abi.js.
const assert = require('node:assert/strict');
const {performance} = require('node:perf_hooks');
const {build,compile,compileUnit} = require('../compiler');
const {link} = require('../compiler/link');

// Every entry receives a mutable value and a delta, and returns one
// scalar so all four calling paths implement the same source operation.
const shapes = [
    {type:'Point',words:2,path:'',init:'Point { x:0,y:0 }'},
    ...[2,4,8].map(n=>({type:'['+n+']Point',words:2*n,path:'['+(n-1)+']'})),
    {type:'Polygon',words:33,path:'.vertices[7]',init:'Polygon { vertices:[],count:0 }'},
    ...[10,30,100].map(n=>({type:'['+n+']Polygon',words:33*n,path:'['+(n-1)+'].vertices[7]'}))
];

function fixture({type,path,init='[]'},area,separate) {
    const head = (area ? 'frames area32 ' : separate ? '' : 'frames ')+
        'struct Point { x:i32,y:i32 } struct Polygon { vertices:[16]Point,count:i32 } ';
    const signature = 'fn shift(v:'+type+',d:i32)->i32 ';
    const body = '{ v'+path+'.x=v'+path+'.x+d return v'+path+'.x+v'+path+'.y } ';
    const run = 'export fn run(n:i32)->i32 { let p:'+type+'='+init+
        ' p'+path+'.x=n p'+path+'.y=23 let r=shift(p,5) return r+p'+path+'.x }';
    if (!separate) return {main:head+signature+body+run};
    return {
        main:head+'import "lib" "shift" '+signature+run,
        lib:head+(area ? 'export area32 ' : 'export ')+signature+body
    };
}

function prepare(modules,shape,area,separate) {
    const sources = fixture(shape,area,separate);
    const {type,words} = shape;
    const row = {value:type,
        mode:area?'area32':'direct',scope:separate?'linked':'private',
        parameters:area?2:words+1+Number(!separate)};
    let instances;
    const binaries = {};
    try {
        if (separate) {
            const specs = {};
            for (const [name,src] of Object.entries(sources)) {
                specs[name] = compileUnit(name,Buffer.from(src),modules);
                binaries[name] = specs[name].wasm;
            }
            instances = link(specs);
        } else {
            const binary = compile(Buffer.from(sources.main),modules);
            binaries.main = binary;
            instances = {main:new WebAssembly.Instance(new WebAssembly.Module(binary)).exports};
        }
    } catch (e) {
        // Unframed imports currently exclude array-backed local storage.
        if (separate && !area && type!=='Point' && e.status===26)
            return {row:{...row,error:'diagnostic 26'},sources};
        // Preserve the failed case for the independent DOS compiler.
        if (area || type!=='[100]Polygon' || e.code!=='TW_HOST_SIGNATURE') throw e;
        return {row:{...row,error:e.message},sources};
    }
    row.wasmBytes = Object.values(binaries).map(b=>b.length);
    // No raw I/O. All cells written by this fixture differ from the marker.
    // Count the observed high water separately in each guest memory.
    const views = Object.values(instances).map(e=>new Uint32Array(e.memory.buffer));
    for (const v of views) v.fill(0xa5a5a5a5);
    const {run} = instances.main;
    assert.equal(run(19),66);
    row.linearBytes = views.map(v=>4*(1+v.findLastIndex(x=>x!==0xa5a5a5a5)));
    const size = 4*words;
    const resident = separate && !area && type==='Point' ? 0 : size;
    const tuple = area ? size+8 : 0;
    assert.deepEqual(row.linearBytes,separate ? [resident+tuple,area?tuple:resident] :
        [resident+(area?tuple:size)]);
    assert.equal(run(-5),18);
    return {row,sources,binaries,run};
}

function batch(run,n) {
    let sum = 0;
    const start = performance.now();
    for (let i=0;i<n;i++) sum += run(i&255);
    const elapsed = performance.now()-start;
    // Power-of-two batches start at 256, so every input occurs equally.
    assert.equal(sum,n*283);
    return elapsed;
}

function time(cases) {
    const jobs = cases.filter(c=>c.run);
    for (const job of jobs) {
        let n = 256;
        while (batch(job.run,n)<5) n *= 2;
        job.row.batch = n;
        job.samples = [];
    }
    for (let i=0;i<21;i++) {
        for (const {run,row,samples} of jobs)
            samples.push(batch(run,row.batch)*1e6/row.batch);
        jobs.reverse();
    }
    for (const {row,samples} of jobs) {
        samples.sort((a,b)=>a-b);
        row.ns = [5,10,15].map(i=>Number(samples[i].toFixed(1)));
    }
}

function cases(modules) {
    const results = [];
    for (const shape of shapes)
        for (const separate of [false,true])
            for (const area of [false,true])
                results.push(prepare(modules,shape,area,separate));
    return results;
}

// Compare exact Wasm bytes, including repeated call sites that the
// single-pass selector cannot see when it publishes a signature.
function selection(modules) {
    const rows = [];
    for (const sites of [1,3]) for (const record of [false,true])
    for (const groups of [1,2]) for (const scalars of [0,1,2])
    for (const width of [1,2,3,4,5,6,7,8,10,16]) {
        const array = '['+width+']i32';
        const params = Array.from({length:groups},(_,i)=>'v'+i+':'+array)
            .concat(Array.from({length:scalars},(_,i)=>'d'+i+':i32'));
        const args = Array(groups).fill('a').concat(Array(scalars).fill('n'));
        const call = 'r=f('+args.join(',')+') ';
        const body = ' struct P { x:i32,y:i32 } fn f('+params.join(',')+')->'+
            (record?'P':'i32')+' { let y=v0[0]'+(scalars?'+d0':'')+
            ' return '+(record?'P { x:y,y:0 }':'y')+' }'+
            ' export fn run(n:i32)->i32 { let a:'+array+'=[] let '+call.repeat(sites)+
            'return r'+(record?'.x':'')+' }';
        const [direct,area,auto] = ['frames','frames area32','frames auto']
            .map(head=>compile(Buffer.from(head+body),modules));
        const selected = auto.equals(direct) ? 'direct32' : 'area32';
        if (selected==='area32') assert.deepEqual(auto,area);
        const {run} = new WebAssembly.Instance(new WebAssembly.Module(auto)).exports;
        assert.equal(run(42),scalars?42:0);
        rows.push({sites,record,groups,scalars,width,selected,
            direct:direct.length,area:area.length,extra:auto.length-Math.min(direct.length,area.length)});
    }
    return rows;
}

if (require.main===module && process.argv.includes('--selection')) {
    console.log(JSON.stringify(selection(build()),null,2));
} else if (require.main===module) {
    const all = cases(build());
    if (process.argv.includes('--fixtures')) {
        console.log(JSON.stringify(all.filter(c=>c.row.scope==='private').map(c=>({
            ...c.row,source:c.sources.main,wasm:c.binaries?.main.toString('base64')
        }))));
    } else {
        time(all);
        console.log(JSON.stringify({node:process.version,platform:process.platform,arch:process.arch,
            cpu:require('node:os').cpus()[0].model,results:all.map(c=>c.row)},null,2));
    }
}
module.exports = {cases};
