"""E55. Reuse the unmodified E45 data layout and code slot."""
import subprocess

import pytest

from build18 import ROOT, stage
from build55 import build, source
from check import ZERO, xt
from measure18 import invoke
from test05 import host, js
from test07 import wrap
from test_slice54 import SUM, READ, compile54
from test_write35 import require_tools

pytestmark = pytest.mark.backend


@pytest.fixture(scope='module')
def emitter(tmp_path_factory):
    path = tmp_path_factory.mktemp('resident55')/'emit.wasm'
    path.write_bytes(stage('twc.js', source(False), ROOT/'bootstrap/module.wasm'))
    return path


def test_slots(emitter, tmp_path):
    # All eight positive displacements, the shared negative range, then
    # the inline fallback. Exercise delayed increments and shared calls.
    args = ','.join(f'a{i}:i32' for i in range(8))
    values = ','.join(f'n+{i}' for i in range(8))
    bindings = ''.join(f'let x{i} = n+{i}\n' for i in range(23))
    src = (f'fn f({args}) -> i32 {{ return ' + '+'.join(f'a{i}' for i in range(8)) +
           f' }}\nexport fn run(n:i32) -> i32 {{\n{bindings}x0 = x0+1\n' +
           f'return f({values})+' + '+'.join(f'x{i}' for i in range(23)) + ' }')
    wasm = stage('twc.js', src.encode())
    path = tmp_path/'slots.wasm'
    path.write_bytes(wasm)
    for mode in ('-O0', '-Os', '-O2', '-Oz'):
        raw = stage('emit86.js', wasm, mode, emitter)
        if mode != '-Oz':
            assert raw == stage('emit86.js', wasm, mode)
        for n in (0, 65535, 0x7fffffff, 0xffffffff):
            assert xt(raw, n, ZERO) == host(js(path), n, ZERO)


@pytest.mark.parametrize('op', [79, 91, 99])
def test_private_ids(emitter, op):
    bad = wrap(bytes([32, 0, 32, 0, op]))
    result = subprocess.run(['node', ROOT/'tools/emit86.js', '-Oz', emitter],
                            input=bad, capture_output=True)
    assert result.returncode == 8 and not result.stdout


@pytest.fixture(scope='module')
def kit(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('kit55')
    build(folder)
    return folder


@pytest.mark.binutils
def test_rebuild(kit, tmp_path):
    raw = (kit/'AWC.BIN').read_bytes()
    assert len(raw) < 18432 < len(stage('emit86.js', (kit/'AWC.WAS').read_bytes(), '-Oz'))
    dest = tmp_path/'AWC.BIN'
    row = invoke('E', (kit/'TWE.EXE').read_bytes(), kit, kit/'AWC.WAS', dest,
                 short=True, trace=True, dos=2)
    print(row)
    assert row['status'] == 0 and row['total'] <= 23504
    assert dest.read_bytes() == raw


@pytest.mark.binutils
@pytest.mark.parametrize('src', [
    SUM,
    SUM.replace(READ, b'i = i+1 total += s[i]'),
    SUM.replace(READ, b'scan i,s { '*30 + READ + b' }'*30 + READ),
    b''.join(f'fn f{i}() -> i32 {{ return {i} }}\n'.encode() for i in range(252))
    + b'export fn run(n:i32) -> i32 { return f251() }',
    (ROOT/'examples/exports/main.tw').read_bytes(),
    SUM.replace(READ, b'total += s[missing]'),
], ids=['sum', 'guard', 'depth', 'slots', 'imports', 'reject'])
def test_compiler(kit, tmp_path, src):
    path = tmp_path/'INPUT.TW'
    path.write_bytes(src)
    dest = tmp_path/'OUT.WAS'
    row = invoke('C', (kit/'AWC.EXE').read_bytes(), kit, path, dest,
                 short=True, trace=True, dos=2, application=True)
    print(row)
    assert row['total'] == 23408 and row['stack_used'] <= 1024
    if b'missing' in src:
        assert row['status'] != 0 and not dest.read_bytes()
    else:
        assert row['status'] == 0 and dest.read_bytes() == compile54(src)
