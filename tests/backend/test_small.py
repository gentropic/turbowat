"""E18 native loader, guarded rebuilds and the real DOS batch."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from build18 import ROOT, TOOLS, seed, stage
from dosbox import dosbox

pytestmark = [pytest.mark.backend, pytest.mark.binutils]


@pytest.fixture(autouse=True)
def binutils():
    for name in ('AS', 'LD'):
        if not shutil.which(os.getenv(name, name.lower())):
            pytest.skip(f'set {name}')


@pytest.mark.parametrize('dos', [2, 6])
def test_small_rebuild(dos):
    output = subprocess.check_output([sys.executable, ROOT/'tests/native/measure18.py',
                                      '--check', '--dos', str(dos), '4', '4'])
    rows = [json.loads(line) for line in output.splitlines()]
    assert len(rows) == 18
    assert all(r['data'] == 4096 and r['total'] <= 24*1024 for r in rows)
    assert max(r['scratch'] for r in rows) <= 7*1024
    for key in TOOLS:
        assert [r['generation'] for r in rows if r['file']==f'TW{key}.BIN'] == [1,2]


@pytest.mark.dos
def test_small_dos(tmp_path):
    if not shutil.which(os.getenv('DOSBOX','dosbox')):
        pytest.skip('set DOSBOX')
    seed(tmp_path)
    # Classic DOSBox transfers control to a BAT file and can skip any
    # subsequent -c commands. Exit only in this temporary test copy.
    with (tmp_path/'REBUILD.BAT').open('ab') as batch:
        batch.write(b'exit\r\n')
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    prefix = dosbox()
    if '-time-limit' in prefix:
        prefix[prefix.index('-time-limit')+1] = '240'
    subprocess.run([*prefix, '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles 80000',
                    '-c', 'rebuild.bat'], env=env, capture_output=True,
                   check=True, timeout=255)
    nxt = tmp_path/'NEXT'
    for key in TOOLS:
        for ext in ('WAS','BIN'):
            name = f'TW{key}.{ext}'
            assert (nxt/name).read_bytes() == (tmp_path/name).read_bytes()
    assert (nxt/'MOD.WAS').read_bytes() == (ROOT/'bootstrap/module.wasm').read_bytes()
    raw = (ROOT/'tests/fixtures/module86d.bin').read_bytes()
    assert (nxt/'MOD.BIN').read_bytes() == raw
    assert (nxt/'MOD.EXE').read_bytes() == stage('pack86.js',raw)
    assert not list(tmp_path.rglob('TW18.$$$'))


@pytest.mark.dos
def test_dos_version_switch(tmp_path):
    if not shutil.which(os.getenv('DOSBOX','dosbox')):
        pytest.skip('set DOSBOX')
    seed(tmp_path)
    source = (ROOT/'examples/calls.tw').read_bytes()
    (tmp_path/'INPUT.TW').write_bytes(source)
    # A root spool must block DOS 3+ but leave DOS 2's directory path usable.
    marker = tmp_path/'TW18.$$$'
    marker.write_bytes(b'keep')
    batch = ['@echo off', 'ver set 3 30', 'TWC <INPUT.TW >BLOCK.WAS',
             'if not errorlevel 1 goto end', 'ver set 2 11', 'TWC <INPUT.TW >OK.WAS',
             'if errorlevel 1 goto end', 'echo OK>OK.TXT', ':end', 'exit', '']
    (tmp_path/'SWITCH.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles 80000',
                    '-c', 'switch.bat'], env=env, capture_output=True, check=True, timeout=60)
    assert marker.read_bytes() == b'keep'
    assert not (tmp_path/'TW18').exists()
    assert not (tmp_path/'BLOCK.WAS').read_bytes()
    assert (tmp_path/'OK.TXT').exists()
    assert (tmp_path/'OK.WAS').read_bytes() == stage('twc.js',source)
