"""E43. Named imports and exports on both native targets."""
import shutil
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build41 import demo_units, linker
from build43 import build
from measure18 import invoke
from test_files42 import dos_project, run
from test_pack64 import execute, linux
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('exports43')
    build(folder)
    return folder


def library(n):
    src = ''
    for i in range(n):
        args = ','.join(f'x{j}:i32' for j in range(i%9))
        src += f'export fn f{i:030}({args}) -> i32 {{ return {i} }}\n'
    return src.encode()


def test_limits(project,tmp_path):
    for name in ['AWC','AWL']:
        exe = (project/(name+'.EXE')).read_bytes()
        assert len(exe)-32+256+16*struct.unpack_from('<H',exe,10)[0]<=23408
    src,dst = tmp_path/'long.tw',tmp_path/'long.was'
    src.write_bytes(library(48))
    row = invoke('C',(project/'NEXT.EXE').read_bytes(),project,src,dst,
                 short=True,dos=2,application=True)
    assert row['status']==0 and row['output']-row['scratch']>1700
    assert dst.read_bytes()==stage('twc.js',src.read_bytes())
    (tmp_path/'A.WAS').write_bytes(dst.read_bytes())
    assert run(project,tmp_path,b'A').returncode==25
    assert run(project,tmp_path,b'A\nA').returncode==18
    (tmp_path/'B.WAS').write_bytes(dst.read_bytes())
    assert run(project,tmp_path,b'A\nB').returncode==17


@pytest.mark.parametrize('width',[1,31,256])
def test_named(project,width):
    p = run(project,project,b'=LEFT\nRIGHT\nMAIN',width)
    assert p.returncode==0 and p.stdout==(project/'APP.BIN').read_bytes()


def test_legacy(project,tmp_path):
    plan,units = demo_units()
    stream = bytearray()
    for name,src in units.items():
        wasm = stage('twc.js',src)
        (tmp_path/(name+'.WAS')).write_bytes(wasm)
        stream.extend(name.encode()+b'\n'+wasm)
    ref = tmp_path/'old.wasm'
    ref.write_bytes(stage('twc.js',linker(),ROOT/'bootstrap/module.wasm'))
    assert run(project,tmp_path,plan).stdout==stage('emit86.js',stream,ref)


def test_errors(project,tmp_path):
    left = (project/'LEFT.WAS').read_bytes()
    (tmp_path/'LEFT.WAS').write_bytes(left)
    for unit,member,args,code in [
            ('LOST','square','x:i32',21),('LEFT','hidden','',22),
            ('LEFT','Square','x:i32',22),('LEFT','add','x:i32',24)]:
        src = f'import "{unit}" "{member}" fn f({args}) -> i32\nexport fn run(x:i32) -> i32 {{ return x }}'
        (tmp_path/'MAIN.WAS').write_bytes(stage('twc.js',src.encode()))
        p = run(project,tmp_path,b'LEFT\nMAIN')
        assert p.returncode==code and not p.stdout
    (tmp_path/'BAD.WAS').write_bytes(left.replace(b'one',b'add'))
    assert run(project,tmp_path,b'BAD').returncode==23
    for src in [b'export fn memory() -> i32 { return 0 }',b'fn run() -> i32 { return 1 }',
                b'export fn a() -> i32 { return 1 } export fn a() -> i32 { return 2 }']:
        p = subprocess.run(['node',ROOT/'tools/twc.js'],input=src,capture_output=True)
        assert p.returncode and not p.stdout


@pytest.mark.dos
def test_dos(project,tmp_path):
    dos_project(project,tmp_path,missing=21)


@linux
@pytest.mark.linux
def test_linux(project,tmp_path):
    tools = project/'linux'
    for name in ['LEFT','RIGHT','MAIN']:
        wasm = execute(tools/'awc64',(project/(name+'.TW')).read_bytes())
        assert wasm==(project/(name+'.WAS')).read_bytes()
        (tmp_path/(name+'.WAS')).write_bytes(wasm)
    for plan,status in [(b'MAIN',21),(b'LEFT',25),(b'LEFT\nRIGHT\nMAIN',0)]:
        p = subprocess.run([tools/'awl64'],cwd=tmp_path,input=plan,capture_output=True,timeout=10)
        assert p.returncode==status and (not status or not p.stdout)
    app = tmp_path/'demo'
    app.write_bytes(execute(tools/'awp64',p.stdout))
    app.chmod(0o755)
    assert execute(app,b'')==b'A'
    for stem in ['awc64','awl64']:
        assert execute(tools/'awc64',(tools/(stem+'.tw')).read_bytes())==(tools/(stem+'.wasm')).read_bytes()


@linux
@pytest.mark.linux
def test_arities(project,tmp_path):
    tools = project/'linux'
    imports,calls = [],[]
    for i in range(9):
        args = ','.join(f'x{j}:i32' for j in range(i))
        imports.append(f'import "LIB" "f{i:030}" fn a{i}({args}) -> i32')
        calls.append(f'a{i}('+','.join(['0']*i)+')')
    imports.append('import "platform" "write" fn write(x:i32,n:i32) -> i32')
    src = '\n'.join(imports)+'\nexport fn run(x:i32) -> i32 { store8(0,'+'+'.join(calls)+') return write(0,1)!=1 }'
    (tmp_path/'LIB.WAS').write_bytes(execute(tools/'awc64',library(9)))
    (tmp_path/'TEST.WAS').write_bytes(execute(tools/'awc64',src.encode()))
    raw = subprocess.check_output([tools/'awl64'],input=b'LIB\nTEST',cwd=tmp_path,timeout=10)
    app = tmp_path/'demo'
    app.write_bytes(execute(tools/'awp64',raw))
    app.chmod(0o755)
    assert execute(app,b'')==bytes([sum(range(9))])


@pytest.mark.linux
def test_seed(tmp_path):
    if not shutil.which('cc'):
        pytest.skip('requires cc')
    exe = tmp_path/'front'
    subprocess.run(['cc','-std=c99',ROOT/'seed/front.c','-o',exe],check=True)
    src = library(9)+b'export fn run(x:i32) -> i32 { return f000000000000000000000000000000()+x }'
    out = tmp_path/'ref.wasm'
    subprocess.run([exe,out],input=src,check=True)
    assert stage('twc.js',src)==out.read_bytes()
