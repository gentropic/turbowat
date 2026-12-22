"""Compare compact 8086 code with back.c and execute trusted fusion cases."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import MASK, ROOT, ZERO, xt
from test05 import host, input_memory, js
from test07 import wrap
from test08 import node


def suite(work, native):
    if native:
        subprocess.run(['gcc', '-Os', '-std=c99', ROOT/'seed/back.c', '-o', work/'back'], check=True)
    subprocess.run(['node', ROOT/'tools/build11.js', '-Os', work], check=True)
    emitter = work/'emit86.wasm'

    def compare(wasm, raw):
        if native:
            subprocess.run([work/'back', '86c', work/'ref.bin'], input=wasm, check=True, capture_output=True)
            assert raw == (work/'ref.bin').read_bytes()

    backend = (work/'emit86.bin').read_bytes()
    for name in ('module', 'emit86', 'pack86', 'calls'):
        wasm = (work/f'{name}.wasm').read_bytes()
        raw = (work/f'{name}.bin').read_bytes()
        compare(wasm, raw)
        mem = bytearray(input_memory(wasm))
        mem[12:16] = (0x4f540000).to_bytes(4, 'little')
        mem[36:40] = bytes([3])+b'-Os'
        result = xt(backend, len(wasm), bytes(mem), name if '--measure' in sys.argv else None)
        assert result == host(js(emitter), len(wasm), mem)
        n, after = result
        assert n == len(raw) and after[65536:65536+n] == raw
    assert (work/'module.bin').read_bytes() == (ROOT/'tests/fixtures/module86c.bin').read_bytes()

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
        raw = node('emit86.js', wasm, '-Os', emitter)
        compare(wasm, raw)
        program = work/'case.wasm'
        program.write_bytes(wasm)
        for n in (0, 65535, -1, 0x7fffffff, -0x80000000):
            assert xt(raw, n & MASK, ZERO) == host(js(program), n, ZERO), (code, n)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as directory:
        suite(Path(directory), '--portable' not in sys.argv)
