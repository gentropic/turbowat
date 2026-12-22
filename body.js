// Host supplies one signature, memory and exports. The parser supplies
// the entire length-prefixed record including the patched local group.
function wrapBody(record) {
    let n=record.length+1, size=[];
    while(n>=128){size.push(128|(n&127)); n>>>=7;}
    return Uint8Array.from([
        0,97,115,109,1,0,0,0, 1,6,1,96,1,127,1,127, 3,2,1,0,
        5,4,1,1,2,2, 7,16,2,6,109,101,109,111,114,121,2,0,3,114,117,110,0,0,
        10,...size,n,1,...record
    ]);
}
if(typeof require!=='undefined' && require.main===module){
    const fs=require('fs'),bytes=wrapBody(fs.readFileSync(0));
    const f=new WebAssembly.Instance(new WebAssembly.Module(bytes)).exports.run;
    for(const [n,want] of JSON.parse(process.argv[2])) {
        const got=f(n);
        if(got!==want)throw Error([n,want,got].join(' '));
    }
    fs.writeFileSync(1,bytes);
}
