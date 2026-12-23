"""Compare both timed 8086 compilers against the workstation outputs."""
import json
import os
import shutil
import struct
import subprocess

import pytest

from build57 import build
from dosbox import dosbox
from test_write35 import require_tools

pytestmark = [pytest.mark.backend, pytest.mark.binutils]


@pytest.fixture(scope='module')
def kit(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('compiler57')
    build(folder)
    return folder


def test_same_loader(kit):
    first = (kit/'A54.EXE').read_bytes()
    assert first.replace(b'A54.BIN', b'A55.BIN') == (kit/'A55.EXE').read_bytes()
    assert (kit/'A55.BIN').stat().st_size < (kit/'A54.BIN').stat().st_size <= 20480


@pytest.mark.dos
def test_dos(kit, tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    b = tmp_path/'B'
    b.mkdir()
    cases = json.loads((kit/'cases.json').read_text())
    assert cases == ['SUM', 'SLICE', 'UNIT', 'SELF']
    lines = ['B:']
    for name in cases:
        shutil.copy(kit/f'{name}.TW', b)
        for tool in ('A54', 'A55'):
            lines += [f'A:{tool} <{name}.TW >{tool}{name}.DAT', 'if errorlevel 1 exit']
    lines += ['echo PASS >DONE.TXT', 'exit', '']
    (b/'RUN.BAT').write_bytes('\r\n'.join(lines).encode())
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount a "{kit}"', '-c', f'mount b "{b}"',
                    '-c', 'cycles max', '-c', 'ver set 2 00', '-c', 'b:', '-c', 'run.bat'],
                   cwd=tmp_path, env=env, capture_output=True, check=True, timeout=120)
    assert (b/'DONE.TXT').read_bytes().strip() == b'PASS'
    for name in cases:
        expected = (kit/f'{name}.WAS').read_bytes()
        for tool in ('A54', 'A55'):
            data = (b/f'{tool}{name}.DAT').read_bytes()
            assert data[:-8] == expected
            start, end = struct.unpack('<II', data[-8:])
            assert start <= end
