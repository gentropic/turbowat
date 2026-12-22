// E17 specialises the E16 readers. Output addresses remain logical, so
// function indices, branch distances and capacity checks are unchanged.
const fs = require('node:fs');
const path = require('node:path');
const {variant,stub,service,compileSource,bind} = require('./refill');

function source(tool, imported=false) {
    const signature = 'fn write(p:i32,b:i32) -> i32';
    const binding = imported ? service+'\nimport "platform" "write" '+signature
                             : stub+'\n'+signature+' { return -1 }';
    let text = variant('',tool);
    function edit(before,after) {
        if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
            throw Error('Unexpected '+tool+' source: '+before);
        text = text.replace(before,after);
    }
    if (tool==='twc') {
        text = fs.readFileSync(path.join(__dirname,'../src/frontend/spool.tw'),'utf8')+'\n'+text;
        edit('store8(p,b)','ignore = write(p,b)');
        edit('store8(body+5,1)\n        store8(body+11,127)','ignore = beginBody(body)');
        for (const pos of ['body','body+6']) edit('patch('+pos+',','patchBody('+pos+',');
        // Only the final prefix (at most 181 bytes) remains in guest memory.
        edit(`        i = bodies
        while i>0 {
            i = i-1
            store8(out+prefix+i,load8(out+i))
        }`, '');
    } else if (tool==='emit64') {
        edit('store8(p,b)','z = write(p,b)');
        edit('store8(p+i,distance)','z = write(p+i,distance)');
    } else if (tool==='emit86') {
        edit('store8(p,b)','z = write(p,b)');
        edit('store8(base+start-1,span)','z = write(base+start-1,span)');
        edit('const distance = target-p-2','const distance = target-p-2\n    let z = 0');
        edit('store8(p,distance)','z = write(p,distance)');
        edit('store8(p+1,distance>>8)','z = write(p+1,distance>>8)');
    } else {
        // The header and adapter fit in one 512-byte block. Send those
        // first, then the raw image and paragraph padding in order.
        edit('let result = size','let result = size\n    let z = 0');
        edit('i = copyImage(p,n)',`while out+i<p {
                z = write(out+i,load8(out+i))
                i = i+1
            }
            i = copyImage(p,n)`);
        edit('let j = 0','let j = 0\n    let z = 0');
        edit('store8(p+i,load8(base+j))','z = write(p+i,load8(base+j))');
        if (tool==='pack86') edit('store8(p,0)','z = write(p,0)');
    }
    return binding+'\n'+text;
}

function compile(tool) {
    return bind(compileSource(source(tool)),['refill','write']);
}

module.exports = {source,compile};
