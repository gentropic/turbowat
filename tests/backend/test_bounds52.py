"""E52. Hand-encoded Wasm, checked against V8 and a Python oracle."""
import subprocess

import pytest

from build18 import ROOT, stage
from build52 import build
from check import MASK, TRAP, ZERO, xt
from roundtrip import leb
from test05 import host
from test07 import wrap
from test_slice51 import run64

pytestmark = pytest.mark.backend
INDEX = b'\x20\x00'
COUNT = b'\x41\x00\x28\x02\x00'  # load32(0), supplied by the host
SIGNED = INDEX + b'\x41\x00\x4e' + INDEX + COUNT + b'\x48\x71'
UNSIGNED = INDEX + COUNT + b'\x49'
ADDRESS = b'\x41' + leb(65534, signed=True) + INDEX + b'\x6a'
LOAD = b'\x2d\x00\x00'
GUARD = b'\x04\x40\x05\x00\x0b'  # if (void) else unreachable end


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('e52')
    build(folder)
    return folder


def test_growth(tools):
    for name in ('emit86', 'emit64'):
        old = stage('twc.js', (ROOT/'src/backend'/f'{name}.tw').read_bytes())
        new = (tools/f'{name}.wasm').read_bytes()
        for label, wasm in [('base', old), ('E52', new)]:
            dos = stage('emit86.js', wasm, '-O2')
            linux = stage('emit64.js', wasm)
            print(name, label, len(wasm), len(dos), len(linux))
            assert stage('emit86.js', wasm, '-O2', tools/'emit86.wasm') == dos
            assert stage('emit64.js', wasm, tools/'emit64.wasm') == linux


def images(tools, wasm):
    return (stage('emit86.js', wasm, '-O2', tools/'emit86.wasm'),
            stage('emit64.js', wasm, tools/'emit64.wasm'))


# E51's sentinel control, with the same dynamic count as the two direct traps.
SENTINEL = wrap(b'\x41' + leb(len(ZERO), signed=True) + b'\x21\x01' +
                SIGNED + b'\x04\x40' + ADDRESS + b'\x21\x01\x0b\x20\x01' + LOAD,
                locals=b'\x01\x01\x7f')


@pytest.mark.parametrize('label,wasm', [
    ('sentinel', SENTINEL),
    ('signed', wrap(SIGNED + GUARD + ADDRESS + LOAD)),
    ('unsigned', wrap(UNSIGNED + GUARD + ADDRESS + LOAD)),
])
def test_slice52(tools, tmp_path, label, wasm):
    module = tmp_path/'slice.wasm'
    module.write_bytes(wasm)
    dos, linux = images(tools, wasm)
    runner = ['node', ROOT/'tools/runner.js', module]
    if label != 'sentinel':
        runner.append('--unreachable')
    print(label, len(wasm), len(dos), len(linux))
    for count in (0, 3, 4):
        memory = count.to_bytes(4, 'little') + ZERO[4:65533] + b'!ABCD?' + ZERO[65539:]
        for i in (-1, 0, 1, 2, 3, 4, 0x7fffffff, -0x80000000, -65534):
            expected = (memory[65534+i] if 0 <= i < count else TRAP, memory)
            arg = i & MASK
            assert host(runner, arg, memory) == expected
            reads = []
            assert xt(dos, arg, memory, trace=lambda addr, size, wr, value:
                      reads.append((addr, size, wr))) == expected
            # A rejected index must never read either neighbouring byte.
            assert [addr for addr, size, wr in reads if addr >= 4] == (
                [65534 + i] if 0 <= i < count else [])
            assert run64(linux, arg, memory) == expected


def test_unsigned_value(tools):
    wasm = wrap(UNSIGNED)
    dos, linux = images(tools, wasm)
    modes = [stage('emit86.js', wasm, mode, tools/'emit86.wasm')
             for mode in ('-O0', '-Os', '-Oz')]
    edge = (0, 1, 65535, 65536, 0x7fffffff, 0x80000000, MASK)
    for right in edge:
        memory = right.to_bytes(4, 'little') + ZERO[4:]
        for left in edge:
            expected = (int(left < right), memory)
            for image in [dos, *modes]:
                assert xt(image, left, memory) == expected
            assert run64(linux, left, memory) == expected


@pytest.mark.parametrize('code', [
    INDEX + b'\x49',                         # missing comparison operand
    INDEX + b'\x00',                         # outside a void arm
    INDEX + b'\x04\x40\x00\x01\x0b' + INDEX,  # nonterminal trap
    INDEX + b'\x04\x40' + INDEX + b'\x00\x0b' + INDEX,  # live operand
    UNSIGNED + GUARD[:-1],                   # missing function end
])
def test_reject(tools, code):
    for name in ('emit86', 'emit64'):
        result = subprocess.run(['node', ROOT/f'tools/{name}.js', tools/f'{name}.wasm'],
                                input=wrap(code), capture_output=True)
        assert result.returncode and b'Emitter error' in result.stderr and not result.stdout
