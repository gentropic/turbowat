// Share the E45 reader, including region bounds, and MKWAT's device rules.
const fs = require('node:fs');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname,'../src/tools',name+'.tw'),'utf8')
                       .replaceAll('\r\n','\n');
function section(s,a,b) {
    const i=s.indexOf(a), j=s.indexOf(b,i+1);
    if (i<0 || j<i) throw Error('Missing E48 boundary: '+a);
    return s.slice(i,j);
}
function selector(linux=false) {
    const awl = require('./indices45').linker(false);
    let text = section(awl,'fn refill(','// E32')+
               section(awl,'fn ok(','// E16')+
               section(awl,'fn read(','fn nextSection(').replaceAll('1216','32').replaceAll('1220','36')+
               section(awl,'fn expectFour(','fn requireCount(')+
               section(read('mkwat'),'fn reserved(','fn append(')+read('select48');
    if (linux) text = text.replace('fn write(p:i32,b:i32) -> i32 { return -1 }',
                                   'fn write(p:i32,b:i32) -> i32 { store8(p,b) return 0 }');
    return text;
}
function mkwat() {
    return require('./files42').mkwat(['A:AWS <PROJECT.LST >LINK.LST','A:AWL <LINK.LST >APP.BIN']);
}
module.exports = {selector,mkwat};
