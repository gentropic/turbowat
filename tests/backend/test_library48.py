"""Select precompiled members by following Wasm imports."""
import json
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build41 import demo_units
from build48 import build
from test_files42 import dos_project
from test_pack64 import linux
from test_segments47 import execute, link, pack
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('library48')
    build(folder)
    return folder


def select(project,folder,plan,width=256):
    return subprocess.run(['node',ROOT/'tests/backend/files42.js',project/'AWS.WAS',str(width)],
                          input=plan,cwd=folder,capture_output=True,timeout=15)


@pytest.mark.parametrize('width',[1,31,256])
def test_selection(project,width):
    # Earlier entries are compilation inputs, including optional members.
    p = select(project,project,b'=UNUSED\n=MAIN',width)
    assert p.returncode==0 and p.stdout==b'LEFT\r\nRIGHT\r\nMAIN\r\n'
    assert json.loads(p.stderr)['opened']==['MAIN.WAS','RIGHT.WAS','LEFT.WAS','RIGHT.WAS','MAIN.WAS']
    assert link(project,project,p.stdout).stdout==(project/'APP.BIN').read_bytes()


def test_size(project):
    exe = (project/'AWS.EXE').read_bytes()
    assert len(exe)-32+256+16*struct.unpack_from('<H',exe,10)[0]<=23408
    plan = (project/'LINK.LST').read_bytes()
    full = link(project,project,b'UNUSED\n'+plan)
    assert full.returncode==0
    large = pack(project,full.stdout)
    small = (project/'APP.EXE').read_bytes()
    assert large.returncode==0 and len(large.stdout)>len(small)
    assert execute(large.stdout,0x800)==execute(small,0x800)==([0],b'A')


def test_legacy(project,tmp_path):
    plan,units = demo_units()
    for name,src in units.items():
        (tmp_path/(name+'.WAS')).write_bytes(stage('twc.js',src))
    assert select(project,tmp_path,b'MAIN').stdout==plan


def test_diamond(project,tmp_path):
    for name in ['LEFT','RIGHT']:
        (tmp_path/(name+'.WAS')).write_bytes((project/(name+'.WAS')).read_bytes())
    (tmp_path/'MAIN.WAS').write_bytes(stage('twc.js',(ROOT/'examples/exports/main.tw').read_bytes()))
    assert select(project,tmp_path,b'MAIN').stdout==(project/'LINK.LST').read_bytes()


def test_errors(project,tmp_path):
    main = (project/'MAIN.WAS').read_bytes()
    path = tmp_path/'MAIN.WAS'
    for data,code in [(main,20),(main[:6],15),(main.replace(b'RIGHT',b'../XX'),19),
                      (main.replace(b'RIGHT',b'MAINX'),29)]:
        path.write_bytes(data)
        (tmp_path/'MAINX.WAS').write_bytes(data)
        p = select(project,tmp_path,b'MAIN',1)
        assert p.returncode==code and not p.stdout
    for plan in [b'',b'=',b'CON',b'COM1',b'XX\rY',b'../LEFT',b'A'*9]:
        p = select(project,tmp_path,plan)
        assert p.returncode==19 and not p.stdout and not json.loads(p.stderr)['opened']


def chain(tmp_path):
    # Use identical four-byte stems so the encoded section lengths stay valid.
    child = stage('twc.js',b'import "N000" "run" fn f(x:i32) -> i32\n'
                          b'export fn run(x:i32) -> i32 { return f(x) }')
    leaf = stage('twc.js',b'export fn run(x:i32) -> i32 { return x }')
    names = [f'N{i:03}'.encode() for i in range(162)]
    for i,name in enumerate(names):
        path = tmp_path/(name.decode()+'.WAS')
        path.write_bytes(child.replace(b'N000',names[i-1]) if i else leaf)
    return names


def test_depth(project,tmp_path):
    names = chain(tmp_path)
    p = select(project,tmp_path,names[160])
    assert p.returncode==0 and p.stdout.splitlines()==names[:161]
    p = select(project,tmp_path,names[161])
    assert p.returncode==30 and not p.stdout


@linux
@pytest.mark.linux
def test_linux(project,tmp_path):
    tools = project/'linux'

    def run(name,data):
        return subprocess.check_output([tools/name],cwd=project,input=data,timeout=15)

    assert run('awc64',(tools/'aws64.tw').read_bytes())==(tools/'aws64.wasm').read_bytes()
    plan = run('aws64',b'MAIN')
    assert plan==(project/'LINK.LST').read_bytes()
    app = tmp_path/'app'
    app.write_bytes(run('awp64',run('awl64',plan)))
    assert app.stat().st_size<len(run('awp64',run('awl64',b'UNUSED\n'+plan)))
    app.chmod(0o755)
    assert subprocess.check_output([app],timeout=10)==b'A'
    names = chain(tmp_path)
    selected = subprocess.check_output([tools/'aws64'],cwd=tmp_path,input=names[-1],timeout=15)
    assert selected.splitlines()==names
    raw = subprocess.check_output([tools/'awl64'],cwd=tmp_path,input=selected,timeout=15)
    app.write_bytes(run('awp64',raw))
    assert subprocess.check_output([app],timeout=10)==b''


@pytest.mark.dos
def test_dos(project,tmp_path):
    dos_project(project,tmp_path,missing=21,libraries=True)
