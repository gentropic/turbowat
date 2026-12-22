"""E45. Cross ULEB boundaries in both the resident and DOS frontends."""
import os
from pathlib import Path
import string
import subprocess

import pytest

from build18 import ROOT, stage
from build45 import build, units
from test_files42 import run, dos_project
from test_pack64 import linux
from test_packed44 import check_old_project, compile_dos, linux_project, names
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('indices45')
    build(folder)
    return folder


def validate(wasm,tmp_path):
    validator = Path(os.environ.get('WAT2WASM','wat2wasm')).with_name('wasm-validate')
    # Windows WABT can treat stdin as text and truncate at byte 0x1a.
    path = tmp_path/'check.wasm'
    path.write_bytes(wasm)
    subprocess.run([str(validator),path],timeout=10,check=True)


@pytest.mark.parametrize('count',[126,127,128,129,130])
def test_vectors(project,count,tmp_path):
    src = b'\n'.join(units()['LEFT'].splitlines()[:count])
    data = stage('twc.js',src)
    validate(data,tmp_path)
    if count==126:
        old = subprocess.check_output(['node','-e',
            "process.stdout.write(require('./tools/packed44').frontend())"],cwd=ROOT)
        compiler = project/'previous.wasm'
        compiler.write_bytes(stage('twc.js',old,ROOT/'bootstrap/module.wasm'))
        assert data==stage('twc.js',src,compiler)
    if count==130:
        assert b'\x10\x7f\x10\x80\x01' in data
        assert data==(project/'LEFT.WAS').read_bytes()
        result = subprocess.check_output(['node','-e',"""
const m = new WebAssembly.Module(require('fs').readFileSync(0));
const x = new WebAssembly.Instance(m).exports;
console.log(x.f127(1), x.f128(1), x.advance(1));
"""],input=data)
        assert result.strip()==b'128 129 256'


def high(count):
    defs = ''.join(f'fn f{i}(x:i32) -> i32 {{ return x+{i} }}\n' for i in range(count-1))
    return (defs+f'export fn run(x:i32) -> i32 {{ return f{count-2}(load8(0)+load32(4)) }}').encode()


@pytest.mark.parametrize('count',[253,254])
def test_ceiling(project,tmp_path,count):
    src = high(count)
    if count==253:
        data = stage('twc.js',src)
        validate(data,tmp_path)
        assert b'\x10\xfb\x01' in data and b'run\x00\xfc\x01' in data
        (tmp_path/'TOP.WAS').write_bytes(data)
        assert run(project,tmp_path,b'TOP',1).returncode==0
    else:
        p = subprocess.run(['node',ROOT/'tools/twc.js'],input=src,capture_output=True)
        assert p.returncode==16 and not p.stdout
    compile_dos(project,tmp_path,src,16 if count>253 else 0)


def test_import_count(project,tmp_path):
    # 128 distinct pairs at four bytes each fill the DOS string budget.
    imports = []
    for group in 'ABC':
        lib = []
        for field in string.ascii_letters:
            i = len(imports)
            if i==128:
                break
            lib.append(f'export fn {field}(arg:i32) -> i32 {{ return arg }}')
            # Four one-letter aliases bring total storage to exactly 1552.
            local = 'ABCD'[i] if i<4 else f'm{i}'
            imports.append(f'import "{group}" "{field}" fn {local}(x:i32) -> i32')
        (tmp_path/(group+'.WAS')).write_bytes(stage('twc.js','\n'.join(lib).encode()))
    # Fill all remaining slots. The prefix will reuse consumed arity bytes.
    defs = [f'fn g{i}() -> i32 {{ return {i} }}' for i in range(124)]
    src = '\n'.join(imports+defs+['export fn run(x:i32) -> i32 { return m127(g123()) }']).encode()
    data = stage('twc.js',src)
    validate(data,tmp_path)
    (tmp_path/'MAIN.WAS').write_bytes(data)
    assert run(project,tmp_path,b'A\nB\nC\nMAIN',1).returncode==0
    compile_dos(project,tmp_path,src)


@pytest.mark.parametrize('size',[1552,1553])
def test_pool(project,tmp_path,size):
    compile_dos(project,tmp_path,names(size),16 if size>1552 else 0)


def test_bad_indices(project,tmp_path):
    data = (project/'LEFT.WAS').read_bytes()
    for old,new in [(b'\x10\x80\x01',b'\x10\x81\x01'),
                    (b'advance\x00\x81\x01',b'advance\x00\x82\x01'),
                    (b'\x10\x80\x01',b'\x10\x80\x80')]:
        assert data.count(old)==1
        (tmp_path/'BAD.WAS').write_bytes(data.replace(old,new))
        p = run(project,tmp_path,b'BAD',1)
        assert p.returncode in (2,4,5) and not p.stdout


def test_legacy(project,tmp_path):
    check_old_project(project,tmp_path)


@pytest.mark.dos
def test_dos(project,tmp_path):
    dos_project(project,tmp_path,missing=21)


@linux
@pytest.mark.linux
def test_linux(project,tmp_path):
    linux_project(project,tmp_path,units())
