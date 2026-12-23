// Experimental streaming frontend. Preserve E45 and the recovery disks.
const fs = require('node:fs');
const path = require('node:path');
const {bind, compileSource, create} = require('./refill');

function frontend(reuse=true, stream=true) {
    let text = require('./indices45').frontend(stream);
    function edit(before, after) {
        if (!stream) {
            before = before.replaceAll('ok()', '!load32(16)');
            after = after.replaceAll('ok()', '!load32(16)');
        }
        if (!text.includes(before) || text.indexOf(before)!==text.lastIndexOf(before))
            throw Error('Unexpected E54 source at '+before);
        text = text.replace(before, after);
    }
    edit('        if !hi {', `        if !hi {
            if lo==0x77656976 { k = 16 } // view
            if lo==0x6e616373 { k = 17 } // scan`);
    const helpers = fs.readFileSync(path.join(__dirname,'../src/frontend/slice54.tw'),'utf8')
                      .replaceAll('\r\n','\n');
    edit('fn binding(', helpers+'\nfn binding(');
    edit('            store32(12,i+1)', `            if fixed==2 { ignore = checkView(i) }
            store32(12,i+1)`);
    edit('if load8(864+i) { ignore = fail(12) }', 'if load8(864+i)==1 { ignore = fail(12) }');
    edit(`            p = need(stop,end,61)
            if ok() { p = expression(p,end) }
            ignore = put(33)
            ignore = put(i)`, `            p = skip(stop,end)
            if peek(p,end)==43 {
                p = sliceOp(need(p+1,end,61),end,i)
            } else {
                p = need(p,end,61)
                if ok() { p = expression(p,end) }
            }
            ignore = changed(i)
            ignore = put(33)
            ignore = put(i)
            if load8(864+i)==2 { ignore = checkView(i) }`);
    edit('    if id<253 {\n        ignore = put(16)', `    if id<253 {
        store8(928,255)
        ignore = put(16)`);
    edit('    let top = 888', '    let scanLoop = 0\n    let top = 888');
    edit('    while !done & ok() {\n        p = skip(p,end)\n        c = peek(p,end)\n        k = -1',
         `    store8(928,255)
    while !done & ok() {
        p = skip(p,end)
        c = peek(p,end)
        k = -1`);
    edit('        if (k==1) | (k==2) {', `        scanLoop = k==17
        if scanLoop { k = 4 }
        if (k==1) | (k==2) | (k==16) {`);
    edit('binding(stop,end,k==2)', 'binding(stop,end,(k==2)+2*(k==16))');
    edit('                    store8(top,k)', '                    store8(928,255)\n                    store8(top,k)');
    edit('                    if k!=5 { p = expression(p,end) }', `                    if scanLoop { p = sliceOp(p,end,-1) }
                    else { if k!=5 { p = expression(p,end) } }`);
    edit('                    pending = load8(top)==3', `                    store8(928,255)
                    pending = load8(top)==3`);
    if (!reuse) {
        // Control build pays for the syntax and validation, but no proof tracking.
        edit(text.slice(text.indexOf('// One fact'),text.indexOf('// scan i,s')), '');
        edit('            ignore = changed(i)\n','');
        edit('    if (dst<0) | (load8(928)!=i) | (load8(929)!=s) {\n','');
        edit(`    }
    if dst<0 {
        store8(928,i)
        store8(929,s)
    } else {`, '    if dst>=0 {');
        text = text.replace(/^ +store8\(928,255\)\n/gm,'');
    }
    return text;
}

// Test host for the E45 refill and patch ABI. The host owns the scratch
// image. The guest sees only a rolling input block and the final prefix.
function compile(wasm, input, block=64, profile='E54') {
    if (!Number.isInteger(block) || block<1 || block>176) throw Error('Invalid block');
    const scratch = Buffer.alloc(65536);
    let size = 0, posIn = 0;
    const guest = create(bytes => {
        const n = input.copy(bytes,0,posIn,posIn+bytes.length);
        posIn += n;
        return n;
    }, wasm, (address, value) => {
        const pos = address-32;
        if (pos<0 || pos>size || pos>=scratch.length) throw Error('Invalid patch');
        scratch[pos] = value;
        if (pos===size) size++;
        return 0;
    });
    const {bytes, run} = guest;
    bytes.writeUInt32LE(2896,0);
    bytes.writeUInt32LE(32,4);
    bytes.writeUInt32LE(65536,8);
    bytes.writeUInt32LE(block,1296);
    bytes.fill(0xa5,3072);
    const n = run(input.length);
    if (bytes.subarray(3072).some(x=>x!==0xa5)) throw Error('Workspace overflow');
    if (n<0) throw Error(profile+' error '+(-n)+' at byte '+bytes.readUInt32LE(24));
    const prefix = n-size;
    if (posIn!==input.length || prefix<8 || prefix+32>3072) throw Error('Stream mismatch');
    return Buffer.concat([bytes.subarray(32,32+prefix),scratch.subarray(0,size)]);
}

if (require.main===module) {
    const [variant='loop', block='64'] = process.argv.slice(2);
    if (!['loop','per-read'].includes(variant)) throw Error('Expected loop or per-read');
    const wasm = bind(compileSource(frontend(variant==='loop')),['refill','write']);
    process.stdout.write(compile(wasm,fs.readFileSync(0),Number(block)));
}

module.exports = {frontend,compile};
