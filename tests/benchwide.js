// Compare native executables and Wasm from the same source and TWMAKE.
// Usage: node tests/benchwide.js OLD_TWMAKE NEW_TWMAKE
// Times include the loop, operand change and checksum. Native times also
// include process startup. Keep the comparison within each host.
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {performance} = require('node:perf_hooks');

const tools = process.argv.slice(2).map(x=>path.resolve(x));
if (!tools.length) throw Error('Pass at least one TWMAKE path');
const iterations = 1000000;
const samples = 5;
const dir = fs.mkdtempSync(path.join(os.tmpdir(),'tw-wide-'));

function measure(type,op) {
    const src = path.join(dir,'main.tw');
    fs.writeFileSync(src,`edition 0.9
export fn run(n:i32)->i32 {
    let a=${type==='i64'?'-81985529216486896i64':'0xfedcba9876543210u64'}
    let total=0${type}
    for i in 0..n {
        total+=a${op}(${type}(i)+11)
    }
    return wrap32(total^(total>>>32))
}
`);
    const variants = tools.flatMap((tool,i)=>{
        const exe = path.join(dir,i+'.exe'), wasm = path.join(dir,i+'.wasm');
        execFileSync(tool,['--make',exe,src]);
        execFileSync(tool,['--make','--wasm',wasm,src]);
        const {run}=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(wasm))).exports;
        return [{i,host:'native',call:n=>Number(execFileSync(exe,[String(n)]))},
                {i,host:'Wasm',call:run}];
    });
    const x=BigInt.asIntN(64,0xfedcba9876543210n);
    const a=type==='i64'?x:BigInt.asUintN(64,x);
    let sum=0n;
    for (let i=11n;i<11n+BigInt(iterations);i++)
        sum+=op==='/'?a/i:op==='%'?a%i:a*i;
    const expected=Number(BigInt.asIntN(32,sum^(sum>>32n)));
    for (const v of variants) {
        v.times=[];
        v.call(10000);
    }
    for (let k=0;k<samples;k++) {
        for (const v of variants) {
            const start = performance.now();
            const actual = v.call(iterations);
            v.times.push((performance.now()-start)*1e6/iterations);
            assert.equal(actual,expected);
        }
        variants.reverse();
    }
    for (const v of variants.reverse()) {
        const median = v.times.sort((a,b)=>a-b)[samples>>1];
        console.log(type,op,v.host,v.i,median.toFixed(2),'ns/iteration');
    }
}

try {
    tools.forEach((t,i)=>console.log(i,t));
    for (const type of ['i64','u64']) for (const op of ['*','/','%']) measure(type,op);
} finally { fs.rmSync(dir,{recursive:true,force:true}); }
