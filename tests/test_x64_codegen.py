"""Compare x64 instruction selection with V8 on the exact input Wasm."""
import json
import subprocess

import pytest

from machine import ROOT, ZERO, run64

pytestmark = pytest.mark.backend

GET = b'\x20\x00'


def leb(x, signed=False):
    out = bytearray()
    while True:
        byte = x & 127
        x >>= 7
        if x == (-1 if signed and byte & 64 else 0):
            return bytes(out) + bytes([byte])
        out.append(byte | 128)


def const(x):
    return b'\x41' + leb(x, True)


def sized(data):
    return leb(len(data)) + data


def wasm(body, *, extra=0, grow=False):
    # A single (i32)->i32 function. Supplying opcodes directly exercises
    # Wasm operations even where the source compiler folds or expands them.
    locals_ = b'\x01' + leb(extra) + b'\x7f' if extra else b'\x00'
    return (b'\0asm\1\0\0\0'
            b'\x01\x06\x01\x60\x01\x7f\x01\x7f'
            b'\x03\x02\x01\x00'
            b'\x05\x04\x01\x01' + bytes([1 if grow else 2, 2]) +
            b'\x07\x10\x02\x06memory\x02\x00\x03run\x00\x00'
            b'\x0a' + sized(b'\x01' + sized(locals_ + body + b'\x0b')))


def compare(programs):
    # Compile once per batch. Each invocation starts with fresh memory.
    script = r"""
    const c = require('./compiler'), fs = require('node:fs');
    const emitter = c.backend('x86_64',c.build());
    const tests = JSON.parse(fs.readFileSync(0,'utf8'));
    for (const [hex,inputs] of tests) {
        const input = Buffer.from(hex,'hex');
        const wasm = new WebAssembly.Module(input);
        const code = c.filter(emitter,input).toString('hex');
        const results = inputs.map(n=>{
            const {run,memory} = new WebAssembly.Instance(wasm).exports;
            let value;
            try { value = run(n)>>>0; }
            catch(e) {
                if (!(e instanceof WebAssembly.RuntimeError)) throw e;
                value = 2**32;
            }
            const bytes = Buffer.from(memory.buffer), writes = [];
            for(let i=0;i<bytes.length;i++) if(bytes[i]) writes.push([i,bytes[i]]);
            return [value,writes];
        });
        console.log(JSON.stringify([code,results]));
    }
    """
    data = [[source.hex(), inputs] for source, inputs in programs]
    lines = subprocess.check_output(['node', '-e', script], cwd=ROOT,
                                    input=json.dumps(data).encode()).splitlines()
    images = []
    for (source, inputs), line in zip(programs, lines, strict=True):
        code, cases = json.loads(line)
        image = bytes.fromhex(code)
        images.append(image)
        for n, (value, writes) in zip(inputs, cases, strict=True):
            expected = bytearray(ZERO)
            for address, byte in writes:
                expected[address] = byte
            actual, memory = run64(image, n, ZERO, growth=0, limit=10000)
            assert actual == value, (source.hex(), n, actual, value)
            assert memory == expected, (source.hex(), n)
    return images


def test_binary_inputs_and_pending_flags():
    programs = []
    inputs = [0, 1, 0x80000000, 0xffffffff, 0x81234567]
    for op in [*range(70, 80), *range(106, 119)]:
        for rhs in [GET, GET+const(1)+b'\x6a', const(-1), const(33), const(0)]:
            programs.append((wasm(GET+rhs+bytes([op])), inputs))
        # The second local uses a disp32 rather than disp8.
        programs.append((wasm(const(-129)+b'\x21\x21'+GET+b'\x20\x21'+bytes([op]),
                              extra=33), inputs))
        if op < 80:
            for negate in [b'', b'\x45', b'\x45\x45']:
                # Keep one operand suspended across both arms. An if with
                # a direct flags consumer must agree with a stored boolean.
                branch = b'\x04\x40'+const(13)+b'\x21\0\x05'+const(8)+b'\x21\0\x0b'
                programs.append((wasm(GET+GET+const(1)+bytes([op])+negate+branch+GET+b'\x6a'), inputs))
    for x in [-2147483648, -129, -128, 127, 128, 2147483647]:
        for op in [70, 73, 106, 107, 108, 113, 114, 115]:
            programs.append((wasm(GET+const(x)+bytes([op])), inputs))
    compare(programs)


def test_memory_edges_and_growth():
    programs = []
    for grow in (False, True):
        limit = 65536 if grow else 131072
        for offset in [0, 1, 124, 127, 128, 65535, 0x80000000, 0xffffffff]:
            for load, store, width in [(40, 54, 4), (45, 58, 1)]:
                end = limit-offset-width
                inputs = {0, 0xffffffff, 0xfffffffd, end & 0xffffffff, (end+1) & 0xffffffff}
                access = bytes([0])+leb(offset)
                # An earlier write survives a trap. An out-of-bounds store
                # must not change even the in-bounds prefix of its value.
                body = const(7)+const(11)+b'\x3a\0\0'
                body += GET+const(-1)+bytes([store])+access+GET+bytes([load])+access
                programs.append((wasm(body, grow=grow), sorted(inputs)))
        programs.append((wasm(GET+b'\x40\0\x3f\0\x6a', grow=grow), [0, 1, 2, 0xffffffff]))
        programs.append((wasm(GET+b'\x40\0'+const(65536)+b'\x2d\0\0\x6a', grow=grow), [0, 1]))
    compare(programs)


def test_stack_boundaries_and_shifts():
    # A live outer value must survive the loop's back edge. The fused
    # eqz/br_if consumes its predicate, even after a comparison.
    loop = (b'\x02\x40\x03\x40' + GET + const(4) + b'\x49\x45\x0d\x01' +
            GET + const(1) + b'\x6a\x21\x00\x0c\x00\x0b\x0b')
    programs = [(wasm(GET+loop+GET+b'\x6a'), [0, 1, 4, 7])]
    # The return and normal epilogue consume different cached values.
    early = GET + b'\x04\x40' + GET + const(0) + b'\x4a\x0f\x0b' + const(-1)
    programs.append((wasm(early), [0, 1, 0xffffffff]))
    for shift in (1, 7, 16, 31):
        factor = 1 << (32-shift)
        for mask in (factor-1, factor-2):
            # Only the first mask permits rotate recognition. Preserve
            # the previous operand across either form of the local.get.
            rotate = (GET + const(shift) + b'\x75' + const(mask) + b'\x71' +
                      GET + const(factor if shift > 1 else -factor) + b'\x6c\x72')
            programs.append((wasm(GET+rotate+b'\x6a'), [1, 0x81234567, 0xffffffff]))
    compare(programs)


def test_straight_line_stack_traffic():
    # Pin the intended shortcuts independently of the result tests.
    body = GET+const(10)+b'\x47\x04\x40'+GET+GET+b'\x6c\x21\0\x0b'+GET
    image, = compare([(wasm(body), [3, 10])])
    assert b'\x83\xf8\x0a\x0f\x84' in image  # cmp eax,10 / je
    assert b'\x0f\xaf\x45\xfc' in image      # imul eax,[rbp-4]
    writes = []
    value, _ = run64(image, 3, ZERO, stack_trace=lambda *args: writes.append(args))
    assert value == 9
    # Entry saves RBP and pushes one argument and a return address.
    # Callee saves RBP, copies the parameter, and updates it once.
    assert len(writes) == 6
