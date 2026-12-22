"""Capacity boundaries and byte identity across E44 hosts."""
import struct
import subprocess

import pytest

from build18 import ROOT, stage
from build41 import chain, large_units, linker
from build44 import build, units
from measure18 import invoke
from test05 import host, input_memory, js
from test_files42 import run, dos_project
from test_pack64 import execute, linux
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('packed44')
    build(folder)
    return folder


def names(size):
    # Exactly size bytes with length prefixes. Every name is public.
    count = (size+31)//32
    lines = []
    for i in range(count):
        width = size//count + (i<size%count)
        name = ('f'+str(i)).ljust(width-1,'x')
        lines.append(f'export fn {name}() -> i32 {{ return {i} }}')
    return '\n'.join(lines).encode()


def compile_dos(project,tmp_path,src,status=0):
    tw = tmp_path/'SRC.TW'
    tw.write_bytes(src)
    dst = tmp_path/'OUT.WAS'
    row = invoke('C',(project/'NEXT.EXE').read_bytes(),project,tw,dst,
                 short=True,dos=2,application=True)
    assert row['total']==23408 and row['data']==3072 and row['status']==status
    assert dst.read_bytes()==(stage('twc.js',src) if status==0 else b'')


@pytest.mark.parametrize('size',[1680,1681])
def test_dos_boundary(project,tmp_path,size):
    compile_dos(project,tmp_path,names(size),16 if size>1680 else 0)


@pytest.mark.parametrize('base,out',[(2864,65536),(4096,65536),(65536,5184)])
def test_host_boundary(project,base,out):
    limit = min(base,out)
    for extra in [0,1]:
        src = names(limit-1184+extra)
        before = input_memory(src,base=base,out=out,cap=8192)
        compiler = js(project/'linux/awc64.wasm')
        code,after = host(compiler,len(src),before)
        assert after[base:base+len(src)]==src
        if extra:
            # Previous bodies already occupy the output buffer. A rejected
            # name must neither emit a new body nor touch the remaining bytes.
            end = struct.unpack_from('<I',after,20)[0]
            assert code==2**32-16 and out<end<out+8192
            assert after[end:out+8192]==before[end:out+8192]
            assert after[out:out+4]!=b'\0asm'
            assert struct.unpack_from('<I',after,924)[0]==len(src.splitlines())-1
        else:
            assert struct.unpack_from('<I',after,1156)[0]==limit
            ref,mem = host(compiler,len(src),input_memory(src,base=8192))
            assert 0<code==ref<8192 and after[out:out+code]==mem[65536:65536+ref]


def test_chain(project,tmp_path):
    src = units()['LEFT']
    mem = input_memory(src)
    n,data = host(js(project/'linux/awc64.wasm'),len(src),mem)
    assert data[65536:65536+n]==(project/'LEFT.WAS').read_bytes()
    used = sum(len(f'add{i}')+1 for i in range(125))+8
    assert struct.unpack_from('<I',data,1156)[0]==1184+used
    p = run(project,project,b'LEFT\nRIGHT\nMAIN',1)
    assert p.returncode==0 and p.stdout==(project/'APP.BIN').read_bytes()
    compile_dos(project,tmp_path,chain(127,1),16)


def test_many_imports(project,tmp_path):
    # Exercise byte 127 of the export count, 125 imports and the
    # distinction between call markers and the load8/load32 builtins.
    lib = ''.join(f'export fn a{i}(x:i32) -> i32 {{ return x }}\n' for i in range(126))
    main = ''.join(f'import "A" "a{i}" fn b{i}(x:i32) -> i32\n' for i in range(125))
    main += 'export fn run(x:i32) -> i32 { return b124(load8(0)+load32(4)) }'
    for stem,src in [('A',lib),('B',main)]:
        (tmp_path/(stem+'.WAS')).write_bytes(stage('twc.js',src.encode()))
    assert run(project,tmp_path,b'A\nB').returncode==0


@pytest.mark.parametrize('extra',[0,1])
def test_import_limit(project,tmp_path,extra):
    def pair(ch,n):
        return f'import "{ch*127}" "{ch*n}" fn {ch}() -> i32\n'
    src = pair('a',127)+pair('b',123+extra)+'import "c" "c" fn c() -> i32\n'
    compile_dos(project,tmp_path,(src+'export fn run(x:i32) -> i32 { return a()+b() }').encode(),16 if extra else 0)


def test_old_project(project,tmp_path):
    check_old_project(project,tmp_path)


def check_old_project(project,tmp_path):
    plan,stream = bytearray(),bytearray()
    for name,data in large_units():
        (tmp_path/(name+'.WAS')).write_bytes(data)
        plan.extend(name.encode()+b'\n')
        stream.extend(name.encode()+b'\n'+data)
    p = run(project,tmp_path,plan)
    ref = tmp_path/'old.wasm'
    ref.write_bytes(stage('twc.js',linker(),ROOT/'bootstrap/module.wasm'))
    assert p.returncode==0 and len(p.stdout)==32482
    assert p.stdout==stage('emit86.js',stream,ref)


@pytest.mark.dos
def test_dos(project,tmp_path):
    dos_project(project,tmp_path,missing=21)


@linux
@pytest.mark.linux
def test_linux(project,tmp_path):
    linux_project(project,tmp_path,units())


def linux_project(project,tmp_path,sources):
    tools = project/'linux'
    for name,src in sources.items():
        wasm = execute(tools/'awc64',src)
        assert wasm==(project/(name+'.WAS')).read_bytes()
        (tmp_path/(name+'.WAS')).write_bytes(wasm)
    raw = subprocess.check_output([tools/'awl64'],cwd=tmp_path,input=b'LEFT\nRIGHT\nMAIN',timeout=10)
    app = tmp_path/'app'
    app.write_bytes(execute(tools/'awp64',raw))
    app.chmod(0o755)
    assert execute(app,b'')==b'A'
    for name in ['awc64','awl64']:
        assert execute(tools/'awc64',(tools/(name+'.tw')).read_bytes())==(tools/(name+'.wasm')).read_bytes()
