"""Compare compact and dense 8086 code with back.c and execute trusted fusion cases."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import MASK, ROOT, ZERO, xt
from roundtrip import leb
from test05 import host, input_memory, js
from test07 import wrap
from test08 import node
from test09 import MEM, fixtures as memory_cases
from test10 import fixtures as call_cases


def suite(work, native, flag, mode):
    subprocess.run(['node', ROOT/'tools/build11.js', flag, work], check=True)
    emitter = work/'emit86.wasm'

    def compare(wasm, raw):
        if native:
            subprocess.run([work/'back', mode, work/'ref.bin'], input=wasm, check=True, capture_output=True)
            assert raw == (work/'ref.bin').read_bytes()

    program = work/'case.wasm'
    backend = (work/'emit86.bin').read_bytes()
    for name in ('module', 'emit86', 'pack86', 'calls'):
        wasm = (work/f'{name}.wasm').read_bytes()
        raw = (work/f'{name}.bin').read_bytes()
        compare(wasm, raw)
        mem = bytearray(input_memory(wasm))
        mem[12:16] = (0x4f540000).to_bytes(4, 'little')
        mem[36:40] = bytes([3])+flag.encode()
        result = xt(backend, len(wasm), bytes(mem), flag+' '+name if '--measure' in sys.argv else None)
        assert result == host(js(emitter), len(wasm), mem)
        n, after = result
        assert n == len(raw) and after[65536:65536+n] == raw
    assert (work/'module.bin').read_bytes() == (ROOT/f'tests/fixtures/module{mode}.bin').read_bytes()

    # Partial matches, a changed destination, repeated and overlapping prefixes,
    # and the most negative local displacement. Each case returns one i32.
    for code, count in [
        ('2000', 0), ('2000 4101 6b', 0), ('2000 4101 6a', 0),
        ('2000 4102 6a 2100 2000', 0), ('2000 4101 6a 2101 2001', 1),
        ('2000 4101 6a 2100 '*2+'2000', 0),
        ('2000 2000 4101 6a 2100 2000 6a', 0),
        ('2000 2117 2017 4101 6a 2117 2017', 23),
        ('2000 0440 2000 4101 6a 2100 0b 2000', 0),
    ]:
        wasm = wrap(bytes.fromhex(code), bytes([1,count,127]) if count else bytes(1))
        raw = node('emit86.js', wasm, flag, emitter)
        compare(wasm, raw)
        program.write_bytes(wasm)
        for n in (0, 65535, -1, 0x7fffffff, -0x80000000):
            assert xt(raw, n & MASK, ZERO) == host(js(program), n, ZERO), (code, n)

    if flag == '-Oz':
        sizes = [(work/f'TW{tool}.EXE').stat().st_size for tool in 'CEP']
        assert sum(sizes) <= 32*1024, sizes
        decoder = node('emit86.js', (ROOT/'bootstrap/decode.wasm').read_bytes(), flag, emitter)
        assert decoder == (ROOT/'tests/fixtures/decode86d.bin').read_bytes()
        for label, wasm, inputs in dense_cases():
            raw = node('emit86.js', wasm, flag, emitter)
            compare(wasm, raw)
            program.write_bytes(wasm)
            for n in inputs:
                assert xt(raw, n & MASK, MEM) == host(js(program), n, MEM), (label, n)
            print('PASS dense', label, len(raw))


def dense_cases():
    # Reuse checked page crossings, traps, nonzero offsets, calls and control flow.
    yield from memory_cases()
    for label, wasm in call_cases():
        yield label, wasm, [0, 12, 65535, -1]
    for x in (-32769, -32768, -1, 0, 1, 32767, 32768):
        yield str(x), wrap(bytes([65])+leb(x, True)), [0]
    # The last call to the first addition helper wraps past 32 KiB.
    yield 'far reuse', wrap(bytes.fromhex('2000'+'20006a'*3800)), [1, -1]
    source = b"""
        fn bump(x:i32)->i32 { x=x+1 return x+load8(1) }
        export fn run(n:i32)->i32 { return bump(n)+load8(2)+n }
    """
    yield 'shared across bodies', node('twc.js', source), [65535, -1]


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as directory:
        if '--portable' not in sys.argv:
            subprocess.run(['gcc', '-Os', '-std=c99', ROOT/'seed/back.c', '-o', Path(directory)/'back'], check=True)
        for flag, mode in [('-Os', '86c'), ('-Oz', '86d')]:
            suite(Path(directory), '--portable' not in sys.argv, flag, mode)
