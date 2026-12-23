// Reuse the E41 code generators and symbol table. Each object gets
// its own reader window, bounded by the current file's EOF.
const fs = require('node:fs');
const path = require('node:path');
const {linker} = require('./link41');
const read = name => fs.readFileSync(path.join(__dirname,'../src',name+'.tw'),'utf8').replaceAll('\r\n','\n');

function between(text,first,last,inclusive=false) {
    const start = text.indexOf(first);
    const end = text.indexOf(last,start+first.length);
    if (start<0 || end<0) throw Error('Missing E42 source boundary: '+first);
    return text.slice(start,end+(inclusive?last.length:0));
}

function files(linux=false) {
    let text = linker(linux,!linux);
    function edit(before,after) {
        if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
            throw Error('Unexpected E42 source: '+before);
        text = text.replace(before,after);
    }
    const mk = read('tools/mkwat');
    const reserved = between(mk,'fn reserved(','fn append(')
                       .replace('load32(64)','load32(2656)').replace('load8(67)','load8(2659)');
    const reader = read('backend/refill');
    if (linux) {
        text = 'fn refill(n:i32) -> i32 { return -1 }\n'+text;
        edit(between(text,'// BEGIN resident reader','// END resident reader',true),
             reader.slice(reader.indexOf('fn read()')));
        edit(between(text,'    // BEGIN resident layout','    // END resident layout',true),'');
    } else {
        edit(between(text,'fn streamLayout(','fn read()'),'');
        edit('    z = streamLayout(n)\n    z = check(mode<0,13)','');
    }
    edit('fn unit(n:',reserved+read('backend/files42')+'\nfn unit(n:');
    edit('    const end = src+n','    const end = 2147483647');
    edit('    store32(32,0)','    store32(32,0)\n    z = check((src!=2656) | (out<2912) | (cap<0) | (cap>65536) | (cap>131072-out),1)');
    edit('                want = load32(604)-p\n                if want>load32(592) { want = load32(592) }','                want = 256');
    edit('    z = check(n==0,17)\n    while (load32(12)<end) & ok() {',
         '    if ok() { n = nextObject() }\n    z = check(!n,19)\n    while (n!=0) & ok() {');
    edit('        if ok() { store32(608,load32(608)+5+load8(load32(608)+4)) }',`        if ok() {
            z = check((load32(12)!=load32(600)) | (refill(1)!=0),6)
            z = check(refill(-2)!=0,20)
            store32(608,load32(608)+5+load8(load32(608)+4))
            if ok() { n = nextObject() }
        }`);
    edit(linux?'    if load32(12)!=end { z = fail(6) }':'    z = check(load32(12)!=end,6)','');
    return text;
}
// The linker rereads the project list. No per-unit COPY, ID or LNK file.
function mkwat(commands=['A:AWL <PROJECT.LST >APP.BIN']) {
    const mk = read('tools/mkwat');
    const start = mk.indexOf('    // ECHO\n');
    const marker = mk.indexOf('// .LNK >APP.BIN');
    const end = mk.indexOf('    z = guard()',marker);
    if (start<0 || marker<start || end<marker) throw Error('Missing E41 batch commands');
    let text = mk.slice(0,start)+'    return 1\n}\n\nfn finish(disk:i32) -> i32 {\n    let z = 0\n';
    for (const [index,line] of commands.entries()) {
        if (index) text += '    z = guard()\n';
        text += '    // '+line+'\n';
        const command = Buffer.from(line+'\0\0\0');
        for (let i=0;i<line.length;i+=4)
            text += '    z = emit(0x'+command.readUInt32LE(i).toString(16)+')\n';
    }
    return text+mk.slice(end);
}
module.exports = {files,mkwat};
