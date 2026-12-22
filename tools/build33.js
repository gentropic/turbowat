// E33. Build a separate experimental emitter. The normal bootstrap never
// uses unchecked code, even to build TWU itself.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {compileSource} = require('./refill');

function source() {
    let text = fs.readFileSync(path.join(__dirname,'../src/backend/emit86.tw'),'utf8')
                 .replaceAll('\r\n','\n');
    function edit(before, after) {
        if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
            throw Error('Unexpected E33 emitter source: '+before);
        text = text.replace(before,after);
    }
    // Keep ADD/ADC, omit JNC/INT 3. Inputs must have valid effective addresses.
    edit('        z = pair(0x7301)\n        z = put(0xcc)\n','');
    // Page one still needs the ES prefix. DEC clears DX on valid loads.
    edit(`    z = four(0x09d27405) // OR DX,DX / JZ MOV
    z = four(0x4a7401cc) // DEC DX / JZ ES / INT 3`,
         `    z = four(0x09d27402) // OR DX,DX / JZ MOV
    z = put(0x4a) // DEC DX`);
    // Keep segment selection and the bytewise 64 KiB crossing path.
    edit(`    z = put(8+7*wide)
    z = four(0x83fa0174)
    z = pair(0x01cc)
    if wide {
        z = four(0x81fbfcff)
        z = pair(0x7601)
        z = put(0xcc)
    }`, '    z = put(2) // JZ over PUSH ES / POP DS');

    // Require the same explicit command tail on DOS and Node. All reads are
    // inside the existing descriptor workspace, even for a short tail.
    const begin = text.indexOf('fn options()');
    const end = text.indexOf('export fn run(');
    if (begin<0 || end<=begin) throw Error('Missing emitter options');
    return '// E33. Trusted in-bounds inputs only.\n'+text.slice(0,begin)+`fn options() -> i32 {
    const end = 37+load8(36)
    const p = skipSpace(37,end)
    let mode = -1
    // -O2 --unchecked
    if (load32(12)==0x4f540000) & (end<=164) & (skipSpace(p+15,end)==end) &
       (load32(p)==0x20324f2d) & (load32(p+4)==0x6e752d2d) &
       (load32(p+8)==0x63656863) & ((load32(p+12)&0xffffff)==0x64656b) { mode = 3 }
    return mode
}

`+text.slice(end);
}

if (require.main===module) {
    const out = path.resolve(process.argv[2] || path.join(__dirname,'../build/e33'));
    fs.mkdirSync(out,{recursive:true});
    const tw = source();
    const wasm = compileSource(tw);
    const raw = execFileSync(process.execPath,[path.join(__dirname,'emit86.js'),'-Oz'],{input:wasm});
    const exe = execFileSync(process.execPath,[path.join(__dirname,'pack86.js')],{input:raw});
    for (const [ext,data] of Object.entries({TW:tw,WAS:wasm,BIN:raw,EXE:exe}))
        fs.writeFileSync(path.join(out,'TWU.'+ext),data);
}

module.exports = {source};
