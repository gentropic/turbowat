// Run the DOS batch generator with the same refill and write interface.
const fs = require('node:fs');
const {bind,create} = require('./refill');
const input = fs.readFileSync(0);
const output = Buffer.alloc(65535);
let pos = 0, size = 0;
const wasm = bind(fs.readFileSync(process.argv[2]),['refill','write']);
function refill(buf) {
    const n = input.copy(buf,0,pos,pos+buf.length);
    pos += n;
    return n;
}
const guest = create(refill,wasm,(p,b)=>{
    if (p!==1024+size || size>=output.length) throw Error('Unexpected MKWAT output');
    output[size++]=b;
    return 0;
});
[512,1024,65535].forEach((v,i)=>guest.bytes.writeUInt32LE(v,4*i));
if (guest.run(input.length)!==size) {
    console.error('Invalid project list or batch too large');
    process.exitCode = 1;
} else fs.writeFileSync(1,output.subarray(0,size));
