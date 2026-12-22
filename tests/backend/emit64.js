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
const workspace = 36;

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
check(affine,1,size,35);
check(affine,1,size,36,37);
check(affine,0,size,36,36+affine.length);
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
