// Synchronous area32 host. Frame records occupy the lower page and raw
// offsets address the upper page. Embedded callers opt into file access.
const fs = require('node:fs');
const consoleIO = {
    read: b=>fs.readSync(0,b),
    write: b=>fs.writeSync(1,b),
    error: b=>fs.writeSync(2,b)
};

const errors = new Map(Object.entries({
    EPERM:1,ENOENT:2,EIO:5,EBADF:9,EACCES:13,EEXIST:17,EXDEV:18,ENOTDIR:20,
    EISDIR:21,EINVAL:22,ENOSPC:28,EROFS:30,ENAMETOOLONG:36,ENOSYS:38,ENOTEMPTY:39,ENOTSUP:95
}));

// Host metadata uses BigInt for values which may exceed JS precision.
// Accept either a numeric kind or a Node bigint Stats object.
function metadata(raw,stat) {
    if (!stat) return -2;
    const kind = stat.kind ?? (stat.isSymbolicLink?.() ? 4 : stat.isDirectory?.() ? 2 : stat.isFile?.() ? 1 : 3);
    function integer(value) {
        if (typeof value==='bigint' || Number.isSafeInteger(value)) return BigInt(value);
        throw Object.assign(Error('inexact metadata'),{code:'EINVAL'});
    }
    const volume = integer(stat.dev), id = integer(stat.ino);
    if (volume<0n || volume>=1n<<64n || id<0n || id>=1n<<128n || ![1,2,3,4].includes(kind)) return -22;
    function time(value,offset) {
        const ns = integer(value);
        const fraction = (ns%1000000000n+1000000000n)%1000000000n;
        raw.writeBigInt64LE((ns-fraction)/1000000000n,offset);
        raw.writeUInt32LE(Number(fraction),offset+8);
    }
    raw.writeInt32LE(kind);
    raw.writeUInt32LE(Number(stat.mode ?? 0),4);
    raw.writeBigUInt64LE(integer(stat.size ?? 0),8);
    time(stat.mtimeNs ?? 0,16);
    raw.writeBigUInt64LE(volume,32);
    raw.writeBigUInt64LE(BigInt.asUintN(64,id),40);
    raw.writeBigUInt64LE(id>>64n,48);
    time(stat.atimeNs ?? 0,56);
    return 0;
}

function session(args,io,start) {
    let index = 0, next = 0;
    const files = new Map();
    const directories = new Set();
    function acquire(file,dir=false) {
        if (!file) return -13;
        const handle = next++;
        files.set(handle,file);
        if (dir) directories.add(handle);
        return handle;
    }
    function filesystem(raw,op,a,b) {
        const file = files.get(a);
        const dir = directories.has(a);
        if (op===0) return io.windowsPaths ? 2 : 0;
        if (op===17) {
            if (a<0 || a>2) return -9;
            return io.standardInfo ? metadata(raw,io.standardInfo(a)) : -38;
        }
        if (op===2 || op===5 || op===11 || op===12 || op===16) {
            if (!file || dir!==(op===11 || op===12)) return -9;
            if (op===2) return file.stat ? metadata(raw,file.stat()) : -38;
            if (op===16) {
                if (!file.rewind) return -38;
                return file.rewind()===false ? -5 : 0;
            }
            if (op===5) {
                if (!file.truncate) return -38;
                return file.truncate()===false ? -5 : 0;
            }
            if (op===12) {
                files.delete(a);
                directories.delete(a);
                return file.close()===false ? -5 : 0;
            }
            const entry = file.read();
            if (entry===null) return 0;
            const name = Buffer.from(entry);
            if (!name.length || name.includes(0) || name.length>raw.length-4) return -22;
            return name.copy(raw,4);
        }
        function path(p,n) {
            if (n<=0 || p+n>=raw.length || raw[p+n]!==0) return null;
            const bytes = Buffer.from(raw.subarray(p,p+n));
            return bytes.includes(0) ? null : bytes;
        }
        const first = path(0,a);
        if (!first) return -22;
        if (op===14) return io.statLink ? metadata(raw,io.statLink(first)) : -38;
        if (op===1) return io.stat ? metadata(raw,io.stat(first)) : -38;
        const method = [null,null,null,'createExclusive','openUpdate',null,'rename',
            'remove','mkdir','rmdir','openDir',null,null,'open',null,'createPrivate'][op];
        if (!method || !io[method]) return -38;
        if (op===6) {
            const second = path(a+1,b);
            if (!second) return -22;
            return io.rename(first,second)===false ? -5 : 0;
        }
        const result = io[method](first);
        if (op===13) return result ? acquire(result) : -2;
        if (op===3 || op===4 || op===10 || op===15) return acquire(result,op===10);
        return result===false ? -5 : 0;
    }
    function transfer(memory,name,input) {
        if (name==='fs') return filesystem(memory.subarray(65536,131072),
            memory.readInt32LE(input),memory.readInt32LE(input+4),memory.readInt32LE(input+8));
        if (name==='more') return Number(index<args.length);
        if (name==='close') {
            const handle = memory.readInt32LE(input);
            const file = files.get(handle);
            if (!file || directories.has(handle)) return -1;
            files.delete(handle);
            return file.close()===false ? -1 : 0;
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
            return file ? acquire(file) : -1;
        }
        if (name==='readFile' || name==='putFile') {
            const handle = memory.readInt32LE(input+8);
            if (directories.has(handle)) return -1;
            const file = files.get(handle);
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
                result = name==='fs' ? -(errors.get(e?.code) ?? 5) : -1;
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
        const names = ['arg','read','write','error','more','open','readFile','close','create','putFile','fs'];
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
