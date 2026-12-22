// E45. Keep the E44 tools available with their original memory layout.
const fs = require('node:fs');
const path = require('node:path');
const previous = require('./packed44');

function frontend(stream=false) {
    let text = previous.frontend(stream);
    function edit(a,b) {
        if (!a || !text.includes(a) || text.indexOf(a)!==text.lastIndexOf(a))
            throw Error('Unexpected E45 source: '+a);
        text = text.replace(a,b);
    }
    // Arity bytes [960,1213). The 64-byte call stack expires before
    // prefix emission, so its space can hold the type map and name cursor.
    text = text.replace(/\b(1152|1156|1160|1164|1168|1172|1176|1180|1184)\b/g,n=>Number(n)+128)
               .replaceAll('286+top','414+top').replaceAll('928+','1216+')
               .replaceAll('940+','1228+').replaceAll('(952,','(1240,').replaceAll('(952)','(1240)')
               .replaceAll('id<126','id<253');
    edit('// E44. Packed names begin at 1312. See docs/experiments/E44.md.',
         '// E45. Packed names begin at 1312. See docs/experiments/E45.md.');
    // Marker 0 means parentheses. 1..253 are function indices plus
    // one, leaving 254 and 255 for the two load builtins.
    edit('id==126','id==253');
    edit('id = k+116','id = k+243');
    edit('f>=126','f>=253');
    edit('        ignore = put(16)\n        ignore = put(id)',`        ignore = put(16)
        ignore = put(id)
        if id>=128 { ignore = put(1) }`);
    const encoder = fs.readFileSync(path.join(__dirname,'../src/frontend/indices45.tw'),'utf8');
    edit(text.slice(text.indexOf('// Every section has'),text.indexOf('fn imports(')),
         encoder.replaceAll('\r\n','\n')+'\n');
    edit('size = size+j-125','size = size+j-125+(i>=128)');
    edit('                store8(a+1,i)\n                p = a+2','                p = index(a+1,i)');
    edit('    if out+prefix+bodies>load32(24)',`    prefix = prefix+(ni>=128)+2*(nf-ni>=128)+(ne>=127)
    if out+prefix+bodies>load32(24)`);
    // Recover code space in the small compiler without changing the
    // accepted spellings. Five keywords have no high word.
    const letters = text.slice(text.indexOf('    const lower ='),text.indexOf('\n}',text.indexOf('    const lower =')));
    edit(letters,'    return ((c|32)>=97) & ((c|32)<=122) | (c==95)');
    const words = text.split('\n').filter(l=>l.includes('if (lo=='));
    const short = l=>l.includes('hi==0x0');
    edit(words.join('\n'),[
        '        if !hi {',
        ...words.filter(short).map(l=>'    '+l.replace(' & (hi==0x0)','')),
        '        } else {',
        ...words.filter(l=>!short(l)).map(l=>'    '+l),
        '        }'
    ].join('\n'));
    // The following section overwrites byte four.
    edit('        store8(p,1)\n        store8(p+1,2)\n        store8(p+2,2)',
         '        store32(p,0x020201)');
    if (stream) {
        // Centralize the sticky error guard at the token consumer.
        text = text.replace(/if ok\(\) \{ (p = need\(p,end,\d+\)) \}/g,'$1');
        edit(`    p = skip(p,end)
    if peek(p,end)==c { p = p+1 }
    else { ignore = fail(9) }`,`    if ok() {
        p = skip(p,end)
        if peek(p,end)==c { p = p+1 }
        else { ignore = fail(9) }
    }`);
    }
    return text;
}

function linker(linux=false) {
    // 127 more arities, 127 more 16-bit offsets. Realign the reader.
    const offsets = {418:545,419:546,670:1051};
    for (const p of [828,832,836,840,844,848,849,852,853,880]) offsets[p]=p+384;
    return previous.linker(linux)
        .replace(/\b\d+\b/g,n=>offsets[n] ?? n)
        .replace('bounded(127)','bounded(254)')
        .replace('bounded(125)','bounded(252)')
        .replaceAll('bounded(126','bounded(253');
}
module.exports = {frontend,linker};
