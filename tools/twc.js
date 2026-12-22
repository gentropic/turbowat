// Offline frontend host. stdout contains only the binary module.
const fs=require('fs'),path=require('path');
// An explicit compiler keeps the frozen recovery path independent of E38.
function defaultCompiler() {
    const seed=fs.readFileSync(path.join(__dirname,'../bootstrap/module.wasm'));
    const {memory,run}=new WebAssembly.Instance(new WebAssembly.Module(seed)).exports;
    const text=Buffer.from(require('./indices45').frontend());
    if (text.length>61440) throw Error('Frontend exceeds seed input buffer');
    const bytes=new Uint8Array(memory.buffer);
    const header=new DataView(memory.buffer);
    [4096,65536,65536].forEach((value,i)=>header.setUint32(4*i,value,true));
    bytes.set(text,4096);
    const n=run(text.length);
    if (n<0) throw Error('Frontend build failed at byte '+header.getUint32(24,true));
    return bytes.slice(65536,65536+n);
}
const compiler=process.argv[2] ? fs.readFileSync(process.argv[2]) : defaultCompiler();
const {run,memory}=new WebAssembly.Instance(new WebAssembly.Module(compiler)).exports;
const bytes=new Uint8Array(memory.buffer);
const h=new DataView(memory.buffer);
let size=0;
while(size<61440){
    const n=fs.readSync(0,bytes,4096+size,61440-size,null);
    if(!n)break;
    size+=n;
}
if(size===61440&&fs.readSync(0,Buffer.alloc(1),0,1,null)){
    console.error('Input exceeds 61440 bytes');process.exit(254);
}
[4096,65536,65536].forEach((x,i)=>h.setUint32(i*4,x,true));
const n=run(size);
if(n<0){
    console.error('Compiler error',-n,'at byte',h.getUint32(24,true));process.exit(-n);
}
const output=bytes.slice(65536,65536+n);
if(!WebAssembly.validate(output))throw Error('Invalid compiler output');
fs.writeFileSync(1,output);
