// Only the known-good decoder runs. V8 validates the mutated bytes as data.
const fs=require('fs'),assert=require('assert');
const root=require('path').resolve(__dirname,'../..');
const moduleBytes=fs.readFileSync(root+'/bootstrap/decode.wasm');
const {memory,run}=new WebAssembly.Instance(new WebAssembly.Module(moduleBytes)).exports;
const h=new DataView(memory.buffer),ram=new Uint8Array(memory.buffer);
[4096,65536,65536].forEach((v,i)=>h.setUint32(i*4,v,true));
let total=0,ok=0,invalid=0,other=0;
function probe(bytes){
    ram.set(bytes,4096);
    const n=run(bytes.length);
    const valid=WebAssembly.validate(bytes);
    assert(n!==0 && h.getUint32(28,true)<=bytes.length);
    if(n>0){
        assert(valid,'Invalid Wasm accepted at case '+total);
        ok++;
    }else if(!valid)invalid++;
    else other++;
    total++;
}
let state=707;
function roll(max){
    state=(Math.imul(state,1664525)+1013904223)>>>0;
    return Math.floor(state*max/4294967296);
}
for(const filename of ['boundary.wasm','module.wasm','decode.wasm']){
    const src=fs.readFileSync(root+(filename==='boundary.wasm'?'/tests/fixtures/':'/bootstrap/')+filename);
    for(let i=0;i<src.length;i++){
        const old=src[i];
        src[i]^=1<<roll(8);
        probe(src);
        src[i]=old;
    }
    for(let i=0;i<1000;i++){
        const at=roll(src.length);
        const b=Buffer.from(src);
        b[at]^=1+roll(255);
        if(i%2)probe(b.subarray(0,roll(src.length)));
        else probe(b);
    }
}
console.log({total,acceptedAndValid:ok,rejectedInvalid:invalid,rejectedOther:other});
console.log('PASS all accepted mutations validated in V8');
