"""Run each E58 recovery batch with only its manifest inputs."""
import json
import os
import shutil
import struct
import subprocess

import pytest

from build18 import stage
from build58 import build
from dosbox import dosbox
from measure18 import invoke
from test_pack64 import linux
from test_write35 import require_tools
import verify50
import verifydos50

pytestmark = [pytest.mark.backend, pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('recover58')
    build(folder)
    return folder


@pytest.mark.parametrize('target,count', [('dos',35), ('linux',22)])
def test_media(project,target,count):
    d = project/target
    files = json.loads((d/'files.json').read_text())
    assert len(files['ref']) == count
    assert {n for n in files['A'] if n.endswith('.BIN')} == {'TWC.BIN','TWE.BIN'}
    assert all(n.endswith(('.TW','.LST')) for n in files['B'])
    assert not set(files['B']).intersection(files['ref'])
    for drive,names in files.items():
        assert sorted(names)==sorted(p.name for p in (d/drive).iterdir())
    for path in (d/'A').glob('*.EXE'):
        data = path.read_bytes()
        assert len(data)-32+256+16*struct.unpack_from('<H',data,10)[0]<=23408
    blocks = sum((p.stat().st_size+1023)//1024 for drive in ['B','ref'] for p in (d/drive).iterdir())
    assert blocks+18<=354


def test_emitter_modes(project,tmp_path):
    d = project/'dos'
    ref = d/'ref'
    # Both loaders call the same recovered TWE with a different option.
    for loader,name in [('DENSE','AWC'),('NEWE','MOD'),('NEWE','SUM'),('NEWE','BAD')]:
        dest = tmp_path/(name+'.BIN')
        result = invoke('E',(d/'A'/(loader+'.EXE')).read_bytes(),ref,ref/(name+'.WAS'),dest,
                        short=True,dos=2)
        assert result['status']==0 and result['total']<=23408
        assert dest.read_bytes()==(ref/dest.name).read_bytes()


def test_resident_frontend(project):
    # Run the resident frontend in Node even on hosts without Linux.
    compiler = project/'linux/ref/AWC64.WAS'
    for name in ['SUM','BAD','AWS','AWC']:
        src = (project/'dos/B'/(name+'.TW')).read_bytes()
        expected = (project/'dos/ref'/(name+'.WAS')).read_bytes()
        assert stage('twc.js',src,compiler)==expected


@pytest.mark.dos
@pytest.mark.parametrize('target', ['dos','linux'])
def test_recover(project,target,tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    d = project/target
    a, b = d/'A', tmp_path/'B'
    shutil.copytree(d/'B',b)
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(time_limit=300), '-c', f'mount a "{a}"', '-c', f'mount b "{b}"',
                    '-c', 'cycles max', '-c', 'ver set 2 00', '-c', 'a:', '-c', 'call recover.bat',
                    '-c', 'exit'], cwd=tmp_path, env=env, capture_output=True, check=True, timeout=330)
    for name in json.loads((d/'files.json').read_text())['ref']:
        assert (b/name).read_bytes()==(d/'ref'/name).read_bytes(), name
    if target=='dos':
        verifydos50.verify(project,b)


@linux
@pytest.mark.linux
def test_linux(project):
    verify50.verify(project,project/'linux/ref')
