// E47 derives the streaming DOS linker. The E45 near profile stays available.
function linker() {
    let text = require('./indices45').linker(false);
    function edit(a,b,end) {
        const i=text.indexOf(a), j=end?text.indexOf(end,i+a.length):i+a.length;
        if (i<0 || i!==text.lastIndexOf(a) || j<i) throw Error('Unexpected E47 boundary: '+a);
        text=text.slice(0,i)+b+text.slice(j);
    }
    // Offsets in the existing two-byte table now count paragraphs.
    // 3, 10 and 16 encode the three adapter services in segment zero.
    edit('// 1212 capacity, 1216 window start, 1220 window end, 1224 file end.',
         '// 1212 image paragraphs, 1216..1223 window bounds, 1224 relocations.');
    edit('a = a+64832','a = a>>4');
    // Match the E06 multi-segment DOS exit on a failed memory check.
    const trap = indent => 'z = four(0xb8024ccd)\n'+indent+'z = put(0x21)';
    edit('0x7301)','0x7305)');
    edit('8+7*wide','12+11*wide');
    edit('z = pair(0x01cc)','z = put(5)\n    '+trap('    '));
    edit('0x7601)','0x7605)');
    text = text.replaceAll('z = put(0xcc)',trap('        '));
    edit('    const base = load32(4)\n    let offset','    const base = load32(1232)-1\n    let offset');
    edit('fn patch(p:i32,target:i32) -> i32 {\n    const distance = target-p-2',
         'fn patch(p:i32,distance:i32) -> i32 {');
    text = text.replaceAll('patch(exit,load32(20))','patch(exit,load32(20)-exit-2)');
    edit('z = patch(branch(-1),tag)','z = branch(-1)\n                    z = patch(z,tag-z-2)');
    edit('// Calls use prior 16-bit offsets relative to the output base.',`// The offset word of a far call links to the next offset word within
// this function. AWP consumes the chain and writes real MZ relocations.`);
    edit('        z = put(0xe8)\n        z = word(load32(4)+load8(p)+256*load8(p+1)-load32(20)-2)',`        z = put(0x9a)
        z = patch(load32(1236),load32(20)-load32(1232))
        store32(1236,load32(20))
        store32(1224,load32(1224)+1)
        z = word(0)
        z = word(load8(p)+256*load8(p+1))`);
    edit('    const entry = load32(20)-load32(4)','    const entry = load32(1212)');
    edit('            d = -4*(d+(d>=0))','            d = -4*(d+(d>=0))+2*(d<0)');
    edit('0x89ec5dc2','0x89ec5dca');
    edit('    const floor = 1051+156*(mode==2)','    const floor = 1207');
    edit('    let i = 1051','    let i = 0\n    let size = 0');
    edit(' | (cap>65536) | (cap>131072-out)',' | (cap>655360)');
    edit('        while i<floor',`        store32(1212,45)
        store32(1224,1)
        store32(1228,1264)
        // TW47, total load paragraphs, relocation count, run paragraph.
        z = four(0x54573437)
        z = four(0)
        z = word(0)
`,'    }\n    if ok() { n = nextObject() }');
    edit('            z = body(f,mode)',`            // Near helpers belong to this function only. The four-byte
            // prefix holds size minus one and the first call offset.
            i = 1051
            while i<floor {
                store32(i,0)
                i = i+4
            }
            z = four(0)
            store32(1232,load32(20))
            store32(1236,load32(20)-2)
            z = body(f,mode)
            size = load32(20)-load32(1232)
            z = check((size<1) | (size>65536),27)
            z = patch(load32(1232)-4,size-1)
            store32(1212,load32(1212)+((size+15)>>4))
            z = check((load32(1212)>32768) | (load32(1224)>16377),28)`);
    edit('    if ok() { z = patch(out+3,out+entry) }',`    z = patch(out+4,load32(1212))
    z = patch(out+6,load32(1224))
    z = patch(out+8,entry)`);
    return text;
}
function packager() {
    const fs = require('node:fs');
    const path = require('node:path');
    const read = name => fs.readFileSync(path.join(__dirname,'../src/backend',name+'.tw'),'utf8').replaceAll('\r\n','\n');
    const base = require('./app35').application('pack86',true,'args');
    return base.slice(0,base.indexOf('fn streamLayout('))+
           base.slice(base.indexOf('fn chunk('),base.indexOf('export fn run('))+
           read('segments47').replace('        // ADAPTER',read('adapter47'));
}
module.exports = {linker,packager};
