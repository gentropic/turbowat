"""Run only trusted E33 fixtures. Invalid addresses go to checked code only."""
from pathlib import Path
import sys

from check import MASK, TRAP, xt
from test05 import host, js
from test07 import wrap
from test08 import node
from test09 import fixtures
from speed26 import bounds_variants


def test(work):
    emitter = work/'TWU.WAS'
    program = work/'case.wasm'
    # Give the two nonadjacent pages different contents to catch wrong segments.
    mem = bytes(range(256))*256 + bytes(reversed(range(256)))*256
    for label, wasm, inputs in fixtures():
        if not label.startswith(('load', 'store')):
            continue
        program.write_bytes(wasm)
        normal = node('emit86.js', wasm, '-O2')
        raw = node('emit86.js', wasm, '-O2', '--unchecked', emitter)
        assert len(raw) < len(normal), label
        for n in inputs:
            ref = host(js(program), n, mem)
            assert xt(normal, n & MASK, mem) == ref, (label, n)
            if ref[0] != TRAP:
                assert xt(raw, n & MASK, mem) == ref, (label, n)

    # Exact sequences for zero static offset. The ES override survives.
    for op, direct in [('2d0000', '09d274024a268a07'),
                       ('280200', '1e09d27402061f')]:
        wasm = wrap(bytes.fromhex('2000'+op))
        raw = node('emit86.js', wasm, '-O2', '--unchecked')
        assert bytes.fromhex(direct) in raw
        assert b'\xcc' not in raw
        assert raw == node('emit86.js', wasm, '-O2', '--unchecked', emitter)

    for base in ('sieve', 'sort', 'words'):
        for page in (0, 1):
            name = base + ('-high' if page else '')
            for mode, wasm, raw, _ in bounds_variants(name):
                program.write_bytes(wasm)
                writes = set()

                def observe(addr, size, write, value):
                    if write:
                        writes.add(addr >> 16)

                assert xt(raw, 13, mem, trace=observe) == host(js(program), 13, mem), (mode, name)
                assert writes == {page}, (mode, name)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    test(Path(sys.argv[1]))
