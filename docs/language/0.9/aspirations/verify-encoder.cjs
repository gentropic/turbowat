// Run only the unchanged encode helper with today's framed calling convention.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const compiler = require('../../../../compiler');

const source = fs.readFileSync(path.join(__dirname, 'uleb.tw'), 'utf8');
const boundary = source.indexOf('export fn emitU32(');
assert.ok(boundary > 0);
const fixture = `frames auto
${source.slice(0, boundary)}
export fn run(n:i32, index:i32) -> i32 {
    let data,count = encode(u32(n))
    if index == 5 { return count }
    return data[index]
}`;

const wasm = compiler.compile(Buffer.from(fixture), compiler.build(), 1);
const {run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;

function check(value) {
    const count = run(value, 5);
    assert.ok(count >= 1 && count <= 5);
    let decoded = 0;
    for (let i = 0; i < count; i++) {
        const byte = run(value, i);
        const last = i === count - 1;
        assert.ok(byte >= 0 && byte <= 255);
        assert.equal(byte >= 128, !last);
        if (last && count > 1) assert.notEqual(byte, 0);
        decoded += (byte % 128) * 128 ** i;
    }
    assert.equal(decoded, value);
}

for (let n = 0; n < 65536; n++) check(n);
const extra = [624485, 2**21-1, 2**21, 2**28-1, 2**28, 2**31, 2**32-1];
for (const n of extra) check(n);
console.log('Verified', 65536 + extra.length, 'unsigned encodings.');
