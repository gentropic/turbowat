// Exercise one emitter instance repeatedly. Never execute malformed input.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const compile = path => execFileSync(process.execPath, ['tools/twc.js'], {input:fs.readFileSync(path)});
const wasm = compile('src/backend/emit86.tw');
const affine = compile('examples/affine.tw');
const {memory, run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
const ram = Buffer.from(memory.buffer);
const word = p => ram.readUInt32LE(p);

function check(data, error, cap=65536, src=4096, out=65536) {
    ram.fill(0xa5);
    if (src>=36 && src+data.length<=ram.length) data.copy(ram,src);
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
    assert.ok(before.subarray(36).equals(ram.subarray(36)));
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

assert.equal(check(affine,0),88);
assert.equal(word(32),2);
for (let i=0; i<affine.length; i++) assert.ok(run(i)<0);
check(Buffer.concat([affine,Buffer.of(0)]),6);
check(compile('examples/sum.tw'),8);
check(compile('src/frontend/module.tw'),3);
for (const [code,error] of [
    ['',9], ['2001',5], ['21 00',9], ['2000 6a',9], ['4100 4101',9],
    ['41 808080808000',4], ['41 ffffffff0f',4], ['20 ffffffff10',4],
    ['4100 0b 00',6], ['1000',8], ['4100 45',8], ['ff',8],
]) check(wrap(hex(code)),error);
check(wrap([32,0],[1,24,127]),5);
check(wrap([32,23],[1,23,127]),0);
check(wrap([65,255,255,255,255,127]),0);
for (const depth of [64,65]) {
    check(wrap(hex('2000'.repeat(depth)+'6a'.repeat(depth-1))),depth===64 ? 0 : 9);
}
for (const size of [0,1,87]) check(affine,12,size);
check(affine,0,88,36,36+affine.length);
check(affine,0,88,131072-affine.length,36);
check(affine,1,88,35);
check(affine,1,88,4096,4100);
check(affine,1,65537,4096,65535);
check(affine,1,-1);
check(affine,1,88,4096,131000);
check(affine,1,88,2147483647);
check(affine,1,88,4096,-1);

// 40 bytes for identity. Each additional get/add costs 16, const/add 18.
const full = '2000'+'20006a'.repeat(4089)+'41016a'.repeat(4);
assert.equal(check(wrap(hex(full)),0),65536);
check(wrap(hex(full+'20006a')),12);
assert.equal(check(affine,0),88);
console.log('PASS E08 truncation, malformed modules, layout, operand and segment limits');
