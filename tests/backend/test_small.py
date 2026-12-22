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


def test_small_rebuild():
    output = subprocess.check_output([sys.executable, ROOT/'tests/native/measure18.py',
                                      '--check', '4', '4'])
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
