"""Compare direct calls and run both generated tools on trusted fixtures."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import MASK, ROOT, ZERO, xt
from roundtrip import sized
from test05 import host, input_memory
from test08 import node


def fixtures():
    yield 'calls', node('twc.js', (ROOT/'examples/calls.tw').read_bytes())
    for arity in range(9):
        params = ','.join(f'v{i}:i32' for i in range(arity))
        args = ','.join(f'n+{i}' for i in range(arity))
        expr = '+'.join(f'v{i}*{i+1}' for i in range(arity)) or '42'
        source = (f'fn f({params})->i32{{return {expr}}}'
                  f'export fn run(n:i32)->i32{{return n-f({args})}}')
        yield f'arity {arity}', node('twc.js', source.encode())
    chain = 'fn f0(n:i32)->i32{return n+1}'
    chain += ''.join(f'fn f{i}(n:i32)->i32{{return f{i-1}(n)+1}}' for i in range(1,47))
    chain += 'export fn run(n:i32)->i32{return f46(n)}'
    yield '48 functions', node('twc.js', chain.encode())
    yield 'nested', node('twc.js', b"""
        fn sub(x:i32,y:i32)->i32 { x=x-y return x }
        fn inc(x:i32)->i32 { return x+1 }
        export fn run(n:i32)->i32 { return sub(inc(n),sub(n,inc(inc(n))))+n }
    """)
    yield 'memory', node('twc.js', b"""
        fn write(p:i32,x:i32)->i32 { store32(p,x) return load32(p) }
        export fn run(n:i32)->i32 { return write(65535,n)+write(n,7) }
    """)
    # The forward entry call and the backward call to f0 both cross 32 KiB.
    bodies = [b'\x00\x20\x00\x0b', b'\x00'+b'\x20\x00\x21\x00'*2400+b'\x20\x00\x0b',
              b'\x00\x20\x00\x10\x00\x0b']
    yield 'wrapped calls', (bytes.fromhex('0061736d01000000 01060160017f017f 030403000000 '
                                         '050401010202 071002066d656d6f727902000372756e0002 0a')
                            + sized(b'\x03'+b''.join(map(sized, bodies))))


def suite(work, native):
    if native:
        subprocess.run(['gcc','-std=c99','-Os',ROOT/'seed/back.c','-o',work/'back'], check=True)
    emitter = work/'emit86.wasm'
    source = (ROOT/'src/backend/emit86.tw').read_bytes()
    emitter.write_bytes(node('twc.js', source))

    def translate(label, wasm):
        raw = node('emit86.js', wasm, emitter)
        if native:
            subprocess.run([work/'back','86',work/'ref.bin'], input=wasm, check=True, capture_output=True)
            assert raw == (work/'ref.bin').read_bytes(), label
        return raw

    def filter_run(tool, raw, data, expected, label):
        mem = input_memory(data)
        result = xt(raw, len(data), mem, label if '--measure' in sys.argv else None)
        assert result == host(['node', ROOT/'tools/runner.js', tool], len(data), mem), label
        n, after = result
        assert n == len(expected) and after[65536:65536+n] == expected, label

    frontend = ROOT/'bootstrap/module.wasm'
    compiler = translate('frontend', frontend.read_bytes())
    assert compiler == (ROOT/'tests/fixtures/module86.bin').read_bytes()
    decoder = translate('decoder', (ROOT/'bootstrap/decode.wasm').read_bytes())
    assert decoder == (ROOT/'tests/fixtures/decode86.bin').read_bytes()
    backend = translate('emitter', emitter.read_bytes())
    filter_run(frontend, compiler, (ROOT/'src/frontend/module.tw').read_bytes(), frontend.read_bytes(), 'front -> front')
    filter_run(frontend, compiler, source, emitter.read_bytes(), 'front -> emitter')
    filter_run(emitter, backend, emitter.read_bytes(), backend, 'emitter -> emitter')
    filter_run(emitter, backend, frontend.read_bytes(), compiler, 'emitter -> front')

    for label, wasm in fixtures():
        raw = translate(label, wasm)
        path = work/'case.wasm'
        path.write_bytes(wasm)
        inputs = [0, 1, 12, 300, -1] if label == 'calls' else [0, 1, 12, 65535, -1, 0x7fffffff, -0x80000000]
        for n in inputs:
            want = host(['node', ROOT/'tools/runner.js', path], n, ZERO)
            assert xt(raw, n & MASK, ZERO) == want, (label,n)
            if label == 'calls' and n == 12:
                assert want[0] == 132
        print('PASS', label, len(raw), 'bytes')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as directory:
        suite(Path(directory), '--portable' not in sys.argv)
