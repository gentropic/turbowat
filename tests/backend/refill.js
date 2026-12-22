// Compare one reused streaming instance with the original resident emitter.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
const {create,compile:stub,bind} = require('../../tools/refill');
const compile = file => execFileSync(process.execPath, ['tools/twc.js'], {input:fs.readFileSync(file)});
const emitter = compile('src/backend/emit86.tw');
const resident = new WebAssembly.Instance(new WebAssembly.Module(emitter)).exports;
const ram = Buffer.from(resident.memory.buffer);
let supply;
const stream = create(buf => supply(buf));
const b = stream.bytes;

function setup(bytes, src, out, cap, flag) {
    [src,out,cap,0x4f540000].forEach((v,i)=>bytes.writeUInt32LE(v,4*i));
    bytes[36] = 3;
    bytes.write(flag,37);
}
function result(bytes, n, out) {
    return {n, error:bytes.readUInt32LE(16), offset:bytes.readUInt32LE(28),
            peak:bytes.readUInt32LE(32), output:Buffer.from(bytes.subarray(out,bytes.readUInt32LE(20)))};
}
function reference(data, flag, cap=65536) {
    setup(ram,4096,65536,cap,flag);
    data.copy(ram,4096);
    return result(ram,resident.run(data.length),65536);
}

function run(data, block, flag, cap=65536, maxRead=block) {
    let pos = 0;
    const out = 608+block;
    setup(b,608,out,cap,flag);
    b.writeUInt32LE(block,592);
    b[out+cap] = 0xa5;
    supply = buf => {
        if (buf.length !== Math.min(block,data.length-pos)) return -1;
        // Poison unread bytes to expose any use of stale data after short reads.
        buf.fill(0xa5);
        const n = data.copy(buf,0,pos,pos+Math.min(maxRead,buf.length));
        pos += n;
        return n;
    };
    const n = stream.run(data.length);
    if (n>=0) assert.equal(pos,data.length);
    assert.equal(b[out+cap],0xa5);
    return result(b,n,out);
}

const modules = [fs.readFileSync('bootstrap/module.wasm'), emitter, compile('src/backend/pack86.tw'),
                 fs.readFileSync('bootstrap/decode.wasm'), compile('examples/calls.tw')];
for (const flag of ['-O0','-Os','-Oz','-O2']) {
    for (const data of modules) {
        const want = reference(data,flag);
        assert.ok(want.n>0);
        for (const block of [1,2,7,31,32,512]) {
            assert.deepEqual(run(data,block,flag),want);
        }
        assert.deepEqual(run(data,512,flag,want.n,3),want);
        assert.deepEqual(run(data,7,flag,want.n-1),reference(data,flag,want.n-1));
    }
}

// Known-length malformed input has the original parser's error and position.
const sample = modules.at(-1);
for (let i=0; i<sample.length; i++) {
    const truncated = sample.subarray(0,i);
    assert.deepEqual(run(truncated,1,'-Oz'),reference(truncated,'-Oz'));
    const altered = Buffer.from(sample);
    altered[i] ^= 0x80;
    assert.deepEqual(run(altered,7,'-Os'),reference(altered,'-Os'));
}

// An early physical EOF or device failure differs from a shorter logical file.
for (const at of [0,1,6,31,sample.length-1]) {
    for (const [fault,status] of [[()=>0,15], [()=>-1,16], [buf=>buf.length+1,16],
                                   [()=>{throw Error('I/O')},16]]) {
        let pos = 0, faults = 0;
        setup(b,608,700,65536,'-Oz');
        b.writeUInt32LE(31,592);
        supply = buf => {
            if (pos===at) { faults++; return fault(buf); }
            const n = sample.copy(buf,0,pos,Math.min(at,pos+buf.length));
            pos += n;
            return n;
        };
        assert.equal(stream.run(sample.length),-status);
        assert.equal(b.readUInt32LE(28),at);
        assert.equal(faults,1);
    }
}
let calls = 0;
supply = () => { calls++; return 0; };
for (const [base,block,out,size] of [[607,1,700,10],[608,0,700,10],[608,93,700,10],
        [608,1,607,10],[608,1,700,-1],[608,1,700,2147483647],[131071,2,700,10]]) {
    setup(b,base,out,65536,'-Oz');
    b.writeUInt32LE(block,592);
    assert.equal(stream.run(size),-1);
}
assert.equal(calls,0);
assert.deepEqual(run(sample,1,'-Oz'),reference(sample,'-Oz'));
console.log('PASS refill boundaries, errors, capacity, short reads and instance reuse');

