// Generate Linux x86-64 executables for a rotating, uniform tag workload.
// Run with node tools/bench_match.js DIR and python3 tools/bench_match.py DIR.
const {mkdirSync,writeFileSync}=require('node:fs');
const path=require('node:path');
const c=require('../compiler');
const {checkUnits}=require('../compiler/interface');
const area64=require('./area64');
const dir=process.argv[2];
mkdirSync(dir,{recursive:true});
const modules=c.build();
const emitter=c.backend('x86_64',modules);
for (const n of [2,4,16,64,256]) {
    const names=Array.from({length:n},(_,i)=>'V'+i);
    for (const mode of ['literal','computed']) {
        const arms=names.map((v,i)=>v+'=> '+(mode==='computed'?'(i&1)+':'')+i);
        const source=`enum Tag { ${names} }
            export fn run(rounds:i32)->i32 {
                let values=[${names.map(v=>'Tag.'+v)}]
                let i=0
                let total=0
                while i<rounds {
                    let k=match values[i&${n-1}] { ${arms} }
                    total=total+k
                    i=i+1
                }
                return total
            }`;
        const MAIN=c.compileUnit('MAIN',Buffer.from(source),modules);
        const graph=checkUnits(new Map([['MAIN',MAIN]]));
        const plan=area64.makePlan(graph,{MAIN},emitter,'elf',modules);
        const image=c.filter(c.backend('app64',modules),plan);
        writeFileSync(path.join(dir,mode+'-'+n),image,{mode:0o755});
        console.log(mode,n,MAIN.wasm.length,plan.readUInt32LE(12));
    }
}
