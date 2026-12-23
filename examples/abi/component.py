# /// script
# dependencies = ["wasmtime==51.0.0"]
# ///
"""Run with uv run examples/abi/component.py from the repository root."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from wasmtime import Engine, Store, wat2wasm
from wasmtime.component import Component, Linker, Record


def uleb(n):
    while n >= 128:
        yield 128 | (n & 127)
        n >>= 7
    yield n


def build():
    source = Path(__file__).with_name('shift.tw')
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / 'shift.wasm'
        run(['node', 'tw.js', 'compile', source, '-o', output], check=True)
        core = output.read_bytes()
    # Reserve a core module index so symbolic references resolve in WAT.
    # Replace that empty module section with the unmodified compiler output.
    wat = source.with_suffix('.wat').read_text()
    shell = wat2wasm(wat)
    empty = wat2wasm('(component (core module))')
    assert shell.startswith(empty)
    return shell[:8] + b'\x01' + bytes(uleb(len(core))) + core + shell[len(empty):]


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('-o', type=Path, help='save the verified component')
    args = parser.parse_args()
    engine = Engine()
    store = Store(engine)
    binary = build()
    component = Component(engine, binary)
    instance = Linker(engine).instantiate(store, component)
    shift = instance.get_func(store, 'shift')
    for x, y, dx, expected in [(19, 23, 5, 24), (-3, -7, 1, -2), (2**31-1, 0, 1, -2**31)]:
        p = Record()
        p.x, p.y = x, y
        result = shift(store, p, dx)
        shift.post_return(store)
        assert (result.x, result.y) == (expected, y)
        assert (p.x, p.y) == (x, y)
        print(f'shift(({x}, {y}), {dx}) = ({result.x}, {result.y})')
    if args.o:
        args.o.write_bytes(binary)
