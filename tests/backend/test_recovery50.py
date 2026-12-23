"""Check recovery media, DOS memory budgets and all cross-packager profiles."""
import json
import shutil
import struct

import pytest

from build50 import PROFILES, build
from dosbox import dosbox
from measure18 import invoke
from test_pack64 import linux
from test_write35 import require_tools
import verify50
import verifydos50

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('recovery50')
    build(folder)
    return folder


@pytest.mark.parametrize('target',['dos','linux'])
def test_inputs(project,target):
    d = project/target
    files = json.loads((d/'files.json').read_text())
    assert {n for n in files['A'] if n.endswith('.BIN')}=={'TWC.BIN','TWE.BIN'}
    assert all(n.endswith(('.TW','.LST')) for n in files['B'])
    assert not set(files['B']).intersection(files['ref'])
    for drive,names in files.items():
        assert sorted(names)==sorted(p.name for p in (d/drive).iterdir())
    for path in (d/'A').glob('*.EXE'):
        data = path.read_bytes()
        assert len(data)-32+256+16*struct.unpack_from('<H',data,10)[0]<=23408
    # 354 data clusters on the 360 KiB FAT12 disk. Leave room for
    # the probes, batch tail and timing files.
    blocks = sum((p.stat().st_size+1023)//1024 for drive in ['B','ref'] for p in (d/drive).iterdir())
    assert blocks+16<=354


def test_cross_packager(project,tmp_path):
    d = project/'linux'
    for i,name in [(i,n) for i,(n,_) in enumerate(PROFILES)]+[(0,'AWE64')]:
        dest = tmp_path/name
        exe = (d/'A'/f'PACK{i}.EXE').read_bytes()
        result = invoke('P',exe,d/'ref',d/'ref'/(name+'.RAW'),dest,
                        short=True,dos=2,code_bytes=8192)
        assert result['status']==0 and result['total']<=23408
        assert dest.read_bytes()==(d/'ref'/(name+'.ELF')).read_bytes()


@pytest.mark.dos
def test_dos(project):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    verifydos50.verify(project,project/'dos/ref')


@linux
@pytest.mark.linux
def test_linux(project):
    verify50.verify(project,project/'linux/ref')
