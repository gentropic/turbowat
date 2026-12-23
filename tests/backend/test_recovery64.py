"""E64. Two compiler phases share an 8086 code reservation."""
from collections import Counter
import json
import os
import shutil
import struct
import subprocess

import pytest

from build18 import stage
from build64 import build
from dosbox import dosbox
from measure18 import invoke
from test_pack64 import linux
from test_write35 import require_tools
import verify50
import verify64

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('recover64')
    build(folder)
    return folder


@pytest.mark.parametrize('target,count',[('dos',37),('linux',22)])
def test_media(project,target,count):
    d = project/target
    files = json.loads((d/'files.json').read_text())
    assert len(files['ref'])==count
    assert {n for n in files['A'] if n.endswith('.BIN')}=={'TWC.BIN','TWE.BIN'}
    assert all(n.endswith(('.TW','.LST')) for n in files['B'])
    for drive,names in files.items():
        assert sorted(names)==sorted(p.name for p in (d/drive).iterdir())
    for path in (d/'A').glob('*.EXE'):
        data = path.read_bytes()
        assert len(data)-32+256+16*struct.unpack_from('<H',data,10)[0]<=23408
    for drives,extra in [(['A'],48),(['B','ref'],18)]:
        blocks = sum((p.stat().st_size+1023)//1024 for drive in drives for p in (d/drive).iterdir())
        assert blocks+extra<=354


def compile_dos(d,work,src,dest,mode,stats,**opts):
    exe = (d/'A'/(mode+'.EXE')).read_bytes()
    r = invoke('C',exe,work,src,dest,application=True,phases=True,code_bytes=16896,
               record_io=stats,dos=2,**opts)
    assert r['total']==(22016 if mode=='GEN' else 20736)
    assert not (work/'TW18').exists()
    return r


@pytest.mark.parametrize('mode',['GEN','PAGE'])
def test_handoff(project,tmp_path,mode):
    d = project/'dos'
    stats = Counter()
    for name in ('GEN.BIN','FIN.BIN'):
        shutil.copyfile(d/'ref'/name,tmp_path/name)
    for unit in ('STREAM','LEX','EXPR','STMT','MODULE','PREFIX'):
        dest = tmp_path/(unit+'.WAS')
        r = compile_dos(d,tmp_path,d/'A'/(unit+'.TW'),dest,mode,stats,short=unit=='STREAM')
        assert r['status']==0 and r['images']==['GEN.BIN','FIN.BIN']
        assert dest.read_bytes()==(d/'ref'/dest.name).read_bytes()
        stats['code'] += r['code']
    print(mode,stats)
    # A rejected source must never load the prefix writer.
    r = compile_dos(d,tmp_path,d/'B/REJECT.TW',tmp_path/'reject',mode,stats)
    assert r['status']==24 and r['images']==['GEN.BIN']
    assert not (tmp_path/'reject').read_bytes()


@pytest.mark.parametrize('broken',[None,b'bad header',bytes(16896)],ids=['missing','short','oversized'])
def test_missing_phase(project,tmp_path,broken):
    d = project/'dos'
    shutil.copyfile(d/'ref/GEN.BIN',tmp_path/'GEN.BIN')
    if broken is not None:
        (tmp_path/'FIN.BIN').write_bytes(broken)
    dest = tmp_path/'out'
    r = compile_dos(d,tmp_path,d/'B/LEN.TW',dest,'PAGE',Counter())
    assert r['status']==255 and not dest.read_bytes()


def test_cross(project):
    for unit in ('SUM','BAD','LEN','TRAP'):
        src = (project/'dos/B'/(unit+'.TW')).read_bytes()
        assert stage('twc.js',src,project/'linux/ref/AWC64.WAS')==(project/'dos/ref'/(unit+'.WAS')).read_bytes()


@pytest.mark.dos
@pytest.mark.parametrize('target',['dos','linux'])
def test_recovery(project,tmp_path,target):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    d = project/target
    a,b = d/'A',tmp_path/'B'
    shutil.copytree(d/'B',b)
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(time_limit=480),'-c',f'mount a "{a}"','-c',f'mount b "{b}"',
                    '-c','cycles 100000','-c','ver set 2 00','-c','a:','-c','call recover.bat',
                    '-c','exit'],cwd=tmp_path,env=env,capture_output=True,check=True,timeout=510)
    for name in json.loads((d/'files.json').read_text())['ref']:
        assert (b/name).read_bytes()==(d/'ref'/name).read_bytes(),name
    if target=='dos':
        verify64.verify(project,b)


@linux
@pytest.mark.linux
def test_linux(project):
    verify50.verify(project,project/'linux/ref')
