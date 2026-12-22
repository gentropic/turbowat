// Use the E07 Wasm decoder without executing the module being inspected.
const reasons=['ok','buffer layout','truncated input','unexpected byte','bad LEB','index or limit','length mismatch','module profile','unsupported opcode','operand stack','control frame','reserved','report full'];
function inspectModule(decoder,src){
    const {run,memory}=new WebAssembly.Instance(decoder).exports;
    const ram=new Uint8Array(memory.buffer),h=new DataView(memory.buffer);
    if(src.length>65536-768) throw Error('This host accepts up to 64768 bytes');
    [768,65536,65536].forEach((x,i)=>h.setUint32(i*4,x,true));
    ram.set(src,768);
    const n=run(src.length);
    if(n<0){
        const e=Error('E'+(-n)+' · '+reasons[-n]+' at cursor '+h.getUint32(28,true));
        e.code=-n;throw e;
    }
    return new TextDecoder().decode(ram.subarray(65536,65536+n));
}
if(typeof require!=='undefined' && require.main===module) {
    const fs=require('fs');
    const input=Buffer.alloc(64769);
    let n=0;
    while(n<input.length){
        const got=fs.readSync(0,input,n,input.length-n,null);
        if(!got)break;
        n+=got;
    }
    const decoder=new WebAssembly.Module(fs.readFileSync(process.argv[2] || require('path').join(__dirname,'../bootstrap/decode.wasm')));
    try{fs.writeFileSync(1,inspectModule(decoder,input.subarray(0,n)));}
    catch(e){console.error(e.message);process.exitCode=e.code||1;}
}
