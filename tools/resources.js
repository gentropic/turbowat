// Measure complete applications using one shared, independently compiled
// WATIO. Timings cover warm compiler calls and cross-links, excluding kit
// construction, process startup and writing artifacts.
const fs = require('node:fs');
const path = require('node:path');
const c = require('../compiler');
const prune = require('../compiler/prune');
const {source,images,nativeTools,selectTargets,emitTargets} = require('./twbox');
const {checkUnits} = require('../compiler/interface');

function measure(dir,bytes,targets=['linux','windows']) {
    const modules = c.build();
    const tools = nativeTools(modules,bytes);
    const input = c.read('../src/libwat/stdio.tw');
    const start = performance.now();
    const WATIO = c.compileUnit('WATIO',input,modules);
    const libraryMs = performance.now()-start;
    const results = {};
    for (const name of ['newline','double','twbox']) {
        const src = name==='twbox' ? source('twbox',true) : c.read('../examples/streams/'+name+'.tw');
        const begin = performance.now();
        const MAIN = c.compileUnit('MAIN',src,modules);
        const built = performance.now();
        const specs = {WATIO,MAIN};
        const live = prune(specs,{streams:true});
        const result = images(specs,tools,modules);
        const output = {};
        emitTargets(name,targets,result,(target,image)=>{ output[target] = image; });
        const end = performance.now();
        const units = [...live.values()];
        const services = units.flatMap(u=>u.interface.imports.filter(i=>i.unit==='platform').map(i=>i.fn));
        const row = results[name] = {
            wasm:units.reduce((n,u)=>n+u.wasm.length,0),
            services,compileMs:built-begin,linkMs:end-built
        };
        const {linux,windows,dos} = output;
        if (linux) row.elf = linux.length;
        if (windows) row.pe = windows.length;
        if (linux || windows) {
            const plan = require('./area64').makePlan(checkUnits(specs,{streams:true}),specs,tools.x64,'elf',modules);
            row.x64Pages = 0;
            for (let i=0;i<plan.readUInt32LE(0);i++) row.x64Pages += plan.readUInt32LE(24+40*i);
        }
        if (dos) {
            row.dos = dos.length;
            row.dosBytes = (dos.readUInt16LE(10)-256)*16;
            row.dosProcess = dos.length-32+row.dosBytes+4096+256;
            row.dosLayout = result.dosLayout;
        }
        if (dir) {
            const folder = path.join(dir,name);
            fs.mkdirSync(folder,{recursive:true});
            for (const [id,unit] of live) {
                fs.writeFileSync(path.join(folder,id+'.WAS'),unit.wasm);
                fs.writeFileSync(path.join(folder,id+'.WAS.twi'),JSON.stringify(unit.interface)+'\n');
            }
            emitTargets(name,Object.keys(output),output,(target,image)=>{
                const file = target==='linux' ? 'linux' : target+'.exe';
                fs.writeFileSync(path.join(folder,file),image,target==='linux' ? {mode:0o755} : {});
            });
        }
    }
    return {libraryMs,results};
}

module.exports = measure;
if (require.main===module) {
    const args = process.argv.slice(2);
    const targets = selectTargets(args);
    if (args.length>1 || args[0]?.startsWith('--'))
        throw Error('Usage: node tools/resources.js [DIR] [--target linux|windows|dos|all]');
    console.log(JSON.stringify(measure(args[0],undefined,targets),null,2));
}
