// Assemble the extended frontend from the frozen E05 or E17 reader.
// Both resulting .tw files are compiled by the original import-free seed.
const fs = require('node:fs');
const path = require('node:path');
const {source} = require('./output17');
const read = name => fs.readFileSync(path.join(__dirname,'../src/frontend/'+name+'.tw'),'utf8')
                       .replaceAll('\r\n','\n');

function frontend(stream=false) {
    let text = stream ? source('twc') : read('module');
    function edit(before,after) {
        if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
            throw Error('Unexpected E38 source: '+before);
        text = text.replace(before,after);
    }
    if (stream) {
        edit('(base<2672)', '(base<2800)');
        // Only the prefix touches guest output memory, after all local
        // names have expired. Bodies stream to the scratch file.
        edit(`(out<2672) | (out>131072) | (cap<0) | (cap>131072-out) |
       ((base-32<out+cap) & (out<base+block))`, '(out!=32) | (cap<0) | (cap>65536)');
    } else {
        edit('(start<2624)', '(start<2768)');
        edit('(out<2624)', '(out<2768)');
    }
    // Share definition's signature parser. Only definitions have bodies.
    const [external,imports] = read('import38').split('fn imports(');
    edit('// Only the last definition',external+'// Only the last definition');
    edit('fn finish(out:', 'fn imports('+imports+'\nfn finish(out:');
    edit('    p = take(p,end,8)', '    if pub==2 { p = external(p+6,end) }\n    p = take(p,end,8)');
    edit('if pub & (load32(slot)', 'if (pub==1) & (load32(slot)');
    edit('    if !load32(16) { p = need(p,end,123) }\n    if pub & (args!=1)',
         '    if (pub==1) & (args!=1)');
    const start = text.indexOf('    body = load32(20)');
    const end = text.indexOf('        store8(2496+f,args)',start);
    if (start<0 || end<0) throw Error('Missing function body');
    const body = text.slice(start,end);
    edit(body, '    if pub!=2 {\n        if !load32(16) { p = need(p,end,123) }\n'+
         body.trimEnd().replace(/^/gm,'    ')+'\n        }\n    }\n    if !load32(16) {\n');
    edit('    const nf = load32(924)', '    const nf = load32(924)\n    const ni = load32(2608)');
    edit('prefix = 60+length+nf','prefix = 60+length+nf+7*(ni!=0)+load32(2612)-2640+ni');
    edit('p = section(p,3,nf+1,nf)\n        i = 0',
         'p = imports(p,ni)\n        p = section(p,3,nf-ni+1,nf-ni)\n        i = ni');
    edit('section(p+15,10,bodies+1,nf)', 'section(p+15,10,bodies+1,nf-ni)');
    edit('    store32(924,0)', '    store32(924,0)\n    store32(2608,0)\n    store32(2612,2640)');
    if (stream) {
        // With two length bytes per pair the 128-byte pool already
        // guarantees every name fits in a one-byte Wasm length.
        edit(' | (q-s>127)', '');
        edit('q>=load32(2616)', 'q>=2768');
    } else {
        edit('    store32(2612,2640)', '    store32(2612,2640)\n    store32(2616,start)\n    if out<start { store32(2616,out) }');
    }
    edit('    let pub = 0', '    let pub = 0\n    let k = 0');
    edit('pub = keyword(p,word(p,', 'k = keyword(p,word(p,');
    edit('))==9\n        if pub', '))\n        pub = k==9\n        if pub');
    edit('p = definition(p,end,pub)', 'p = definition(p,end,pub+2*(k==14))');
    return text;
}
module.exports = {frontend};
