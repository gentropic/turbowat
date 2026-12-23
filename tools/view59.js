// E59 builds a separate profile so E58's recovery inputs remain reproducible.
const fs = require('node:fs');
const path = require('node:path');
const {bind, compileSource} = require('./refill');
const previous = require('./slice54');

function frontend(stream=true) {
    let text = previous.frontend(true,stream);
    function edit(before, after) {
        if (!stream) {
            before = before.replaceAll('ok()', '!load32(16)');
            after = after.replaceAll('ok()', '!load32(16)');
        }
        if (!before || text.split(before).length!==2) throw Error('Unexpected E59 source at '+before);
        text = text.replace(before,after);
    }
    const helpers = fs.readFileSync(path.join(__dirname,'../src/frontend/view59.tw'),'utf8')
                      .replaceAll('\r\n','\n');
    edit(text.slice(text.indexOf('// E54.'),text.indexOf('fn guard54(')), '');
    // Inline the single use of changed to stay within the seed's 48 functions.
    edit(text.slice(text.indexOf('fn checkView('),text.indexOf('// scan i,s')),helpers+'\n');
    edit('(c==256) | (c==41) | (c==44)', '(c==256) | (c==41) | (c==44) | (c==93)');
    edit('if i>=24 { ignore = fail(11) }','if i+(fixed==2)>=24 { ignore = fail(11) }');
    edit('        if ok() { p = expression(p,end) }\n        if ok() {\n            ignore = put(33)',
         '        if ok() { p = value59(p,end,i,fixed) }\n        if ok() {\n            ignore = put(33)');
    // The hidden name length exceeds find's 31-byte maximum, even for an empty token.
    edit('            if fixed==2 { ignore = checkView(i) }\n            store32(12,i+1)',
         `            if fixed==2 {
                store8(64+i*32,32)
                ignore = checkView(i)
            }
            store32(12,i+1+(fixed==2))`);
    edit('                if ok() { p = expression(p,end) }\n            }\n            ignore = changed(i)',
         `                if ok() { p = value59(p,end,i,load8(864+i)) }
            }
            if (load8(928)==i) | (load8(929)==i) { store8(928,255) }`);
    edit(`        z = put(65)
        z = put(254)
        z = put(255)
        z = put(3) // i32.const 65534`, `        z = put(32)
        z = put(s+1)`);
    return text;
}

if (require.main===module) {
    const wasm = bind(compileSource(frontend()),['refill','write']);
    process.stdout.write(previous.compile(wasm,fs.readFileSync(0),Number(process.argv[2] || 64),'E59'));
}

module.exports = {frontend};
