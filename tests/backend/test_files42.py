"""Direct object input, compared with E41's independent container reader."""
import json
import os
import shutil
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build34 import workstation
from build41 import linker
from build42 import build, linux_image
from dosbox import dosbox
from test_pack64 import execute, linux
from test_write35 import require_tools


pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('files42')
    build(folder)
    return folder


def run(project,folder,plan,width=256):
    return subprocess.run(['node',ROOT/'tests/backend/files42.js',project/'AWL.WAS',str(width)],
                          input=plan,cwd=folder,capture_output=True,timeout=10)


def test_loader(project):
    for name,limit in [('AWL',23408),('MKWAT',9888)]:
        exe = (project/(name+'.EXE')).read_bytes()
        assert len(exe)-32+256+16*struct.unpack_from('<H',exe,10)[0]<=limit
    batch = (project/'BUILD.BAT').read_bytes()
    assert b'COPY' not in batch and b'.LNK' not in batch and b'AWL <PROJECT.LST' in batch
    assert stage('mkwat.js',b'=LEFT\n=RIGHT\nMAIN',project/'MKWAT.WAS').count(b'A:AWC')==1


@pytest.mark.parametrize('width',[1,31,256])
def test_reads(project,width):
    for folder,stem in [(project,'APP'),(project/'big','BIG')]:
        plan = (folder/'PROJECT.LST').read_bytes()
        expected = [name.lstrip('=')+'.WAS' for name in plan.decode().splitlines()]
        if width==1:
            plan = plan.replace(b'\r\n',b'\n').rstrip()
        result = run(project,folder,plan,width)
        assert result.returncode==0 and result.stdout==(folder/(stem+'.BIN')).read_bytes()
        assert json.loads(result.stderr)==dict(opened=expected,
            count=sum((folder/name).stat().st_size for name in expected))


@pytest.mark.parametrize('plan,code',[
    (b'',19),(b'MISSING',20),(b'../LEFT',19),(b'CON',19),(b'LEFT\rX',19),
    (b'LEFT\n\nRIGHT',19),(b'=',19),(b'LEFT\nLEFT',18),(b'MAIN',18),
    (b'A'*9,19),(b'LEFT\0',19),(b'LEFT\n=MISSING',20)])
def test_bad_plan(project,plan,code):
    result = run(project,project,plan)
    assert result.returncode==code and not result.stdout


def test_file_boundaries(project,tmp_path):
    src = (project/'LEFT.WAS').read_bytes()
    for data in [b'',src[:-1],src+b'X',src+src]:
        (tmp_path/'A.WAS').write_bytes(data)
        for width in [1,256]:
            p = run(project,tmp_path,b'A\nUNOPENED\n',width)
            assert p.returncode in (6,15) and not p.stdout
            assert json.loads(p.stderr)['opened']==['A.WAS']


@linux
@pytest.mark.linux
def test_linux(project):
    tools = project/'linux'
    wasm = execute(tools/'awc64',(tools/'awl64.tw').read_bytes())
    assert wasm==(tools/'awl64.wasm').read_bytes()
    assert linux_image(tools,execute(tools/'filters/twe64',wasm))==(tools/'awl64').read_bytes()
    ref = project/'ref64.wasm'
    ref.write_bytes(stage('twc.js',linker(linux=True)))
    for folder in [project,project/'big']:
        plan = (folder/'PROJECT.LST').read_bytes()
        raw = subprocess.run([tools/'awl64'],input=plan,cwd=folder,capture_output=True,check=True,timeout=10)
        names = [name.lstrip('=') for name in plan.decode().splitlines()]
        blob = b''.join(k.encode()+b'\n'+(folder/(k+'.WAS')).read_bytes() for k in names)
        assert raw.stdout==stage('emit64.js',blob,ref)
        app = folder/'demo'
        app.write_bytes(execute(tools/'awp64',raw.stdout))
        app.chmod(0o755)
        assert execute(app,b'')==b'A'
    for invalid in [b'UNKNOWN',b'LEFT\nLEFT',b'../LEFT']:
        p = subprocess.run([tools/'awl64'],input=invalid,cwd=project,capture_output=True,timeout=10)
        assert p.returncode and not p.stdout


@pytest.mark.dos
def test_dos(project,tmp_path):
    dos_project(project,tmp_path)


def dos_project(project,tmp_path,missing=None,packager=False,libraries=False):
    prefix = dosbox()
    if not shutil.which(prefix[0]):
        pytest.skip('set DOSBOX')
    workstation(tmp_path)
    system,disk = tmp_path/'A',tmp_path/'B'
    for tool in ['AWC','AWL','AWP','MKWAT']+(['AWS'] if libraries else []):
        for ext in ['.EXE','.BIN']:
            shutil.copy(project/(tool+ext),system)
    members = ['LEFT.WAS','RIGHT.WAS','UNUSED.WAS'] if libraries else ['LEFT.TW','RIGHT.TW']
    for name in members+['MAIN.TW','PROJECT.LST']:
        shutil.copy(project/name,disk)
    batch = ['B:']
    rebuild = ['AWS','MKWAT'] if libraries else ['AWL','MKWAT']
    if packager:
        rebuild.append('AWP')
    for name in rebuild:
        shutil.copy(project/(name+'.TW'),disk)
        batch.extend([f'A:AWC <{name}.TW >{name}.WAS','if errorlevel 1 goto fail',
                      f'A:TWE <{name}.WAS >{name}.BIN','if errorlevel 1 goto fail'])
    batch.extend(['A:MKWAT <PROJECT.LST >BUILD.BAT','if errorlevel 1 goto fail',
                  'COPY /B BUILD.BAT+TAIL.BAT GO.BAT','GO.BAT',':fail','exit',''])
    (system/'RUN.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    (disk/'REUSE.LST').write_bytes(b'=LEFT\n=RIGHT\nMAIN')
    (disk/'BAD.LST').write_bytes(b'LEFT\r\nMISSING\r\n' if missing is None else b'MAIN\r\n')
    guard = (b'if not errorlevel 1 goto end\r\n' if missing is None else
             f'if errorlevel {missing+1} goto end\r\nif not errorlevel {missing} goto end\r\n'.encode())
    (disk/'TAIL.BAT').write_bytes(b'APP >APP.TXT\r\nA:AWL <BAD.LST >BAD.BIN\r\n'
                                 +guard+
                                 b'A:AWL <REUSE.LST >AGAIN.BIN\r\n:end\r\nexit\r\n')
    if '-time-limit' in prefix:
        prefix[prefix.index('-time-limit')+1]='240'
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*prefix,'-c',f'mount a "{system}"','-c',f'mount b "{disk}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:','-c','run.bat'],
                   cwd=tmp_path,env=env,capture_output=True,check=True,timeout=255)
    expected = [tool+ext for tool in rebuild for ext in ['.WAS','.BIN']]
    if libraries:
        expected += members+['LINK.LST']
    for name in expected+['BUILD.BAT','APP.BIN','APP.EXE','APP.TXT']:
        assert (disk/name).read_bytes()==(project/name).read_bytes()
    assert (disk/'AGAIN.BIN').read_bytes()==(project/'APP.BIN').read_bytes()
    assert not list(disk.glob('*.LNK')) and not (disk/'UNIT.ID').exists()
