// Specialize E40's two application emitters. Keep code generation and
// service binding identical, replacing only the module boundaries.
const fs = require('node:fs');
const path = require('node:path');
const {application} = require('./app35');
const {emitter} = require('./build37');

function linker(linux=false,stream=false) {
    if (linux && stream) throw Error('Linux uses resident input');
    let text = linux ? emitter(true) : application('emit86',stream,'args');
    function edit(before,after) {
        if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
            throw Error('Unexpected E41 source: '+before);
        text = text.replace(before,after);
    }
    const unit = fs.readFileSync(path.join(__dirname,'../src/backend/link41.tw'),'utf8').replaceAll('\r\n','\n');
    edit('fn header(end:',unit+'\nfn header(end:');
    edit('    let seen = 0','    let seen = 0\n    let argc = 0\n    let k = 0');
    const start = text.indexOf('    // Resolve up to three');
    const end = text.indexOf('    count = bounded(48-j)',start);
    if (start<0 || end<0) throw Error('Missing import reader');
    const block = text.slice(start,end);
    const platform = block.slice(block.indexOf('        z = expectFour(0x74616c70'),block.indexOf('        z = expect(0)'));
    const bias = linux ? '' : '                a = a+64832\n';
    edit(block,`    z = leave(end)
    a = read()
    i = 0
    j = 0
    if a==2 {
        z = region()
        j = bounded(47)
        while (i<j) & ok() {
            a = bounded(8)
            if a==4 {
                z = expectFour(0x74696e75) // unit
                a = unit(bounded(31))
                argc = 1
                k = 0
                while k<i {
                    z = check((load8(340+2*k)+256*load8(341+2*k))==a,7)
                    k = k+1
                }
            } else {
                z = check(a!=8,7)
${platform.replace(/^        /gm,'                ')}${bias}                argc = 2
            }
            z = expect(0)
            z = check(load8(36+bounded(types-1))!=argc,7)
            store8(292+i,argc)
            store8(340+2*i,a)
            store8(341+2*i,a>>8)
            i = i+1
        }
        z = leave(end)
        a = read()
    }
    seen = 0
    z = check(a!=3,3)
    z = region()
`);
    if (stream) {
        edit('(src<608)','(src<2656)');
        edit('(out<608)','(out<2656)');
    }
    else {
        edit('(src<floor)','(src<2656)');
        edit('(out<floor)','(out<2656)');
    }
    edit('        count = header(end)\n        f = load8(36)','        store32(608,644)');
    const begin = text.indexOf('    while (f<count)');
    const finish = text.indexOf('    z = leave(end)',begin);
    if (begin<0 || finish<0) throw Error('Missing body loop');
    const loop = text.slice(begin,finish);
    const call = linux ? 'z = patch(out+6,load32(20))' : 'z = patch(out+3,cursor())';
    if (!loop.includes(call)) throw Error('Missing entry patch');
    edit(loop+'    z = leave(end)\n',`    z = check(n==0,17)
    while (load32(12)<end) & ok() {
        z = unit(-1)
        count = header(end)
        f = load8(36)
        while (f<count) & ok() {
            if f==count-1 {
                store32(load32(608),load32(20)-out)
                ${call}
            }
            z = body(f${linux?'':',mode'})
            f = f+1
        }
        z = leave(end)
        if ok() { store32(608,load32(608)+5+load8(load32(608)+4)) }
    }
`);
    return text;
}
module.exports = {linker};