// Compare the E05 parser, including status and its returned source position.
const original = new WebAssembly.Instance(
    new WebAssembly.Module(fs.readFileSync('bootstrap/module.wasm'))).exports;
const front = Buffer.from(original.memory.buffer);
const twc = create(buf=>supply(buf),bind(stub('twc')));
function frontend(data, block, short=block) {
    setup(front,4096,65536,65536,'-O0');
    data.copy(front,4096);
    const expected = original.run(data.length);
    const bytes = twc.bytes;
    setup(bytes,2672,2672+block,65536,'-O0');
    bytes.writeUInt32LE(block,2624);
    let pos = 0;
    supply = buf => {
        buf.fill(0xcc);
        const n = data.copy(buf,0,pos,pos+Math.min(short,buf.length));
        pos += n;
        return n;
    };
    const got = twc.run(data.length);
    assert.equal(got,expected,'status for '+data.subarray(0,45));
    assert.equal(bytes.readUInt32LE(24),front.readUInt32LE(24),'cursor for '+data.subarray(0,45));
    if (got>0) {
        assert.equal(pos,data.length);
        assert.deepEqual(bytes.subarray(2672+block,2672+block+got),front.subarray(65536,65536+got));
    }
}
const sources = ['src/frontend/module.tw','src/backend/emit86.tw','src/backend/pack86.tw','examples/calls.tw']
    .map(p=>fs.readFileSync(p));
for (const n of [31,32,8192]) {
    const id = 'a'.repeat(n);
    for (const src of [
        'export fn run('+id+':i32)->i32{return '+id+'}',
        'export fn run(x:i32)->i32{let '+id+'=x return '+id+'}',
        'fn '+id+'()->i32{return 1}export fn run(x:i32)->i32{return '+id+'()}',
        id+' fn run(x:i32)->i32{return x}',
        'export fn run(x:i32)->i32{return '+id+'}',
    ]) sources.push(Buffer.from(src));
}
sources.push(Buffer.from('//'+'x'.repeat(8192)+'\r\nexport fn run(x:i32)->i32{return (x>>1)>=0x7f}'));
for (const data of sources) {
    for (const block of [1,2,7,31,32,512]) frontend(data,block);
    frontend(data,512,3);
}
const small = sources[3];
for (let i=0;i<small.length;i++) frontend(small.subarray(0,i),1);

const twp = create(buf=>supply(buf),bind(stub('pack86')));
const raw = fs.readFileSync('tests/fixtures/module86d.bin');
const exe = execFileSync(process.execPath,['tools/pack86.js'],{input:raw});
for (const block of [1,2,7,31,32,512]) {
    const out = 36+block;
    setup(twp.bytes,36,out,exe.length,'-O0');
    twp.bytes.writeUInt32LE(block,32);
    let pos = 0;
    supply = buf => {
        const n = raw.copy(buf,0,pos,pos+Math.min(17,buf.length));
        pos += n;
        return n;
    };
    assert.equal(twp.run(raw.length),exe.length);
    assert.deepEqual(twp.bytes.subarray(out,out+exe.length),exe);
}

for (const [guest,base,slot,input,eof,offset] of [
    [twc,2672,2624,small,19,24], [twp,36,32,raw,15,28],
]) {
    for (const status of [eof,eof+1]) {
        setup(guest.bytes,base,base+7,65536,'-O0');
        guest.bytes.writeUInt32LE(7,slot);
        let reads = 0;
        supply = buf => ++reads===1 ? input.copy(buf,0,0,7) : status===eof ? 0 : -1;
        assert.equal(guest.run(input.length),-status);
        assert.equal(guest.bytes.readUInt32LE(offset),7);
        assert.equal(reads,2);
    }
}
console.log('PASS frontend spelling, diagnostic positions, packager and transport failures');
