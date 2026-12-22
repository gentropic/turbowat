"""E46. Check streaming offsets, ELF layout and compatibility."""
import json
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build42 import source, linux_image
from build46 import build, units
from test05 import host, input_memory, js
from test_pack64 import execute, linux
from test_write35 import require_tools
from verify46 import verify

pytestmark = [pytest.mark.backend,pytest.mark.binutils]
LIMIT = 0x7fb00000
PLAN = b'LEFT\nRIGHT\nMAIN\n'


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('large46')
    build(folder)
    return folder


def link(project,cwd,plan=PLAN,cap=LIMIT,width=256,fault='',old=False):
    wasm = project/('old.wasm' if old else 'linux/awl64.wasm')
    return subprocess.run(['node',ROOT/'tests/backend/large46.js',wasm,str(cap),str(width),fault],
                          cwd=cwd,input=plan,capture_output=True,timeout=15)


def prefix(project,n):
    memory = input_memory(b'')
    status,data = host(js(project/'linux/awp64.wasm'),n,memory)
    if status!=552:
        assert data==memory
        return status,b''
    assert data[:65536]==memory[:65536] and data[65536+552:]==memory[65536+552:]
    return status,data[65536:65536+552]


def test_stream(project):
    p = link(project,project,width=1)
    assert p.returncode==0 and len(p.stdout)>131072
    log = json.loads(p.stderr)
    assert log['blocks'].count(65536)>=2 and sum(log['blocks'])==len(p.stdout)
    assert log['patches'][-1]==6 and any(i>65535 for i in log['patches'])
    assert 10+struct.unpack_from('<i',p.stdout,6)[0]>131072
    assert link(project,project,cap=len(p.stdout)).stdout==p.stdout
    for cap,fail,status in [(len(p.stdout)-1,'',12),(LIMIT+1,'',1),
                            (LIMIT,'append',26),(LIMIT,'patch',26)]:
        result = link(project,project,cap=cap,fault=fail)
        assert result.returncode==status and not result.stdout
    late = link(project,project,plan=PLAN+b'MISSING\n')
    assert late.returncode==20 and not late.stdout and json.loads(late.stderr)['blocks']


def test_split_patch(project,tmp_path):
    # The displacement starts at 37 + 3636*18 + 6*8 = 65533.
    src = (b'export fn run(x:i32) -> i32 {\n'+b'x=x+1\n'*3636+b'x=x\n'*6+
           b'if x { x=x+1 } return x }')
    (tmp_path/'S.WAS').write_bytes(stage('twc.js',src))
    p = link(project,tmp_path,b'S')
    assert p.returncode==0 and json.loads(p.stderr)['patches']==[65533,6]
    assert struct.unpack_from('<i',p.stdout,65533)[0]==18


def test_legacy(project,tmp_path):
    for name,src in units(5).items():
        (tmp_path/(name+'.WAS')).write_bytes(stage('twc.js',src))
    seed = ROOT/'bootstrap/module.wasm'
    (project/'old.wasm').write_bytes(stage('twc.js',source('linker(true)','indices45'),seed))
    ref = link(project,tmp_path,cap=65536,old=True)
    cur = link(project,tmp_path)
    assert ref.returncode==cur.returncode==0 and ref.stdout==cur.stdout
    old = source('packager(true)','build37')
    wasm = tmp_path/'pack.wasm'
    wasm.write_bytes(stage('twc.js',old,seed))
    size,data = host(js(wasm),len(ref.stdout),input_memory(ref.stdout))
    assert data[65536:65536+size]==prefix(project,len(cur.stdout))[1]+cur.stdout


@pytest.mark.parametrize('n',[1,65535,65536,65537,131072-552,131073-552,LIMIT])
def test_elf(project,n):
    status,data = prefix(project,n)
    size = 552+n
    ram = max(0x420000,0x400000+((size+4095)&-4096))
    assert status==552 and data[274]==0xbe and struct.unpack_from('<I',data,275)[0]==ram
    assert list(struct.iter_unpack('<IIQQQQQQ',data[64:232]))==[
        (1,5,0,0x400000,0x400000,size,size,4096),
        (1,6,0,ram,ram,0,131072,4096),
        (0x6474e551,6,0,0,0,0,0,16)]


def test_invalid_size(project):
    assert prefix(project,0)[0]==2**32-1
    assert prefix(project,LIMIT+1)[0]==2**32-2


@linux
@pytest.mark.linux
def test_native(project):
    verify(project)
    tools = project/'linux'
    for name in ['awl64','awp64']:
        raw = execute(tools/'filters/twe64',(tools/(name+'.wasm')).read_bytes())
        assert linux_image(tools,raw,large=True,objects=name=='awl64')==(tools/name).read_bytes()
