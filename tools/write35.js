// Independent Wasm host for the E02.5 printable output contract.
const fs = require('node:fs');
// With a module path, stdin belongs to the program.
const moduleBytes = fs.readFileSync(process.argv[2] || 0);
function read(p,n) {
    const memory = instance.exports.memory.buffer;
    if (n<1 || n>255 || p<0 || p>memory.byteLength-n) return -1;
    try {
        return fs.readSync(0,new Uint8Array(memory,p,n),0,n,null);
    } catch { return -1; }
}
function write(p,n) {
    const memory = instance.exports.memory.buffer;
    if (n<1 || n>255 || p<0 || p>memory.byteLength-n) return -1;
    const slice = new Uint8Array(memory,p,n);
    if (slice.some(b=>b<32 || b>126)) return -1;
    fs.writeFileSync(1,slice);
    return n;
}
let cursor = 3;
function arg(p,n) {
    const memory = instance.exports.memory.buffer;
    if (n<1 || n>255 || p<0 || p>memory.byteLength-n) return -3;
    if (cursor>=process.argv.length) return -1;
    const data = Buffer.from(process.argv[cursor]);
    if (data.length>n) return -2;
    new Uint8Array(memory,p,n).set(data);
    cursor++;
    return data.length;
}
const platform = process.argv[2] ? {read,write,arg} : {write};
const instance = new WebAssembly.Instance(new WebAssembly.Module(moduleBytes),{platform});
process.exitCode = instance.exports.run(0)&255;
