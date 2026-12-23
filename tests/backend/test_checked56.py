"""Compile both checked filters through the DOS pipeline and verify their effects."""
import os
import shutil
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build52 import source
from build56 import build
from check import TRAP, ZERO, xt
from dosbox import dosbox
from test05 import host, js
from test_write35 import require_tools

pytestmark = pytest.mark.backend


@pytest.mark.parametrize('name', ['sum', 'bad'])
def test_read(name, tmp_path):
    src = (ROOT/'tests/fixtures'/f'{name}56.tw').read_bytes()
    wasm = stage('slice54.js', src)
    module = tmp_path/'test.wasm'
    module.write_bytes(wasm)
    # One capacity guard, plus an index guard only after invalidation.
    assert wasm.count(bytes.fromhex('49 0440 05 00 0b')) == (1 if name=='sum' else 2)
    emitter = tmp_path/'callable.wasm'
    emitter.write_bytes(stage('twc.js', source('emit86')))
    raw = stage('emit86.js', wasm, '-Oz', emitter)
    for sample in (b'ABCD', b'\xff\xff\x00\x80'):
        before = ZERO[:4096] + sample + ZERO[4100:]
        after = bytearray(before)
        after[65534:65538] = sample
        if name == 'sum':
            after[65536:65540] = sum(sample).to_bytes(4, 'little')
        expected = (4 if name=='sum' else TRAP, bytes(after))
        assert host(js(module)+['--unreachable'], 4, before) == expected
        reads = []
        def trace(addr, size, write, value):
            if not write and addr >= 65534:
                reads.append(addr)
        assert xt(raw, 4, before, trace=trace) == expected
        assert reads == (list(range(65534,65538)) if name=='sum' else [])


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('checked56')
    build(folder)
    return folder


@pytest.mark.binutils
def test_memory(project):
    assert sorted(p.name for p in (project/'B').iterdir()) == ['BAD.TW','SUM.TW']
    for tool in ('AWC', 'TWE', 'TWP'):
        exe = (project/'A'/f'{tool}.EXE').read_bytes()
        size = len(exe)-32+256+16*struct.unpack_from('<H',exe,10)[0]
        assert size <= 23408


@pytest.mark.binutils
@pytest.mark.dos
def test_dos(project, tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    a, b = project/'A', tmp_path/'B'
    shutil.copytree(project/'B', b)
    shutil.copy(project/'ref/INPUT.DAT', b)
    lines = ['B:']
    for name in ('SUM', 'BAD'):
        for tool, src, dst in [('AWC','TW','WAS'), ('TWE','WAS','BIN'), ('TWP','BIN','EXE')]:
            lines += [f'A:{tool} <{name}.{src} >{name}.{dst}', 'if errorlevel 1 exit']
    lines += ['SUM <INPUT.DAT >SUM.OUT', 'if errorlevel 1 exit',
              'BAD <INPUT.DAT >BAD.OUT', 'if errorlevel 254 exit',
              'if not errorlevel 253 exit', 'echo PASS >DONE.TXT', 'exit', '']
    (b/'RUN.BAT').write_bytes('\r\n'.join(lines).encode())
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount a "{a}"', '-c', f'mount b "{b}"',
                    '-c', 'cycles max', '-c', 'ver set 2 00', '-c', 'b:', '-c', 'run.bat'],
                   cwd=tmp_path, env=env, capture_output=True, check=True, timeout=120)
    assert (b/'DONE.TXT').read_bytes().strip() == b'PASS'
    for ref in (project/'ref').iterdir():
        assert (b/ref.name).read_bytes() == ref.read_bytes()
