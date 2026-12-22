"""Differential E09 tests. Execute only these bounded, trusted fixtures."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import ROOT, MASK, TRAP, xt
from roundtrip import leb
from test05 import host, input_memory
from test07 import wrap
from test08 import node

MEM = bytes(range(256)) * 512
EDGES = [0, 1, -1, 65535, 65536, -65536, 0x7fffffff, -0x80000000]


def fixtures():
    yield 'sum', node('twc.js', (ROOT/'examples/sum.tw').read_bytes()), [-1, 0, 1, 2, 12, 300]
    for op in ('==', '!=', '<', '>', '<=', '>=', '&', '|', '^', '>>'):
        rhs = 'n' if op == '>>' else '1'
        lhs = '0x87654321' if op == '>>' else 'n'
        yield op, node('twc.js', f'export fn run(n:i32)->i32{{return {lhs} {op} {rhs}}}'.encode()), EDGES
    yield 'eqz', wrap(bytes.fromhex('2000 45 45')), EDGES
    nested = b"""export fn run(n:i32)->i32 {
        let x=0
        let j=0
        while n>0 {
            if n>2 {
                j=2
                while j>0 { x=x+n j=j-1 }
            } else { x=x-1 }
            n=n-1
        }
        if !x { x=7 }
        return x
    }"""
    yield 'nested', node('twc.js', nested), [-1, 0, 1, 2, 3, 10]
    # Jump forward across >32 KiB and backward around the same body exactly once.
    loop = '02400340 2000 450d01 ' + '20002100'*2400 + '41002100 0c00 0b0b 2000'
    yield 'wrapped jumps', wrap(bytes.fromhex(loop)), [0, 1]
    # Dynamic and static offsets, including carry out of the high word.
    for width, store, load in [(1, 0x3a, 0x2d), (4, 0x36, 0x28)]:
        for offset in (0, 1, 65536, 131072-width):
            arg = bytes([2 if width == 4 else 0]) + leb(offset)
            get = bytes([0x20, 0])
            read = get + bytes([load]) + arg
            write = get + bytes([0x41]) + leb(0x123456ab, True) + bytes([store]) + arg
            inputs = [0, 1, 65532, 65533, 65534, 65535, 65536, 131068, 131069, 131071, 131072, -1]
            yield f'load{width}+{offset}', wrap(read), inputs
            yield f'store{width}+{offset}', wrap(write + read), inputs


def suite(work, native):
    emitter = work/'emitter.wasm'
    emitter.write_bytes(node('twc.js', (ROOT/'src/backend/emit86.tw').read_bytes()))
    if native:
        back = work/'back'
        subprocess.run(['gcc', '-Os', '-std=c99', ROOT/'seed/back.c', '-o', back], check=True)
        subprocess.run([back, '86d', work/'emitter.bin'], input=emitter.read_bytes(), check=True)
        dense = (work/'emitter.bin').read_bytes()
    cases = traps = programs = 0
    for name, module, inputs in fixtures():
        programs += 1
        wasm = work/'case.wasm'
        wasm.write_bytes(module)
        code = node('emit86.js', module, emitter)
        if native:
            subprocess.run([back, '86', work/'ref.bin'], input=module, check=True, capture_output=True)
            assert (work/'ref.bin').read_bytes() == code, name
            mem = input_memory(module)
            ref = host(['node', ROOT/'tools/runner.js', emitter], len(module), mem)
            assert xt(dense, len(module), mem, name if name == 'sum' else None) == ref, name
        for n in inputs:
            want = host(['node', ROOT/'tools/runner.js', wasm], n, MEM)
            got = xt(code, n & MASK, MEM)
            assert got == want, (name, n, got[0], want[0])
            if want[0] == TRAP:
                assert got[1] == MEM, (name, 'partial store')
                traps += 1
            if name == 'sum':
                assert got[0] == max(n, 0)**2
            cases += 1
    print('PASS', programs, 'programs,', cases, 'calls including', traps, 'traps and both memory pages')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as directory:
        suite(Path(directory), '--portable' not in sys.argv)
