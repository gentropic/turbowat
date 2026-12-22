"""E33 is a separate emitter. Neither build accepts the other's option."""
import os
import shutil
import subprocess
import sys

import pytest

from check import ROOT
from dosbox import dosbox
from test07 import wrap
from test08 import node

pytestmark = pytest.mark.backend


@pytest.fixture(scope='module')
def work(tmp_path_factory):
    folder = tmp_path_factory.mktemp('e33')
    subprocess.run(['node', ROOT/'tools/build33.js', folder], check=True)
    return folder


def test_unchecked_in_bounds(work):
    subprocess.run([sys.executable, ROOT/'tests/native/test33.py', work], check=True)


@pytest.mark.parametrize('args', [
    ['--unchecked'], ['-Oz', '--unchecked'], ['-O2', '--unchecked', '--unchecked'],
    ['-O2', '--uncheck'], ['-O2', 'TWU.WAS'], ['TWU.WAS'],
])
def test_require_opt_in(work, args):
    p = subprocess.run(['node', ROOT/'tools/emit86.js', *args], cwd=work,
                       input=wrap(bytes.fromhex('2000')), capture_output=True)
    assert p.returncode == 13 and not p.stdout


@pytest.mark.parametrize('code,status', [('2000 2d0100', 5), ('2000 280200 6a', 9),
                                         ('2000 2800fdff07', 5), ('ff', 8)])
def test_still_validate_input(work, code, status):
    p = subprocess.run(['node', ROOT/'tools/emit86.js', '-O2', '--unchecked', work/'TWU.WAS'],
                       input=wrap(bytes.fromhex(code)), capture_output=True)
    assert p.returncode == status and not p.stdout


@pytest.mark.dos
def test_unchecked_dos(work, tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    shutil.copyfile(work/'TWU.EXE', tmp_path/'TWU.EXE')
    wasm = node('twc.js', (ROOT/'tests/bench26/sieve.tw').read_bytes())
    (tmp_path/'SIEVE.WAS').write_bytes(wasm)
    batch = [
        '@echo off', 'TWU -O2 <SIEVE.WAS >BAD.BIN',
        'if errorlevel 14 goto end', 'if not errorlevel 13 goto end',
        'TWU -O2 --unchecked <SIEVE.WAS >FAST.BIN', ':end', 'exit', '',
    ]
    (tmp_path/'TEST.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles 20000',
                    '-c', 'test.bat'], cwd=tmp_path, env=env, capture_output=True,
                   check=True, timeout=60)
    assert not (tmp_path/'BAD.BIN').read_bytes()
    assert (tmp_path/'FAST.BIN').read_bytes() == node('emit86.js', wasm, '-O2', '--unchecked')
