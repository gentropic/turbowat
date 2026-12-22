// E44. Keep E43 reproducible. The source and the stream adapter share
// one layout. [960,1088) arities, [1088,1152) pending call counts,
// [1152,1184) pool and stream state, [1184,limit) packed records.
const fs = require('node:fs');
const path = require('node:path');
const previous = require('./exports43');

function frontend(stream=false) {
    let text = previous.frontend(stream);
    function edit(a,b) {
        if (!a || !text.includes(a) || text.indexOf(a)!==text.lastIndexOf(a))
            throw Error('Unexpected E44 source: '+a);
        text = text.replace(a,b);
    }
    // 126 functions plus the memory export still fit a one-byte count.
    text = text.replaceAll('id<48','id<126').replace('id==48','id==126')
               .replace('id = k+38','id = k+116').replace('f>=48','f>=126')
               .replaceAll('2496+','960+').replaceAll('2544+top-802','286+top')
               .replaceAll('2608','1152').replaceAll('2612','1156').replaceAll('2616','1160')
               .replaceAll('2624','1168').replaceAll('2628','1172').replaceAll('2632','1176')
               .replaceAll('2636','1180').replaceAll('2640','1184');
    const search = fs.readFileSync(path.join(__dirname,'../src/frontend/packed44.tw'),'utf8');
    edit(text.slice(text.indexOf('fn find('),text.indexOf('// Exact ASCII')),
         search.replaceAll('\r\n','\n')+'\n');
    edit('// Addresses in the first 1168 bytes are described in DESIGN.md.',
         '// E44. Packed names begin at 1184. See docs/experiments/E44.md.');
    edit('find(p,q,960,','find(p,q,1184,');

    edit('    let ignore = 0\n    if !'+(stream?'valid':'letter(peek(p,end))'),
         `    let ignore = 0
    if slot>=1184 {
        store32(1156,slot+1+q-p)
        if load32(1156)>load32(1160) { ignore = fail(16) }
    }
    if !`+(stream?'valid':'letter(peek(p,end))'));
    edit('    const slot = 960+32*f','    let slot = 0');
    edit('        p = symbol(p,end,slot)','        slot = load32(1156)\n        p = symbol(p,end,slot)');
    edit('        if pub==1 {','        if (pub==1) & !load32(16) {');
    edit('        c = c+1+load8(c)\n        c = c+1+load8(c)','        c = after(alias(c))');
    edit('    store32(1156,q)',`    store32(1164,load32(1164)+q-base)
    store32(1156,q)`);
    edit('            stop = q+1+load8(q)\n            stop = stop+1+load8(stop)','            stop = alias(q)');
    edit('            store8(p,0)\n            store8(p+1,load8(928+',`            q = after(q)
            store8(p,0)
            store8(p+1,load8(928+`);
    edit('    return p\n}\n\nfn finish','    store32(952,q)\n    return p\n}\n\nfn finish');
    text = text.replaceAll('load32(1156)-1184','load32(1164)');
    edit('    let slot = 0\n    let prefix','    let slot = 1184\n    let prefix');
    edit('        j = load8(960+32*i)',`        if i<ni { slot = alias(slot) }
        j = load8(slot)
        slot = after(slot)`);
    edit('        p = p+9\n        i = ni','        p = p+9\n        slot = load32(952)\n        i = ni');
    edit('            slot = 960+32*i\n','');
    edit('                p = a+2\n            }','                p = a+2\n            }\n            slot = after(slot)');
    edit('    store32(1156,1184)','    store32(1156,1184)\n    store32(1164,0)');
    // Share the exact same identifier validation and copy for locals,
    // parameters and functions. The new local stays hidden until initialized.
    const symbol = text.slice(text.indexOf('fn symbol('),text.indexOf('// E40.'));
    edit(symbol,'');
    const binding = text.slice(text.indexOf('fn binding('),text.indexOf('        store8(864+i,fixed)'));
    edit(binding,symbol+`fn binding(p:i32,end:i32,fixed:i32) -> i32 {
    const i = load32(12)
    let stop = 0
    let ignore = 0
    let t = 0
    p = skip(p,end)
    if i>=24 { ignore = fail(11) }
    if !load32(16) { stop = symbol(p,end,32+i*32) }
    if !load32(16) {
`);
    if (stream) {
        const i = text.indexOf('fn beginBody(');
        text = text.slice(0,i)+text.slice(i).replaceAll('!load32(16)','ok()');
        edit('base<2800','base<2896');
        edit('    ignore = streamLayout(n)','    store32(1160,start-32)\n    ignore = streamLayout(n)');
        edit('if q>=2768','if q>=load32(1160)');
        edit('(c==92)', '(c==92) | (q-s>127)');
        edit('    store32(1156,q)','    if load32(1164)>512 { ignore = fail(16) }\n    store32(1156,q)');
    } else {
        text = text.replaceAll('<2768','<1184');
    }
    return text;
}
function linker(linux=false) {
    // Expand parallel arity/offset tables by 78 and 156 bytes. Keep
    // 4-byte alignment for the input cursor and directory metadata.
    const offsets = {340:418,341:419,436:670};
    for (const p of [592,596,600,604,608,612,613,616,617,644]) offsets[p]=p+236;
    return previous.linker(linux)
        .replace(/\b\d+\b/g,n=>offsets[n] ?? n)
        .replace('bounded(49)','bounded(127)')
        .replace('bounded(47)','bounded(125)')
        .replaceAll('bounded(48','bounded(126');
}
module.exports = {frontend,linker};
