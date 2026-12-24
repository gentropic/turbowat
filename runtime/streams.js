// Synchronous area32 host for framed console programs. Each call carries
// two i32 arguments in the lower page. All raw offsets address the upper page.
const fs = require('node:fs');

function execute(wasm,args,io={
    read: b=>fs.readSync(0,b),
    write: b=>fs.writeSync(1,b),
    error: b=>fs.writeSync(2,b)
}) {
    let index = 0;
    function service(name) {
        return (out,input)=>{
            const p = memory.readUInt32LE(input), n = memory.readUInt32LE(input+4);
            let result = -1;
            if (p<=65536 && n<=65536-p) {
                const buffer = memory.subarray(65536+p,65536+p+n);
                if (name==='arg') {
                    if (index<args.length) {
                        const arg = Buffer.from(args[index]);
                        if (arg.length>n) result = -2;
                        else { result = arg.copy(buffer); index++; }
                    }
                } else {
                    try { result = io[name](buffer); }
                    catch (e) { if (!e.code) throw e; }
                }
            } else if (name==='arg') result = -3;
            memory.writeInt32LE(result,out);
            return 0;
        };
    }
    const platform = Object.fromEntries(['arg','read','write','error'].map(n=>[n,service(n)]));
    const mod = wasm instanceof WebAssembly.Module ? wasm : new WebAssembly.Module(wasm);
    const instance = new WebAssembly.Instance(mod,{platform});
    const memory = Buffer.from(instance.exports.memory.buffer);
    return instance.exports.run(0);
}

module.exports = execute;
if (require.main===module)
    process.exitCode = execute(fs.readFileSync(process.argv[2]),process.argv.slice(3));
