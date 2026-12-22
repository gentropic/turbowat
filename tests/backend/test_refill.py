"""Refillable filters with real files, a pipe, DOS, and the C frontend."""
import os
import shutil
import subprocess
import sys

import pytest

from build16 import build
from check import ROOT
from dosbox import dosbox
from test07 import wrap

pytestmark = pytest.mark.backend


def large_module():
    # Use padded LEBs and fused increments to keep the emitted code small.
    zero = bytes.fromhex('8080808000')
    inc = b'\x20'+zero+bytes.fromhex('4181808080006a21')+zero
    return wrap(inc*3600 + b'\x20\x00')


def test_refills():
    subprocess.run(['node', 'tests/backend/refill.js'], cwd=ROOT, check=True)


def test_pipe_and_file(tmp_path):
    source = tmp_path/'long.tw'
    source.write_bytes(b'//'+b'a'*70000+b'\n'+(ROOT/'src/frontend/module.tw').read_bytes())
    assert subprocess.check_output(['node', ROOT/'tools/stream.js', 'twc', source]) == (
        ROOT/'bootstrap/module.wasm').read_bytes()
    path = tmp_path/'long.wasm'
    data = large_module()
    assert len(data) > 65536
    path.write_bytes(data)
    cmd = ['node', ROOT/'tools/stream.js', 'emit86', '-Oz', '--chunk', '7']
    raw = subprocess.check_output(cmd+[path])
    assert len(raw) == 23+3600*8
    assert raw == subprocess.check_output(cmd+['--length', str(len(data)), '-'], input=data)
    truncated = subprocess.run(cmd+['--length', str(len(data)), '-'], input=data[:-1], capture_output=True)
    assert truncated.returncode == 15 and not truncated.stdout
    assert f'at byte {len(data)-1}'.encode() in truncated.stderr


@pytest.mark.linux
@pytest.mark.skipif(sys.platform != 'linux', reason='C seed comparison on Linux')
def test_import_against_seed(tmp_path):
    subprocess.run(['gcc', '-Os', '-std=c99', ROOT/'seed/front.c', '-o', tmp_path/'front'], check=True)
    def generate(expr):
        return subprocess.check_output(
            ['node', '-e', "const s=require('./tools/refill'); process.stdout.write("+expr+")"], cwd=ROOT)
    wasm = tmp_path/'ref.wasm'
    for tool in ('twc', 'emit86', 'pack86'):
        subprocess.run([tmp_path/'front', wasm], input=generate(f"s.importSource('{tool}')"), check=True)
        assert wasm.read_bytes() == generate(f"s.bind(s.compile('{tool}'))")


@pytest.mark.dos
@pytest.mark.binutils
def test_dos_refill(tmp_path):
    for tool in ('AS', 'LD', 'DOSBOX'):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f'set {tool}')
    build(tmp_path, 31)
    data = large_module()
    (tmp_path/'LONG.WAS').write_bytes(data)
    (tmp_path/'MOD.WAS').write_bytes((ROOT/'bootstrap/module.wasm').read_bytes())
    (tmp_path/'BAD.WAS').write_bytes(data[:-1])
    (tmp_path/'MOD.TW').write_bytes((ROOT/'src/frontend/module.tw').read_bytes())
    batch = ['@echo off', 'TWCR <MOD.TW >SELF.WAS', 'if errorlevel 1 goto end',
             'TWER -Oz <SELF.WAS >SELF.BIN', 'if errorlevel 1 goto end',
             'TWPR <SELF.BIN >SELF.EXE', 'if errorlevel 1 goto end',
             'SELF <MOD.TW >NEXT.WAS', 'if errorlevel 1 goto end']
    for mode in ('0','s','z'):
        batch += [f'TWER -O{mode} <MOD.WAS >OUT{mode.upper()}.BIN', 'if errorlevel 1 goto end']
    batch += ['TWER -Oz <LONG.WAS >LONG.BIN', 'if errorlevel 1 goto end',
              'TWER -Oz <BAD.WAS >BAD.BIN', 'if not errorlevel 1 goto end',
              'echo OK>OK.TXT', ':end', 'exit', '']
    (tmp_path/'TEST.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles 30000',
                    '-c', 'test.bat'], env=env, capture_output=True, check=True, timeout=100)
    for name in ('SELF.WAS', 'NEXT.WAS'):
        assert (tmp_path/name).read_bytes() == (ROOT/'bootstrap/module.wasm').read_bytes()
    assert (tmp_path/'SELF.EXE').read_bytes() == subprocess.check_output(
        ['node', ROOT/'tools/pack86.js'], input=(ROOT/'tests/fixtures/module86d.bin').read_bytes())
    for mode, suffix in [('0',''), ('S','c'), ('Z','d')]:
        assert (tmp_path/f'OUT{mode}.BIN').read_bytes() == (ROOT/f'tests/fixtures/module86{suffix}.bin').read_bytes()
    expected = subprocess.check_output(['node', ROOT/'tools/stream.js', 'emit86', '-Oz', tmp_path/'LONG.WAS'])
    assert (tmp_path/'LONG.BIN').read_bytes() == expected
    assert not (tmp_path/'BAD.BIN').read_bytes()
    assert (tmp_path/'OK.TXT').exists()
