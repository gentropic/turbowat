// Generate literal writes for the two shells, sharing the E48 project
// parser and the same TurboWAT cache comparison on both hosts.
const fs = require('node:fs');
const path = require('node:path');

function script(lines,indent='    ',ending='z = emit(10)') {
    let text = '';
    for (const line of lines) {
        text+=indent+'// '+line+'\n';
        for (const [i,s] of line.split('@').entries()) {
            if (i) text+=indent+'z = name(n)\n';
            const bytes=Buffer.from(s+'\0\0\0');
            for (let j=0;j<s.length;j+=4)
                text+=indent+'z = emit(0x'+bytes.readUInt32LE(j).toString(16)+')\n';
        }
        text+=indent+ending+'\n';
    }
    return text;
}

function mkwat(linux=false) {
    let text = require('./library48').mkwat();
    function edit(a,b,end) {
        const i=text.indexOf(a), j=end?text.indexOf(end,i+a.length):i+a.length;
        if (i<0 || i!==text.lastIndexOf(a) || j<i) throw Error('Missing E49 boundary: '+a);
        text=text.slice(0,i)+b+text.slice(j);
    }
    const cache=fs.readFileSync(path.join(__dirname,'../src/tools/cache49.tw'),'utf8').replaceAll('\r\n','\n');
    edit('fn append(',cache+'\nfn append(');
    edit('    if !reuse {',`    if !reuse & !load32(16) { reuse = current(n) }
    if !reuse & !load32(16) {`);
    if (linux) {
        edit('fn write(p:i32,b:i32) -> i32 { return -1 }','fn write(p:i32,b:i32) -> i32 { store8(p,b) return 0 }');
        edit('fn guard(','','// ECHO ON/OFF');
        edit('        // A:AWC',script(['linux/awc64 <@.TW >@.WAS','cat @.TW @.WAS >@.C49'],'        '),
             '    }\n    return 1');
        edit('    // A:AWS',script(['linux/aws64 <PROJECT.LST >LINK.LST','linux/awl64 <LINK.LST >APP.BIN',
                                     'linux/awp64 <APP.BIN >app','chmod +x app']),'    return z\n}\n\nexport fn run');
        edit('    store32(28,load32(4))','    store32(28,load32(4))\n'+script(['set -e']));
    } else {
        const copy = script(['COPY /B @.TW+@.WAS @.C49'],'        ','z = guard()');
        edit('        z = guard()\n    }','        z = guard()\n'+copy+'    }');
    }
    edit('    while (n>0) & !load32(16) {','    c = refill(-1)\n    while (c!=-1) & !load32(16) {\n','        if cr &');
    edit('        n = n-1','        c = refill(-1)');
    edit('    if load32(16) { z = -1 }','    if load32(16) { z = -load32(16) }');
    return text;
}
module.exports = {mkwat};
