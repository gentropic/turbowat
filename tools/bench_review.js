// Compare scaling and emitted sizes. Timing is never a pass/fail condition.
const {performance} = require('node:perf_hooks');
const {execFileSync} = require('node:child_process');
const {build,backend,compile,filter,read} = require('../compiler');
const modules = build();
const emit86 = backend('i8086',modules), emit64 = backend('x86_64',modules);
const program = body=>'export fn run(n:i32)->i32 { '+body+' }';

function measure(text) {
    if (fixtures) return text;
    const src = Buffer.from(text);
    const stats = {};
    const wasm = compile(src,modules,64,undefined,undefined,{stats});
    const times = [];
    for (let i=0;i<7;i++) {
        const start = performance.now();
        compile(src,modules);
        times.push(performance.now()-start);
    }
    return {source:src.length,wasm:wasm.length,stats,ms:+times.sort((a,b)=>a-b)[3].toFixed(3)};
}

const fixtures = process.argv.includes('--fixtures');
const scaling = [];
for (const n of fixtures ? [16,32,64,128] : [128,256,512,1024]) {
    const repeat = (f,sep=' ')=>Array.from({length:n},(_,i)=>f(i)).join(sep);
    const fields = repeat(i=>'f'+i+':i32',',');
    const many = repeat(i=>'fn v'+i+'()->i32 { return 1 }');
    scaling.push({n,
        locals:measure(program(repeat(i=>'let v'+i+'=1')+' return v0')),
        scoped:measure(program(repeat(i=>'if n { let v'+i+'=1 }')+' return n')),
        fields:measure('struct P { '+fields+' } '+program('return n')),
        functions:measure(many+' '+program('return v0()')),
        nested:measure('fn id(v:i32)->i32 { return v } '+program('return '+'id('.repeat(n)+'n'+')'.repeat(n)))});
}
const sizes = {}, images = {};
for (const file of ['points','named','methods','abi/scene']) {
    const w = compile(read('../examples/'+file+'.tw'),modules);
    const binary = {plain:filter(emit86,w),Oz:filter(emit86,w,'-Oz'),
        O2:filter(emit86,w,'-O2'),x64:filter(emit64,w)};
    sizes[file] = {wasm:w.length};
    images[file] = {wasm:w.toString('base64')};
    for (const [name,bytes] of Object.entries(binary)) {
        sizes[file][name] = bytes.length;
        images[file][name] = bytes.toString('base64');
    }
}
if (fixtures) return console.log(JSON.stringify({scaling,images}));
const rows = JSON.parse(execFileSync(process.execPath,[require.resolve('./bench-abi'),'--selection']));
const choices = [1,3].map(sites=>{
    const set = rows.filter(r=>r.sites===sites);
    const worst = set.reduce((a,b)=>a.extra>=b.extra?a:b);
    return {sites,cases:set.length,larger:set.filter(r=>r.extra>0).length,worst};
});
const signatures = [];
for (const n of [999,1000,1001]) {
    const params = Array.from({length:n},(_,i)=>'p'+i+':i32').join(',');
    for (const mode of ['','frames','frames auto']) {
        const text = mode+' fn f('+params+')->i32 { return p0 } '+program('return n');
        try {
            signatures.push({n,mode,bytes:compile(Buffer.from(text),modules).length});
        } catch (err) {
            if (err.code!=='TW_HOST_SIGNATURE') throw err;
            signatures.push({n,mode,error:err.message});
        }
    }
}
console.log(JSON.stringify({node:process.version,scaling,sizes,choices,signatures},null,2));
