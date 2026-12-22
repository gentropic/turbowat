"""Execute only generated arithmetic fixtures from this file, never user input."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import ROOT, MASK, ZERO, xt
from test05 import host, input_memory
from test07 import wrap

VALUES = [0, 1, 12, -1, 65535, 65536, -65537, 0x7fffffff, -0x80000000, 0x5678abcd]


def node(script, data, *args):
    return subprocess.check_output(['node', ROOT / 'tools' / script, *args], input=data)


def fixtures():
    yield 'affine', node('twc.js', (ROOT / 'examples/affine.tw').read_bytes())
    for body in ['return n', 'return 0', 'return 0x80000000', 'return n-1',
                 'return 0-n', 'return n*n', 'return n*0xabcde001+0x12345678',
                 'let x=n+1 n=n-1 return x*n', 'return (n+1)*(n-2)-n*7']:
        yield body, node('twc.js', ('export fn run(n:i32)->i32{'+body+'}').encode())
    yield 'zeroed local', wrap(bytes.fromhex('2017'), bytes([1, 23, 127]))
    yield 'parameter write', wrap(bytes.fromhex('4101 2100 2000'))
    yield 'signed padding', wrap(bytes.fromhex('41 ffffffff7f'))
    yield '64 operands', wrap(bytes.fromhex('2000'*64+'6a'*63))


def suite(work, native):
    source = (ROOT / 'src/backend/emit86.tw').read_bytes()
    emitter = work / 'emit86.wasm'
    emitter.write_bytes(node('twc.js', source))
    if native:
        from build08 import build
        for name in ('front', 'back'):
            subprocess.run(['gcc', '-Os', '-std=c99', ROOT / f'seed/{name}.c', '-o', work/name], check=True)
        subprocess.run([work/'front', work/'seed.wasm'], input=source, check=True)
        assert (work/'seed.wasm').read_bytes() == emitter.read_bytes()
        build(work, work/'back')
        dos_code = (work/'emit86.bin').read_bytes()
        for wasm, capacity, error in [
            (wrap(b'\x6a'), 65536, 9),
            (wrap(b'\x41\x80'), 65536, 2),
            (wrap(b'\x20\x00'), 39, 12),
            (wrap(b'\x10\x00'), 65536, 5),
        ]:
            mem = input_memory(wasm, cap=capacity)
            ref = host(['node', ROOT/'tools/runner.js', emitter], len(wasm), mem)
            assert ref[0] == (-error & MASK)
            assert xt(dos_code, len(wasm), mem) == ref
    cases = 0
    for label, wasm in fixtures():
        code = node('emit86.js', wasm, emitter)
        if native:
            subprocess.run([work/'back', '86', work/'ref.bin'], input=wasm, check=True, capture_output=True)
            assert code == (work/'ref.bin').read_bytes(), label
            mem = input_memory(wasm)
            ref = host(['node', ROOT/'tools/runner.js', emitter], len(wasm), mem)
            assert xt(dos_code, len(wasm), mem, label if label == 'affine' else None) == ref
            assert ref[0] == len(code) and ref[1][65536:65536+len(code)] == code
        script = """
        const m = new WebAssembly.Module(require('fs').readFileSync(0));
        const {run} = new WebAssembly.Instance(m).exports;
        console.log(JSON.stringify(JSON.parse(process.argv[1]).map(x => run(x) >>> 0)));
        """
        expected = json.loads(subprocess.check_output(['node','-e',script,json.dumps(VALUES)], input=wasm))
        if label == 'affine':
            assert expected == [(3*x+7)&MASK for x in VALUES]
            assert len(code) == 88 and code == node('emit86.js', wasm)
        for value, want in zip(VALUES, expected, strict=True):
            assert xt(code, value & MASK, ZERO) == (want, ZERO), (label, value)
            cases += 1
    print('PASS', cases, '8086 calls matched V8 and preserved both memory pages')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as d:
        suite(Path(d), '--portable' not in sys.argv)
