// Exercise one emitter instance repeatedly. Never execute malformed input.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const compile = path => execFileSync(process.execPath, ['tools/twc.js'], {input:fs.readFileSync(path)});
const wasm = compile('src/backend/emit64.tw');
const affine = compile('examples/affine.tw');
const {memory, run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
const ram = Buffer.from(memory.buffer);
const word = p => ram.readUInt32LE(p);
const workspace = 436;

function check(data, error, cap=65536, src=4096, out=65536) {
    ram.fill(0xa5);
    if (src>=workspace && src+data.length<=ram.length) data.copy(ram,src);
    [src,out,cap].forEach((x,i)=>ram.writeInt32LE(x,i*4));
    const before = Buffer.from(ram);
    const n = run(data.length);
    assert.equal(word(16),error);
    assert.equal(n,error ? -error : word(20)-out);
    assert.ok(word(28)<=data.length);
    if (!error) assert.equal(word(28),data.length);
    if (error===1) assert.equal(word(20),out>>>0);
    else {
        assert.ok(word(20)>=out && word(20)<=out+cap);
        ram.copy(before,out,out,word(20));
    }
    assert.deepEqual(before.subarray(workspace),ram.subarray(workspace));
    return n;
}

const hex = s => Buffer.from(s.replaceAll(' ',''),'hex');
function length(n) {
    return n<128 ? [n] : [128+(n&127), ...length(n>>7)];
}
function wrap(code, locals=[0]) {
    const body = [...locals,...code,11];
    const section = [1,...length(body.length),...body];
    return Buffer.concat([hex('0061736d01000000 01060160017f017f 03020100 050401010202 0710020372756e0000066d656d6f72790200 0a'),
                          Buffer.from([...length(section.length),...section])]);
}

const size = check(affine,0);
assert.equal(size,60);
assert.equal(word(32),2);
for (let i=0; i<affine.length; i++) {
    assert.ok(runPrefix(i)<0);
}
function runPrefix(i) {
    ram.fill(0);
    affine.copy(ram,4096,0,i);
    [4096,65536,65536].forEach((v,k)=>ram.writeUInt32LE(v,k*4));
    return run(i);
}
for (let i=0; i<size; i++) check(affine,12,i);
check(affine,1,size,workspace-1);
check(affine,1,size,workspace,workspace+1);
check(affine,0,size,workspace,workspace+affine.length);
check(wrap([32,0],[1,23,127]),0);
check(wrap([32,0],[1,24,127]),5);
check(wrap([32,1]),5);
check(wrap([65,128,128,128,128,8]),4);
check(wrap([65,0,106]),9);
check(wrap([65,1,65,2]),9);
check(wrap([1]),8);
function depth(n) {
    return wrap([...Array(n).fill([32,0]).flat(),...Array(n-1).fill(106)]);
}
check(depth(64),0);
assert.equal(word(32),64);
check(depth(65),9);
check(affine,0);

for (const [name,n] of [['sum',162],['calls',284]]) {
    const module = compile('examples/'+name+'.tw');
    for (let i=0; i<n; i++) check(module,12,i);
    for (const out of [workspace,65532,131072-n]) {
        assert.equal(check(module,0,n,4096,out),n);
    }
}
// Two functions, helper at index 0 and exported run at index 1.
function two(first, last, types='0160017f017f', funcs='020000', entry=1, count=2) {
    const sized = b => [...length(b.length),...b];
    const section = [count,...sized([0,...hex(first),11]),...sized([0,...hex(last),11])];
    return Buffer.from([...hex('0061736d01000000'),1,...sized(hex(types)),3,...sized(hex(funcs)),
        ...hex('050401010202071002066d656d6f727902000372756e00'),entry,10,...sized(section)]);
}
check(two('2000','20001000'),0);
check(two('2000','2000108000'),0);  // padded call index
check(two('20001001','2000'),5);    // forward reference
check(two('2000','20001001'),5);    // self reference
check(two('2000','20001002'),5);
check(two('2000','1000'),9);        // missing argument
check(two('2000','20001000','0160017f017f','020001'),5);
check(two('2000','20001000',undefined,undefined,0),7);
check(two('2000','20001000',undefined,undefined,1,1),7);
check(two('4100','4100','016000017f'),7);
check(two('4100','4100','00'),7);
check(two('4100','4100','31'),5);
check(two('4100','4100','016009'),5);
check(two('4100','4100',undefined,'31'),5);
check(two('4100','4100',undefined,'00'),7);
check(two('4100','2000'.repeat(64)+'1000','026000017f60017f017f','020001'),9);
for (const [code,error] of [
    ['',9], ['2001',5], ['21 00',9], ['2000 6a',9], ['4100 4101',9],
    ['41 808080808000',4], ['41 ffffffff0f',4], ['20 ffffffff10',4],
    ['4100 0b 00',6], ['1000',5], ['45',9], ['ff',8],
    ['2000 280300',5], ['2000 2d0100',5], ['2000 2800fdff07',5],
    ['2000 3a0000',9], ['280000',9], ['2000 2d00808008',5],
    ['05',10], ['0440',9], ['2000 0440 05 05',10], ['2000 0440 4100 0b',9],
    ['0240 0340 0b',10], ['0240 0340 2000 450d00',3], ['0240 0340 0c00',10],
    ['0240 0340 2000 450d01 0c01',3], ['2000 450d01',10], ['0c00',10],
    ['0240 0340 2000 450d01 4100 0c00 0b0b',9], ['0240 0340 2000 0d01',8],
]) check(wrap(hex(code)),error);
for (const depth of [32,33]) {
    const nested = wrap(hex('20000440'.repeat(depth)+'0b'.repeat(depth)+'2000'));
    check(nested,depth===32 ? 0 : 10,65536,workspace);
}

// Identity is 39 bytes. Each get/add adds 9, each const/add adds 10.
const full = '2000'+'20006a'.repeat(7273)+'41016a'.repeat(4);
assert.equal(check(wrap(hex(full)),0),65536);
check(wrap(hex(full+'41016a')),12);
