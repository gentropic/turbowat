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
const workspace = 36 + 32*8 + 48*3;

function check(data, error, cap=65536, src=4096, out=65536, option=null) {
    ram.fill(0xa5);
    if (src>=workspace && src+data.length<=ram.length) data.copy(ram,src);
    [src,out,cap].forEach((x,i)=>ram.writeInt32LE(x,i*4));
    if (option!==null) {
        ram.writeUInt32LE(0x4f540000,12);
        ram[36] = option.length;
        ram.write(option,37);
    }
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
    const floor = option?.trim()==='-Oz' && error!==1 ? workspace+156 : workspace;
    assert.ok(before.subarray(floor).equals(ram.subarray(floor)));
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
const sum = compile('examples/sum.tw');
assert.equal(check(sum,0),243);
for (let i=0; i<243; i++) check(sum,12,i);
for (let i=0; i<sum.length; i++) assert.ok(run(i)<0);
const calls = compile('examples/calls.tw');
for (let i=0; i<410; i++) check(calls,12,i);
for (const out of [workspace,65532,131072-410]) {
    assert.equal(check(calls,0,410,4096,out),410);
}
for (let i=0; i<calls.length; i++) assert.ok(run(i)<0);
assert.equal(check(compile('src/frontend/module.tw'),0),31359);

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
check(wrap([32,0],[1,24,127]),5);
check(wrap([32,23],[1,23,127]),0);
check(wrap([65,255,255,255,255,127]),0);
for (const depth of [64,65]) {
    check(wrap(hex('2000'.repeat(depth)+'6a'.repeat(depth-1))),depth===64 ? 0 : 9);
}
for (const size of [0,1,87]) check(affine,12,size);
for (const depth of [32,33]) {
    const nested = wrap(hex('20000440'.repeat(depth)+'0b'.repeat(depth)+'2000'));
    check(nested,depth===32 ? 0 : 10,65536,workspace);
}
check(affine,0,88,workspace,workspace+affine.length);
check(sum,0,243,131072-sum.length,workspace);
check(sum,0,243,workspace,65532);
check(affine,1,88,workspace-1);
check(affine,1,88,4096,workspace-1);
check(affine,1,88,4096,4100);
check(affine,1,65537,4096,65535);
check(affine,1,-1);
check(affine,1,88,4096,131000);
check(affine,1,88,2147483647);
check(affine,1,88,4096,-1);
check(affine,1,0,4096,131073);

// 40 bytes for identity. Each additional get/add costs 16, const/add 18.
const full = '2000'+'20006a'.repeat(4089)+'41016a'.repeat(4);
assert.equal(check(wrap(hex(full)),0),65536);
check(wrap(hex(full+'20006a')),12);
assert.equal(check(affine,0),88);
console.log('PASS emitter truncation, malformed modules, layout, control, operand and segment limits');

// Compact mode still sees every abstract stack transition, even for fused adds.
const compact = (bytes, error=0, cap=65536, flag='-Os') => check(bytes,error,cap,4096,65536,flag);
const inc = wrap(hex('2000 4101 6a 2100 2000'));
assert.equal(compact(inc),48);
assert.ok(ram.subarray(65536,65536+48).includes(hex('8346fc01 8356fe00')));
assert.equal(word(32),2);
assert.equal(run(inc.length),72); // No option survives reuse.
assert.equal(compact(inc,0,72,'-O0'),72);
assert.equal(compact(inc,0,48,'  -Os  '),48);
for (const flag of ['-OZ','-Os -O0','-O','-OS','x'.repeat(128)]) compact(inc,13,65536,flag);
for (let i=0; i<48; i++) compact(inc,12,i);
for (let i=0; i<inc.length; i++) assert.ok(compactTruncated(i)<0);
function compactTruncated(i) {
    inc.copy(ram,4096);
    ram.writeUInt32LE(0x4f540000,12);
    ram[36] = 3;
    ram.write('-Os',37);
    ram.writeUInt32LE(65536,8);
    return run(i);
}
compact(wrap(hex('2000'.repeat(64)+'41016a2100'+'6a'.repeat(62))),9);
compact(wrap(hex('2000 4101 6a 2101 2000')),5);
assert.equal(compact(calls),386);
assert.equal(compact(compile('src/frontend/module.tw')),30807);

// Dense helpers are per module. Leave the old offsets in RAM between runs.
function dense(bytes, error=0, cap=65536, src=4096, out=65536) {
    return check(bytes,error,cap,src,out,'-Oz');
}
const denseFloor = workspace+156;
dense(calls,1,285,denseFloor-1);
dense(calls,1,285,4096,denseFloor-1);
assert.equal(dense(calls,0,285,denseFloor,65532),285);
for (let i=0; i<285; i++) dense(calls,12,i);
dense(wrap(hex('2000 280300')),5);
dense(wrap(hex('2000 2d00808008')),5);
dense(wrap(hex('2000 4101 6a 2101 2000')),5);
const frontendModule = compile('src/frontend/module.tw');
assert.equal(dense(frontendModule),15401);
const first = Buffer.from(ram.subarray(65536,65536+15401));
ram.writeUInt32LE(0x4f540000,12);
ram[36] = 3;
ram.write('-Oz',37);
assert.equal(run(frontendModule.length),first.length);
assert.deepEqual(ram.subarray(65536,65536+first.length),first);
assert.equal(run(frontendModule.length),31359);
// Dense identity is 23 bytes. First ADD adds 15 bytes of helper overhead.
// Each get/add costs 9 bytes. A zero literal saves two bytes over get.
const denseFull = '2000'+'20006a'.repeat(7276)+'41006a'.repeat(2);
assert.equal(dense(wrap(hex(denseFull))),65536);
dense(wrap(hex(denseFull)),12,65535);
dense(wrap(hex(denseFull+'20006a')),12);
console.log('PASS dense helper reuse, exact segment fit and overflow');

// Fold two adjacent constants without bypassing the abstract depth limit.
const fast = (code, error=0, cap=65536) => compact(wrap(hex(code)),error,cap,'-O2');
// Masked shifts must not admit an unsupported opcode in another group.
const supported = new Set([2,4,5,11,12,16,32,33,40,45,54,58,65,69,
                            70,71,72,74,76,78,106,107,108,113,114,115,117]);
for (let op=0; op<256; op++) {
    if (!supported.has(op)) compact(wrap([op]),8,65536,'-O2');
}
// The immediate follows the checked MOV, including the page-one prefix.
const store = '2000 417f 3a0000 2000';
const storeSize = fast(store);
assert.equal(word(32),2);
assert.ok(ram.subarray(65536,65536+storeSize).includes(hex('93 09d2 7405 4a 7401 cc 26 c607 ff')));
for (let i=0; i<storeSize; i++) fast(store,12,i);
fast('4100 3a0000',9);
fast('2000 4100 3a0100',5);
fast('2000 2d0100',5);
fast('2000 4101 3a00808008',5);
const loadSize = fast('2000 2d0000');
assert.ok(ram.subarray(65536,65536+loadSize).includes(hex('93 31c0 09d2 7405 4a 7401 cc 26 8a07')));
for (let i=0; i<loadSize; i++) fast('2000 2d0000',12,i);
assert.equal(fast('4103 4104 6c 4102 6b'),fast('410a'));
assert.equal(word(32),1);
assert.equal(fast('2000 4100 6a 4100 6b 4101 6c'),fast('2000'));
assert.equal(fast('2000 4101 6a 2100 2000'),29);
fast('4101 6a',9);
fast('4101 4102',9);
fast('4101'.repeat(65)+'6a'.repeat(64),9);
fast('4101'.repeat(64)+'6a'.repeat(63));
assert.equal(word(32),64);
const doubleSize = fast('2000 4102 6c');
assert.ok(ram.subarray(65536,65536+doubleSize).includes(hex('8b46048b560601c011d289ec')));
for (let i=0; i<doubleSize; i++) fast('2000 4102 6c',12,i);

// The short true branch skips the three-byte near jump on false.
for (const [op,flags] of [['46','09d074'], ['47','09d075'], ['48','19ca7c'],
                          ['4a','19d17c'], ['4c','19d17d'], ['4e','19ca7d']]) {
    for (const form of ['2000 4101 '+op+' 0440 0b 2000',
                        '0240 0340 2000 4101 '+op+' 450d01 0c00 0b0b 2000']) {
        const n = fast(form);
        assert.ok(ram.subarray(65536,65536+n).includes(hex(flags+'03e9')));
        assert.equal(word(32),2);
    }
}
const conditional = '2000 4101 48 0440 4101 2100 05 4102 2100 0b 2000';
const branchSize = fast(conditional);
for (let i=0; i<branchSize; i++) fast(conditional,12,i);
fast('2000 4101 48 450d01',10);
fast('2000 4101 48 0d01',8);
fast('2000 4101 48 0441 0b 2000',3);

// A deferred local supplies both memory operands, low half first.
// Argument zero is at BP+4. Local one is at BP-4.
for (const [op, pair] of [['6a','034604135606'], ['6b','2b46041b5606']]) {
    const expr = '2000 2000 '+op;
    const size = fast(expr);
    assert.ok(ram.subarray(65536,65536+size).includes(hex('8b46048b5606 '+pair+' 89ec')));
    for (let i=0; i<size; i++) fast(expr,12,i);
    fast('2000 '+op,9);
    fast('2000 2001 '+op,5);
}
const update = compact(wrap(hex('2000 2001 6a 2101 2001'),[1,1,127]),0,65536,'-O2');
assert.ok(ram.subarray(65536,65536+update).includes(hex('0346fc 1356fe 8946fc 8956fe')));
fast('2000'.repeat(64)+'6a'.repeat(63));
assert.equal(word(32),64);
fast('2000'.repeat(65)+'6a'.repeat(64),9);
