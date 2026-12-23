"""E49. Verify cache decisions and clean/incremental equivalence."""
import os
import shutil
import struct
import subprocess

import pytest

from build18 import stage
from build34 import workstation
from build49 import build, batch
from dosbox import dosbox
from test_pack64 import linux
from test_segments47 import link, pack
from test_write35 import require_tools
from verify49 import verify

pytestmark = [pytest.mark.backend,pytest.mark.binutils]
PLAN = b'LEFT\r\nRIGHT\r\nMAIN\r\n'


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('incremental49')
    build(folder)
    return folder


def compiled(result):
    assert result.returncode==0, result.stderr
    return [line.split(b'<')[1].split(b'.')[0] for line in result.stdout.splitlines()
            if line.startswith(b'A:AWC ')]


@pytest.mark.parametrize('width',[1,17,256])
def test_cache(project,tmp_path,width):
    def plan():
        return compiled(batch(project,tmp_path,PLAN,width))

    for name in PLAN.decode().splitlines():
        shutil.copy(project/(name+'.TW'),tmp_path)
    assert plan()==PLAN.splitlines()
    for name in PLAN.decode().splitlines():
        shutil.copy(project/(name+'.WAS'),tmp_path)
        shutil.copy(project/'reference'/(name+'.C49'),tmp_path)
    assert plan()==[]
    for ext in ['TW','WAS','C49']:
        path = tmp_path/('RIGHT.'+ext)
        original = path.read_bytes()
        before = path.stat()
        for data in (original[:-1],original+b'x',original[:-1]+bytes([original[-1]^1])):
            path.write_bytes(data)
            os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
            assert plan()==[b'RIGHT']
        path.write_bytes(original)
    (tmp_path/'LEFT.WAS').unlink()
    assert plan()==[b'LEFT']
    (tmp_path/'MAIN.TW').unlink()
    assert batch(project,tmp_path,PLAN,width).returncode==31
    assert compiled(batch(project,tmp_path,b'=MAIN',width))==[]


def test_inputs(project,tmp_path):
    for data in [b'../LEFT',b'COM1',b'BAD\rX',b'=BAD&CMD',b'=TOOLONG99',b'']:
        result = batch(project,tmp_path,data)
        assert result.returncode==1 and not result.stdout
    exe = (project/'MKWAT.EXE').read_bytes()
    assert len(exe)-32+256+16*struct.unpack_from('<H',exe,10)[0]<=23408


@linux
@pytest.mark.linux
def test_linux(project):
    verify(project)


@pytest.mark.dos
def test_dos(project,tmp_path):
    prefix = dosbox()
    if not shutil.which(prefix[0]):
        pytest.skip('set DOSBOX')
    workstation(tmp_path)
    system,disk = tmp_path/'A',tmp_path/'B'
    for tool in ['AWC','AWS','AWL','AWP','MKWAT']:
        for ext in ['.EXE','.BIN']:
            shutil.copy(project/(tool+ext),system)
    for name in ['LEFT.TW','RIGHT.TW','MAIN.TW','MKWAT.TW','PROJECT.LST']:
        shutil.copy(project/name,disk)
    change = (disk/'LEFT.TW').read_bytes().replace(b'x*x',b'x*x+1')
    (disk/'CHANGE.TW').write_bytes(change)

    def launch(name,tail):
        return [f'A:MKWAT <PROJECT.LST >{name}.BAT','if errorlevel 1 exit',
                f'copy /b {name}.BAT+{tail}.BAT GO{name}.BAT',f'GO{name}.BAT']

    def script(path,lines):
        path.write_bytes(('\r\n'.join(lines)+'\r\n').encode())

    script(system/'RUN.BAT',['B:','A:AWC <MKWAT.TW >MKWAT.WAS','if errorlevel 1 exit',
                             'A:TWE <MKWAT.WAS >MKWAT.BIN','if errorlevel 1 exit']+launch('BUILD','FIRST'))
    script(disk/'FIRST.BAT',['copy /b APP.EXE COLD.EXE']+launch('WARM','SECOND'))
    script(disk/'SECOND.BAT',['copy /b APP.EXE WARM.EXE','copy /b CHANGE.TW LEFT.TW']+
                            launch('EDIT','THIRD'))
    script(disk/'THIRD.BAT',['APP >APP.TXT','A:MKWAT <PROJECT.LST >FINAL.BAT','exit'])
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*prefix,'-c',f'mount a "{system}"','-c',f'mount b "{disk}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:','-c','run.bat'],
                   cwd=tmp_path,env=env,capture_output=True,check=True,timeout=120)
    for name in ['MKWAT.WAS','MKWAT.BIN']:
        assert (disk/name).read_bytes()==(project/name).read_bytes()
    for name in ['BUILD.BAT','WARM.BAT','EDIT.BAT']:
        assert (disk/name).read_bytes()==(project/'reference'/name).read_bytes()
    assert (disk/'FINAL.BAT').read_bytes()==(disk/'WARM.BAT').read_bytes()
    for name in ['COLD.EXE','WARM.EXE']:
        assert (disk/name).read_bytes()==(project/'APP.EXE').read_bytes()
    assert (disk/'APP.TXT').read_bytes()==b'B'
    for name in PLAN.decode().splitlines():
        src = (disk/(name+'.TW')).read_bytes()
        (tmp_path/(name+'.WAS')).write_bytes(stage('twc.js',src))
    clean = link(project,tmp_path,PLAN)
    assert clean.returncode==0 and pack(project,clean.stdout).stdout==(disk/'APP.EXE').read_bytes()
