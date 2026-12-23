"""E60. Link the frontend twice, keeping both generations for comparison."""
import json
import os
import shutil
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build60 import build, frontend, link
from dosbox import dosbox
from measure18 import invoke
from test_write35 import require_tools
import verifydos50

pytestmark = [pytest.mark.backend, pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('split60')
    build(folder)
    return folder/'dos'


def test_media(project):
    files = json.loads((project/'files.json').read_text())
    assert len(files['ref'])==50
    assert {name for name in files['A'] if name.endswith('.BIN')}=={'TWC.BIN','TWE.BIN'}
    assert set(files['B'])=={'LEFT.TW','RIGHT.TW','MAIN.TW','PROJECT.LST','SUM.TW','BAD.TW','VIEWS.TW'}
    for drive,names in files.items():
        assert sorted(names)==sorted(p.name for p in (project/drive).iterdir())
    for path in (project/'A').glob('*.EXE'):
        data = path.read_bytes()
        assert len(data)-32+256+16*struct.unpack_from('<H',data,10)[0]<=23408
    for drives,overhead in [(['A'],48), (['B','ref'],24)]:
        blocks = sum((p.stat().st_size+1023)//1024 for d in drives for p in (project/d).iterdir())
        assert blocks+overhead<=354


def test_split(project,tmp_path):
    a,ref = project/'A',project/'ref'
    plan = (a/'UNITS.LST').read_bytes()
    # A concatenated build would exceed the original seed's table.
    rejected = subprocess.run(['node',ROOT/'tools/twc.js',ROOT/'bootstrap/module.wasm'],
                              input=frontend().encode(),capture_output=True)
    assert rejected.returncode==16 and not rejected.stdout
    assert link(ref,plan,ref/'AWN.WAS',1)==(ref/'GEN.BIN').read_bytes()
    assert (ref/'GEN.BIN').read_bytes()==(ref/'AGAIN.BIN').read_bytes()
    shutil.copyfile(ref/'GEN.BIN',tmp_path/'AWC.BIN')
    exe = (a/'AWC.EXE').read_bytes()
    for name in plan.decode().splitlines():
        src = a/(name+'.TW')
        dest = tmp_path/(name+'.WAS')
        result = invoke('C',exe,tmp_path,src,dest,short=True,dos=2,application=True)
        assert result['status']==0 and result['total']==23408
        assert dest.read_bytes()==(ref/dest.name).read_bytes()==stage('view59.js',src.read_bytes(),'1')
    assert link(tmp_path,plan,ref/'AWN.WAS')==(ref/'GEN.BIN').read_bytes()

    # Edit one keyword in LEX, compile just that unit with GEN and
    # relink against the other four unmodified objects.
    lex = tmp_path/'EDIT.TW'
    lex.write_bytes((a/'LEX.TW').read_bytes().replace(b'0x6e616373',b'0x70657473'))  # scan -> step
    (tmp_path/'LEX.WAS').rename(tmp_path/'LEX.OLD')
    result = invoke('C',exe,tmp_path,lex,tmp_path/'LEX.WAS',short=True,dos=2,application=True)
    assert result['status']==0
    edited = link(tmp_path,plan,ref/'AWN.WAS')
    assert edited!=(ref/'GEN.BIN').read_bytes() and len(edited)<18432
    (tmp_path/'AWC.BIN').write_bytes(edited)
    example = tmp_path/'EDITED.TW'
    example.write_bytes((project/'B/VIEWS.TW').read_bytes().replace(b'scan i,a',b'step i,a'))
    out = tmp_path/'EDITED.WAS'
    result = invoke('C',exe,tmp_path,example,out,short=True,dos=2,application=True)
    assert result['status']==0 and out.read_bytes()==(ref/'VIEWS.WAS').read_bytes()


@pytest.mark.dos
def test_recovery(project,tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    a,b = project/'A',tmp_path/'B'
    shutil.copytree(project/'B',b)
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(time_limit=600),'-c',f'mount a "{a}"','-c',f'mount b "{b}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:','-c','call recover.bat',
                    '-c','exit'],cwd=tmp_path,env=env,capture_output=True,check=True,timeout=630)
    verifydos50.verify(project.parent,b)
