"""Run the two-drive batch without ROMs or a DOS boot image."""
import os
import shutil
import subprocess

import pytest

from build import ROOT
from build34 import workstation
from dosbox import dosbox


@pytest.mark.dos
@pytest.mark.binutils
def test_dual_rebuild(tmp_path):
    for tool in ('AS', 'LD', 'DOSBOX'):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f'set {tool}')
    workstation(tmp_path)
    system, work = tmp_path/'A', tmp_path/'B'
    with (system/'REBUILD.BAT').open('ab') as batch:
        batch.write(b'exit\r\n')
    original = {p.name: p.read_bytes() for p in system.iterdir()}
    # The seed must ignore this invalid local image. The rebuild replaces it.
    (work/'TWC.BIN').write_bytes(b'wrong drive')
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    prefix = dosbox()
    if '-time-limit' in prefix:
        prefix[prefix.index('-time-limit')+1] = '240'
    subprocess.run([*prefix, '-c', f'mount a "{system}"', '-c', f'mount b "{work}"',
                    '-c', 'cycles max', '-c', 'ver set 2 00', '-c', 'a:',
                    '-c', 'rebuild.bat'], cwd=tmp_path, env=env,
                   capture_output=True, check=True, timeout=255)
    assert {p.name: p.read_bytes() for p in system.iterdir()} == original
    assert not (work/'TW18').exists()
    for key in 'CEP':
        name = 'TW'+key+'.BIN'
        assert (work/name).read_bytes() == original[name]
    assert (work/'MOD.WAS').read_bytes() == (ROOT/'bootstrap/module.wasm').read_bytes()
    assert (work/'MOD.BIN').read_bytes() == (ROOT/'tests/fixtures/module86d.bin').read_bytes()
    expected = subprocess.check_output(['node', ROOT/'tools/pack86.js'],
                                       input=(work/'MOD.BIN').read_bytes())
    assert (work/'MOD.EXE').read_bytes() == expected
