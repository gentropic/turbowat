// Linux-only expansion of the E45 linker. Preserve the DOS profiles.
const fs = require('node:fs');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname,'../src/backend',name+'.tw'),'utf8')
                       .replaceAll('\r\n','\n');

function linker() {
    let text = require('./indices45').linker(true);
    function edit(a,b) {
        if (!a || !text.includes(a) || text.indexOf(a)!==text.lastIndexOf(a))
            throw Error('Unexpected E46 source: '+a);
        text = text.replace(a,b);
    }
    // Directory at 4096. Each record has a 32-bit address or next-unit
    // pointer, an arity byte, a length byte and the name.
    const directory = text.slice(text.indexOf('fn find('),text.indexOf('fn header('));
    edit(directory,directory.replaceAll('p+5','p+6').replaceAll('p+4','p+5')
         .replace('p+5+i>2656','p+5+i>65536'));
    edit('// E37. Linux x86-64 applications.','// E46. Streaming Linux x86-64 linker.');
    edit(text.slice(text.indexOf('// Scratch ['),text.indexOf('fn name(')),
         '// Scratch [1232,1264). Directory [4096,65536). Each record holds\n'+
         '// a 32-bit pointer or function offset, arity, length and name.\n');
    text = text.replaceAll('find(1264,','find(4096,');
    edit('store32(1228,1264)','store32(1228,4096)');
    edit('if p { entry = load32(p) }','if p { entry = p }');
    edit('a = load8(545+2*k)+256*load8(546+2*k)\n        store32(p,a+65536*load8(292+k))',
         'a = load32(2920+4*k)\n        store32(p,a)\n        store8(p+4,load8(292+k))');
    edit('argc = a>>16','if ok() { argc = load8(a+4) a = load32(a) }');
    edit('store8(545+2*i,a)\n            store8(546+2*i,a>>8)','store32(2920+4*i,a)');
    edit('store8(545+2*f,entry)\n    store8(546+2*f,entry>>8)','store32(2920+4*f,entry)');
    edit('const p = 545+2*callee\n    let target = load8(p)+256*load8(p+1)',
         'let target = load32(2920+4*callee)');
    edit('// Entry offsets fit in two bytes under the 64 KiB output cap.',
         '// Direct calls use signed rel32 displacements.');
    edit(text.slice(text.indexOf('fn patch('),text.indexOf('// Frame:')),'');
    edit(text.slice(text.indexOf('fn put('),text.indexOf('// Instruction bytes')),read('window46')+'\n');
    edit('    const floor = 1051\n','');
    edit('(out<2912) | (cap<0) | (cap>65536) | (cap>131072-out)',
         '(out!=65536) | (cap<0) | (cap>0x7fb00000)');
    edit('        store32(1228,4096)','        store32(1264,out)\n        store32(1228,4096)');
    edit('    result = load32(20)-out','    if ok() { z = flush() }\n    result = load32(20)-out');
    return text;
}

function packager() {
    const base = read('pack64');
    return read('adapter39linux')+'\n'+base.slice(base.indexOf('fn header('),base.indexOf('export fn run('))
           +read('prefix46');
}
module.exports = {linker,packager};
