// Derive the application tools while preserving the earlier bootstrap profiles.
const fs = require('node:fs');
const path = require('node:path');
function change(text,first,last,replacement) {
    const i = text.indexOf(first);
    const j = last ? text.indexOf(last,i+first.length) : i+first.length;
    if (i<0 || j<0 || i!==text.lastIndexOf(first))
        throw Error('Unexpected E43 boundary '+first);
    return text.slice(0,i)+replacement+text.slice(j);
}

function frontend(stream=false) {
    let text = require('./import38').frontend(stream);
    const edit = (a,b) => text = change(text,a,null,b);
    edit('// Only the last definition is exported. The caller checks end of input.',
         '// Mark public definitions in bit 7 of the name length.');
    edit('// 22 exports and 7 code. Move only encoded bytes, high to low.',
         '// 16+size exports and 7 code, plus import overhead.');
    edit('// Two length-prefixed export names with kind and index.',
         '// Memory first, then public functions in definition order.');
    edit('load8(slot)==p-start','(load8(slot)&127)==p-start');
    edit('if (pub==1) & (load32(slot)!=0x6e757203) { ignore = fail(18) }',`if pub==1 {
            if (load32(slot)==0x6d656d06) & ((load32(slot+4)&0xffffff)==0x79726f) { ignore = fail(18) }
            store8(slot,load8(slot)+128)
        }`);
    edit('    if (pub==1) & (args!=1) { ignore = fail(18) }\n','');
    edit(' & !pub &',' &');
    edit('    if !pub { ignore = fail(18) }\n','');
    edit('    let prefix = 0',`    let ne = 0
    let size = 0
    let slot = 0
    let prefix = 0`);
    edit('        a = load8(2496+i)',`        j = load8(960+32*i)
        if j>=128 {
            ne = ne+1
            size = size+j-125
        }
        a = load8(2496+i)`);
    edit('prefix = 60+length','if !ne { ignore = fail(18) }\n    prefix = 54+size+length');
    edit('section(p+3,7,16,2)','section(p+3,7,10+size,1+ne)');
    text = change(text,'        store32(p+9,0x6e757203)','        store32(20,p+bodies)',`        p = p+9
        i = ni
        while i<nf {
            slot = 960+32*i
            j = load8(slot)-128
            if j>0 {
                store8(p,j)
                a = p+j+1
                while j {
                    store8(p+j,load8(slot+j))
                    j = j-1
                }
                store8(a,0)
                store8(a+1,i)
                p = a+2
            }
            i = i+1
        }
        p = section(p,10,bodies+1,nf-ni)
`);
    if (stream) {
        text = text.replaceAll('!load32(16)','ok()');
        edit('fn beginBody(', 'fn ok() -> i32 { return !load32(16) }\nfn beginBody(');
    }
    return text;
}
function linker(linux=false) {
    let text = require('./files42').files(linux);
    const span = (a,b,c='') => text = change(text,a,b,c);
    const edit = (a,b) => span(a,null,b);
    if (!linux) {
        // AWL always emits dense code. Omit the dormant fast register
        // cache and immediate paths to make room for the directory.
        span('// A byte never straddles','fn access(');
        span('// The left operand has already','fn body(');
        edit('call the final function',"call the final unit's run");
        span('    let held = 0','    while (groups');
        span('        // State 1 can','                 ((state==2)',`        if state {
            if !(((state==1) & (op==65) & (value==1)) |
`);
        span('                if fast {\n                    if hot','                state = 0',
             '                z = flush(state,saved,dense)\n');
        span('        // Fold two literals','        if (op<=16)','        if op==69 { pending = read() }\n');
        span('                    if fast & !isWide','                } else {\n                    if op==65',
             '                    z = operation(op,dense)\n');
        span('                            if fast {\n                                if held','                        }\n                    } else {\n                        if op==69',
             '                            z = literal(value,dense)\n');
        span('                                    if fast {\n                                        if held','                            } else { z = fail(8)',
             '                                    z = operation(op,dense)\n                                }\n');
        span('fn isWide(', 'fn operation(');
        edit('const wide = isWide(op)','const wide = (op==40) | (op==54)');
        span('fn cursor()', 'fn put(');
        text = text.replaceAll('cursor()','load32(20)');
    }
    span('// Load a name from a record header','fn reserved(');
    const directory = fs.readFileSync(path.join(__dirname,'../src/backend/exports43.tw'),'utf8').replaceAll('\r\n','\n');
    span('fn unit(', 'fn header(',directory+'\n');
    edit('fn header(end:i32) -> i32 {',`fn header(end:i32,base:i32) -> i32 {`);
    span('            a = bounded(8)\n            if a==4','                a = bounded(5)',`            a = name(bounded(8))
            if (a==8) & (load32(613)==0x74616c70) & (load32(617)==0x6d726f66) {
`);
    edit('                argc = 2\n            }',`                argc = 2
            } else {
                a = resolve(load32(608))
                argc = a>>16
            }`);
    edit('!=argc,7)','!=argc,24)');
    edit('    z = check(load8(291+count)!=1,7)\n','');
    span('    z = nextSection(7,end)','    z = nextSection(10,end)',`    z = nextSection(7,end)
    if ok() { store32(load32(608),exports(count,j,base)) }
`);
    edit('    let f = 0\n    let z = 0','    let f = 0\n    let entry = 0\n    let z = 0');
    edit('        z = unit(-1)\n        count = header(end)',`        z = name(n)
        z = expect(10)
        z = check(find(644,load32(608),1),18)
        count = header(end,append(load32(608),0))`);
    span('            if f==count-1','            z = body(f');
    edit('            store32(608,load32(608)+5+load8(load32(608)+4))',
         '            if ok() { entry = publish(load32(608)) }');
    edit('            if ok() { n = nextObject() }\n        }\n    }',`            if ok() { n = nextObject() }
        }
    }
    z = check(!entry,25)
    if ok() { z = patch(out+${linux?6:3},out+entry) }`);
    return text;
}
module.exports = {frontend,linker};
