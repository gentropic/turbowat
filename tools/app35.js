// E35. Specialize the resident and streaming tools without growing the bootstrap.
const fs = require('node:fs');
const path = require('node:path');
const {source} = require('./output17');
const {compileSource} = require('./refill');
const read = name => fs.readFileSync(path.join(__dirname,'../src/backend/'+name+'.tw'),'utf8')
                       .replaceAll('\r\n','\n');

function application(tool, streaming=false, io=false) {
    let text = streaming ? source(tool) : read(tool);
    function edit(begin,replacement,end) {
        const i = text.indexOf(begin);
        const j = end ? text.indexOf(end,i+begin.length) : i+begin.length;
        if (i<0 || j<0 || i!==text.lastIndexOf(begin)) throw Error('Unexpected source: '+begin);
        text = text.slice(0,i)+replacement+text.slice(j);
    }
    if (tool==='emit86') {
        edit('    z = nextSection(3,end)',read(io?'io36':'write35'),'    while (i<count)');
        // Imports have no bodies. Slot 36 is free between type lookup and body emission.
        edit('bounded(48)!=count',io?'bounded(48-j)!=count-j':'bounded(47)!=count-1');
        if (io) edit('    return count\n}', '    store8(36,j)\n    return count\n}');
        if (io) edit('count = header(end)', 'count = header(end)\n        f = load8(36)');
        else edit('let f = 0', 'let f = 1');
        edit('fn skipSpace(', '', 'export fn run(');
        edit('const mode = options()', 'const mode = 2');
    } else if (tool==='pack86') {
        const prefix = io ? 544 : 448;
        edit('(218+n+15)', '('+prefix+'+n+15)');
        edit('if size>cap', 'if (n>'+(65536-prefix)+') | (size>cap)');
        edit('            // Finish the header.',read(io?'adapter36':'adapter35'),
             streaming?'            while out+i<p':'            // BEGIN resident copy');
        if (io && streaming) {
            // Send the 288-byte header first. Stream the 256 zeros directly
            // so the combined prefix never exceeds the output window.
            const start = '            while p<out+544';
            const end = '            i = copyImage(p,n)';
            edit(start, `            while out+i<p {
                z = write(out+i,load8(out+i))
                i = i+1
            }
            while p<out+544 {
                z = write(p,0)
                p = p+1
            }
`, end);
        }
    } else throw Error('Unexpected tool');
    return text;
}

if (require.main===module) {
    const dir = process.argv[2];
    const io = process.argv[3]==='--io';
    for (const [key,tool] of [['E','emit86'],['P','pack86']]) {
        const name = path.join(dir,'AW'+key);
        fs.writeFileSync(name+'.TW',application(tool,true,io));
        fs.writeFileSync(name+'.wasm',compileSource(application(tool,false,io)));
    }
}
module.exports = {application};
