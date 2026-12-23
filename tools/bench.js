// Report costs independently of machine-specific wall-clock thresholds.
const {performance} = require('node:perf_hooks');
const {build,compile,read,backend,filter,units} = require('../compiler');
const modules = build();
const small = backend('i8086',modules);
const large = backend('x86_64',modules);
const inputs = Object.values(units).map(name=>read('frontend/'+name+'.tw'));
const points = read('../examples/points.tw');
function median(fn) {
    fn();
    const times = Array.from({length:21},()=>{
        const start = performance.now();
        fn();
        return performance.now()-start;
    });
    return Number(times.sort((a,b)=>a-b)[10].toFixed(3));
}
const wasm = compile(points,modules);
console.log(JSON.stringify({
    node:process.version,platform:process.platform,arch:process.arch,
    median_ms:{
        bootstrap:median(build),
        rebuild_frontend:median(()=>inputs.map(input=>compile(input,modules))),
        compile_points:median(()=>compile(points,modules)),
        emit_i8086:median(()=>filter(small,wasm,'-Oz')),
        emit_x86_64:median(()=>filter(large,wasm))
    },
    bytes:{
        frontend_source:inputs.reduce((n,input)=>n+input.length,0),
        frontend_wasm:Object.values(modules).reduce((n,b)=>n+b.length,0),
        points_wasm:wasm.length,
        points_i8086:filter(small,wasm,'-Oz').length,
        points_x86_64:filter(large,wasm).length
    }
},null,2));
