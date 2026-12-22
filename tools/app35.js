// E35. Specialize the resident and streaming tools without growing the bootstrap.
const fs = require('node:fs');
const path = require('node:path');
const {source} = require('./output17');
const {compileSource} = require('./refill');
const read = name => fs.readFileSync(path.join(__dirname,'../src/backend/'+name+'.tw'),'utf8')
                       .replaceAll('\r\n','\n');

function application(tool, streaming=false) {
    let text = streaming ? source(tool) : read(tool);
    function edit(begin,replacement,end) {
        const i = text.indexOf(begin);
        const j = end ? text.indexOf(end,i+begin.length) : i+begin.length;
        if (i<0 || j<0 || i!==text.lastIndexOf(begin)) throw Error('Unexpected source: '+begin);
        text = text.slice(0,i)+replacement+text.slice(j);
    }
    if (tool==='emit86') {
        edit('    z = nextSection(3,end)',read('write35'),'    while (i<count)');
        // Function zero is imported and has no code body.
        edit('bounded(48)!=count','bounded(47)!=count-1');
        edit('let f = 0', 'let f = 1');
        edit('fn skipSpace(', '', 'export fn run(');
        edit('const mode = options()', 'const mode = 2');
    } else if (tool==='pack86') {
        edit('(218+n+15)', '(448+n+15)');
        edit('if size>cap', 'if (n>65088) | (size>cap)');
        edit('            // Finish the header.',read('adapter35'),
             streaming?'            while out+i<p':'            // BEGIN resident copy');
    } else throw Error('Unexpected tool');
    return text;
}

if (require.main===module) {
    const dir = process.argv[2];
    for (const [key,tool] of [['E','emit86'],['P','pack86']]) {
        const name = path.join(dir,'AW'+key);
        fs.writeFileSync(name+'.TW',application(tool,true));
        fs.writeFileSync(name+'.wasm',compileSource(application(tool)));
    }
}
module.exports = {application};
