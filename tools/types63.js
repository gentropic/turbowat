// E63. Use the E59 local kind byte for both the resident and streaming parsers.
const fs = require('node:fs');
const previous = require('./view59');
const {bind,compileSource} = require('./refill');
const {compile} = require('./slice54');

function frontend(stream=true) {
    let text = previous.frontend(stream);
    function edit(before,after) {
        if (!stream) {
            before = before.replaceAll('ok()', '!load32(16)');
            after = after.replaceAll('ok()', '!load32(16)');
        }
        if (!before || text.split(before).length!==2) throw Error('Unexpected E63 source: '+before);
        text = text.replace(before,after);
    }
    // Only a view has .len. Consume the complete field token so a longer
    // identifier cannot be mistaken for .len followed by a new statement.
    edit(`                    if id>=0 {
                        ignore = put(32)`,`                    if id>=0 {
                        if peek(q,end)==46 {
                            p = q+1
                            q = word(p,end)
                            if (load8(864+id)!=2) | (q-p!=3) { ignore = fail(24) }
                            else {
                                if (peek(p,end)!=108) | (peek(p+1,end)!=101) | (peek(p+2,end)!=110) {
                                    ignore = fail(24)
                                }
                            }
                        } else { if load8(864+id)==2 { ignore = fail(24) } }
                        ignore = put(32)`);
    const start = text.indexOf('// Evaluate both expressions');
    const stop = text.indexOf('// scan i,s',start);
    if (start<0 || stop<start) throw Error('Missing E59 value parser');
    edit(text.slice(start,stop),`// The pair is the only view constructor. Evaluate each operand once.
fn value63(p:i32,end:i32,i:i32,kind:i32) -> i32 {
    let z = 0
    let delimiter = 0
    p = skip(p,end)
    if (peek(p,end)==91)!=(kind==2) { z = fail(24) }
    if kind==2 {
        p = parse(p+1,end,44)+1
        z = put(33)
        z = put(i+1)
        delimiter = 93
    }
    if ok() { p = parse(p,end,delimiter)+(delimiter!=0) }
    return p
}

`);
    text = text.replaceAll('value59(', 'value63(');
    edit('if (i<0) | (s<0) | (load8(864+s)!=2) { z = fail(3) }',
         `if (i<0) | (s<0) { z = fail(3) }
    else { if (load8(864+i)==2) | (load8(864+s)!=2) { z = fail(24) } }`);
    edit('if keyword(p,t)!=7 { ignore = fail(9) }',
         'if fixed==2 { ignore = fail(24) }\n            if keyword(p,t)!=7 { ignore = fail(9) }');
    edit('            if peek(p,end)==43 {',
         '            if peek(p,end)==46 { ignore = fail(24) }\n            if peek(p,end)==43 {');
    edit('                p = sliceOp(need(p+1,end,61),end,i)',
         `                if load8(864+i)==2 { ignore = fail(24) }
                else { p = sliceOp(need(p+1,end,61),end,i) }`);
    return text;
}

if (require.main===module) {
    const wasm = bind(compileSource(frontend()),['refill','write']);
    process.stdout.write(compile(wasm,fs.readFileSync(0),Number(process.argv[2] || 64),'E63'));
}

module.exports = {frontend};
