// Synchronous area32 host. Frame records occupy the lower page and raw
// offsets address the upper page. Embedded callers opt into file access.
const fs = require('node:fs');
const consoleIO = {
    read: b=>fs.readSync(0,b),
    write: b=>fs.writeSync(1,b),
    error: b=>fs.writeSync(2,b)
};

function session(args,io,start) {
    let index = 0, next = 0;
    const files = new Map();
    function transfer(memory,name,input) {
        if (name==='more') return Number(index<args.length);
        if (name==='close') {
            const handle = memory.readInt32LE(input);
            const file = files.get(handle);
            if (!file) return -1;
            files.delete(handle);
            file.close();
            return 0;
        }
        const p = memory.readUInt32LE(input), n = memory.readUInt32LE(input+4);
        if (p>65536 || n>65536-p) return name==='arg' ? -3 : -1;
        const buffer = memory.subarray(65536+p,65536+p+n);
        if (name==='arg') {
            if (index>=args.length) return -1;
            const arg = Buffer.from(args[index]);
            if (arg.length>n) return -2;
            index++;
            return arg.copy(buffer);
        }
        if (name==='open' || name==='create') {
            if (!n || p+n>=65536 || buffer.includes(0) || memory[65536+p+n]!==0) return -1;
            const path = Buffer.from(buffer);
            const mode = name==='open' ? 0 : memory.readUInt32LE(input+8);
            if (mode>1) return -1;
            const file = name==='open' ? io.open?.(path) : io.create?.(path,mode===1);
            if (!file) return -1;
            const handle = next++;
            files.set(handle,file);
            return handle;
        }
        if (name==='readFile' || name==='putFile') {
            const file = files.get(memory.readInt32LE(input+8));
            const method = name==='readFile' ? 'read' : 'write';
            if (!file?.[method]) return -1;
            const count = file[method](buffer);
            return Number.isInteger(count) && count>=0 && count<=n ? count : -1;
        }
        return io[name](buffer);
    }
    function service(name,getMemory) {
        return (out,input)=>{
            const memory = Buffer.from(getMemory().buffer);
            let result;
            try { result = transfer(memory,name,input); }
            catch (e) {
                if (!e.code) throw e;
                result = -1;
            }
            memory.writeInt32LE(result,out);
            return 0;
        };
    }
    try { return start(service); }
    finally {
        for (const file of files.values()) {
            try { file.close(); } catch { /* Preserve the original trap. */ }
        }
    }
}

function execute(wasm,args,io=consoleIO) {
    return session(args,io,service=>{
        const names = ['arg','read','write','error','more','open','readFile','close','create','putFile'];
        const memory = ()=>instance.exports.memory;
        const platform = Object.fromEntries(names.map(n=>[n,service(n,memory)]));
        const mod = wasm instanceof WebAssembly.Module ? wasm : new WebAssembly.Module(wasm);
        const instance = new WebAssembly.Instance(mod,{platform});
        return instance.exports.run(0);
    });
}

// Share the argument cursor and file handles, never the units' memories.
execute.units = function(units,args,io=consoleIO) {
    const root = Object.keys(units).at(-1);
    const run = units[root]?.interface?.exports.find(e=>e.fn==='run');
    if (!run || (run.form ?? units[root].interface.form)!=='direct32' ||
        run.params.length!==1 || run.params[0]!==0 || run.result!==0)
        throw Error('Stream entry must be run(i32) -> i32');
    return session(args,io,service=>require('../compiler/link').link(units,service)[root].run(0));
};

module.exports = execute;
if (require.main===module) {
    const linked = process.argv[2]==='--units';
    const end = linked ? process.argv.indexOf('--',3) : 2;
    if (linked && end<4) throw Error('Usage: node runtime/streams.js --units LIB.WAS MAIN.WAS -- [args...]');
    const args = process.argv.slice(end+1);
    const units = Object.create(null);
    if (linked) {
        for (const file of process.argv.slice(3,end)) {
            const info = JSON.parse(fs.readFileSync(file+'.twi','utf8'));
            if (units[info.unit]) throw Error('Duplicate unit '+info.unit);
            units[info.unit] = {interface:info,wasm:fs.readFileSync(file)};
        }
    }
    const invoke = linked ? execute.units : execute;
    process.exitCode = invoke(linked ? units : fs.readFileSync(process.argv[2]),args,{
        ...consoleIO,
        open(path) {
            // Only paths supplied by the caller are available to the guest.
            if (!args.some(arg=>path.equals(Buffer.from(arg)))) return null;
            const fd = fs.openSync(path,'r');
            return {read:b=>fs.readSync(fd,b),close:()=>fs.closeSync(fd)};
        }
    });
}
