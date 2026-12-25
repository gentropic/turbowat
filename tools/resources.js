// Measure complete applications using one shared, independently compiled
// WATIO. Timings cover warm compiler calls and cross-links, excluding kit
// construction, process startup and writing artifacts.
const fs = require('node:fs');
const path = require('node:path');
const c = require('../compiler');
const prune = require('../compiler/prune');
const {source,images} = require('./twbox');
const {checkUnits} = require('../compiler/interface');

function measure(dir,bytes) {
    const modules = c.build();
    const tools = {near:c.backend('near',modules),streams86:c.backend('streams86',modules),
        x64:c.backend('x86_64',modules)};
    tools.dosLink = require('./area86').watio(modules,bytes);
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
        const {dos,linux,windows,dosLayout} = images(specs,tools,modules);
        const end = performance.now();
        const plan = require('./area64').makePlan(checkUnits(specs,{streams:true}),specs,tools.x64,'elf',modules);
        const units = [...live.values()];
        const services = units.flatMap(u=>u.interface.imports.filter(i=>i.unit==='platform').map(i=>i.fn));
        let pages = 0;
        for (let i=0;i<plan.readUInt32LE(0);i++) pages += plan.readUInt32LE(24+40*i);
        results[name] = {
            wasm:units.reduce((n,u)=>n+u.wasm.length,0),
            dos:dos.length,elf:linux.length,pe:windows.length,
            dosProcess:dos.length-32+16*dos.readUInt16LE(10)+256,
            dosLayout,dosBytes:(dos.readUInt16LE(10)-256)*16,x64Pages:pages,
            services,compileMs:built-begin,linkMs:end-built
        };
        if (dir) {
            const folder = path.join(dir,name);
            fs.mkdirSync(folder,{recursive:true});
            for (const [id,unit] of live) {
                fs.writeFileSync(path.join(folder,id+'.WAS'),unit.wasm);
                fs.writeFileSync(path.join(folder,id+'.WAS.twi'),JSON.stringify(unit.interface)+'\n');
            }
            fs.writeFileSync(path.join(folder,'dos.exe'),dos);
            fs.writeFileSync(path.join(folder,'windows.exe'),windows);
            fs.writeFileSync(path.join(folder,'linux'),linux,{mode:0o755});
        }
    }
    return {libraryMs,results};
}

module.exports = measure;
if (require.main===module) console.log(JSON.stringify(measure(process.argv[2]),null,2));
