"""E38. Compare the resident and spooled compilers with the C seed."""
import shutil
import subprocess

import pytest

from build18 import ROOT, stage
from build38 import compiler
from measure18 import invoke
from test05 import host, input_memory, js
from test_write35 import require_tools

pytestmark = pytest.mark.backend
RUN = 'export fn run(n:i32) -> i32 { return n }'
FIRST = 'import "abc" "x" fn a() -> i32\n'


def declarations(count):
    letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    return ''.join(f'import "m" "{letters[i]}" fn service{i}() -> i32\n' for i in range(count))


def largest():
    # All nine signatures, all 48 slots and all 128 DOS name bytes.
    text = declarations(32)
    for i in range(15):
        args = ','.join(f'a{j}:i32' for j in range(i%9))
        text += f'fn f{i}({args}) -> i32 {{ return 0 }}\n'
    return (text+RUN).encode()


def test_rebuild():
    text = subprocess.check_output(['node','-e',
        "process.stdout.write(require('./tools/import38').frontend())"], cwd=ROOT)
    assert stage('twc.js',text) == stage('twc.js',text,ROOT/'bootstrap/module.wasm')


def test_resident_pool(tmp_path):
    text = subprocess.check_output(['node','-e',
        "process.stdout.write(require('./tools/import38').frontend())"], cwd=ROOT)
    wasm = tmp_path/'compiler.wasm'
    wasm.write_bytes(stage('twc.js',text))
    # Change the available gap, including an output buffer below the input.
    for base,out,space in [(4096,65536,1456),(65536,2768,128),(3000,65536,360)]:
        for extra in (0,1):
            left = space+extra
            lines = []
            while left:
                size = min(130,left)
                lines.append(f'import "{"a"*(size-3)}" "{len(lines):x}" fn a{len(lines)}() -> i32\n')
                left -= size
            src = (''.join(lines)+RUN).encode()
            before = input_memory(src,base=base,out=out,cap=4096)
            code,after = host(js(wasm),len(src),before)
            assert after[base:base+len(src)]==src
            if extra:
                assert code==2**32-16 and after[out:out+4096]==before[out:out+4096]
            else:
                assert after[out:out+code]==stage('twc.js',src)
    # This is the historical E38 limit. E44 accepts both through the default CLI.
    stage('twc.js',(declarations(47)+RUN).encode(),wasm)
    p = subprocess.run(['node',ROOT/'tools/twc.js',wasm],input=(declarations(48)+RUN).encode(),capture_output=True)
    assert p.returncode==16 and not p.stdout


@pytest.mark.linux
def test_seed(tmp_path):
    if not shutil.which('cc'):
        pytest.skip('needs a C compiler')
    exe = tmp_path/'front'
    subprocess.run(['cc','-std=c99',ROOT/'seed/front.c','-o',exe], check=True)
    mixed = FIRST+'import "m" "f" fn b(x:i32) -> i32\n'+RUN.replace('return n','return b(a())')
    for data in [(ROOT/'examples/menu.tw').read_bytes(), (ROOT/'examples/tag.tw').read_bytes(),
                 mixed.encode(), largest(), (FIRST+RUN).encode()]:
        out = tmp_path/'ref.wasm'
        subprocess.run([exe,out], input=data, check=True)
        assert stage('twc.js',data) == out.read_bytes()


@pytest.mark.parametrize('prefix', [
    FIRST.replace('abc',''), FIRST.replace('abc','x'*128), FIRST.replace('abc','a\\b'),
    FIRST.replace('abc','a\nb'), FIRST.replace('abc','é'), FIRST.replace('"x"','x'),
    FIRST+'{}', FIRST+FIRST.replace('a()', 'b()'), FIRST+FIRST.replace('"x"', '"y"'),
    'fn f() -> i32 { return 0 } '+FIRST, FIRST+'fn f() -> i32 { return a(1) }',
    declarations(12)+'import "m" "G" fn again() -> i32 ',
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
    assert row['output']-row['scratch']==348
    assert dst.read_bytes()==stage('twc.js',src.read_bytes())
    for i,(prefix,valid) in enumerate([
        (FIRST.replace('abc','x'*125),True),
        (FIRST.replace('abc','x'*126),False),
        (declarations(33),False),
        (declarations(30)+'import "m" "Z" fn dup() -> i32 ',False),
    ]):
        src.write_bytes((prefix+RUN).encode())
        dest = tmp_path/f'out{i}'
        row = invoke('C',(tmp_path/'NEXT.EXE').read_bytes(),tmp_path,src,dest,
                     short=True,dos=2,application=True)
        assert row['status']==(0 if valid else 255)
        assert dest.read_bytes()==(stage('twc.js',src.read_bytes()) if valid else b'')
