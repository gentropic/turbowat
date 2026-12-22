"""E38. Compare the resident and spooled compilers with the C seed."""
import shutil
import subprocess

import pytest

from build18 import ROOT, stage
from build38 import compiler
from measure18 import invoke
from test_write35 import require_tools

pytestmark = pytest.mark.backend
RUN = 'export fn run(n:i32) -> i32 { return n }'
FIRST = 'import "abc" "x" fn a() -> i32\n'


def largest():
    # All nine signatures, all 48 slots and all 128 name bytes.
    text = ''
    for i in range(2):
        text += f'import "{"x"*31}" "{"y"*30}{i}" fn service{i}() -> i32\n'
    for i in range(45):
        args = ','.join(f'a{j}:i32' for j in range(i%9))
        text += f'fn f{i}({args}) -> i32 {{ return 0 }}\n'
    return (text+RUN).encode()


def test_rebuild():
    text = subprocess.check_output(['node','-e',
        "process.stdout.write(require('./tools/import38').frontend())"], cwd=ROOT)
    assert stage('twc.js',text) == stage('twc.js',text,ROOT/'bootstrap/module.wasm')


@pytest.mark.linux
def test_seed(tmp_path):
    if not shutil.which('cc'):
        pytest.skip('needs a C compiler')
    exe = tmp_path/'front'
    subprocess.run(['cc','-std=c99',ROOT/'seed/front.c','-o',exe], check=True)
    mixed = FIRST+'import "m" "f" fn b(x:i32) -> i32\n'+RUN.replace('return n','return b(a())')
    for data in [(ROOT/'examples/menu.tw').read_bytes(), mixed.encode(), largest(), (FIRST+RUN).encode()]:
        out = tmp_path/'ref.wasm'
        subprocess.run([exe,out], input=data, check=True)
        assert stage('twc.js',data) == out.read_bytes()


@pytest.mark.parametrize('prefix', [
    FIRST.replace('abc',''), FIRST.replace('abc','x'*32), FIRST.replace('abc','a\\b'),
    FIRST.replace('abc','a\nb'), FIRST.replace('abc','é'), FIRST.replace('"x"','x'),
    FIRST+'{}', FIRST+FIRST.replace('a()', 'b()'), FIRST+FIRST.replace('"x"', '"y"'),
    'fn f() -> i32 { return 0 } '+FIRST, FIRST+'fn f() -> i32 { return a(1) }',
    FIRST+'import "m" "b" fn b() -> i32 import "m" "c" fn c() -> i32 ',
])
def test_invalid(prefix):
    p = subprocess.run(['node',ROOT/'tools/twc.js'], input=(prefix+RUN).encode(), capture_output=True)
    assert p.returncode and p.stderr.startswith(b'Compiler error') and not p.stdout


@pytest.mark.binutils
def test_full_prefix(tmp_path):
    require_tools()
    compiler(tmp_path)
    src, dst = tmp_path/'test.tw', tmp_path/'test.was'
    src.write_bytes(largest())
    row = invoke('C', (tmp_path/'NEXT.EXE').read_bytes(), tmp_path, src, dst,
                 short=True, dos=2, application=True)
    assert row['status']==0 and row['total']==23408 and row['data']==3072
    assert row['output']-row['scratch']==318
    assert dst.read_bytes()==stage('twc.js',src.read_bytes())
