"""E63. A view may be consumed as an i32 only through its length."""
from collections import Counter
import os
import shutil
import subprocess

import pytest

from build18 import ROOT, stage
from build42 import source
from build52 import build as backends
from build63 import build
from check import TRAP, ZERO, xt
from dosbox import dosbox
from speed53 import images
from test05 import host, js
from test_records62 import compile_unit, make_stores, rebuild
from test_slice51 import run64

pytestmark = pytest.mark.backend
EXAMPLE = (ROOT/'tests/fixtures/types63.tw').read_bytes()


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('types')
    backends(folder)
    for name,fn in [('stream','frontend()'),('resident','frontend(false)')]:
        src = source(fn,'types63')
        wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
        (folder/(name+'.wasm')).write_bytes(wasm)
        assert stage('types63.js',src) == wasm
    return folder


@pytest.fixture(scope='module')
def stores(tmp_path_factory):
    return make_stores(tmp_path_factory.mktemp('typed_dos'), build)


def compile_wasm(tools, src):
    wasm = stage('types63.js',src,'1')
    assert wasm == stage('twc.js',src,tools/'resident.wasm')
    return wasm


def execute(tools, tmp_path, src, cases):
    wasm = compile_wasm(tools,src)
    path = tmp_path/'typed.wasm'
    path.write_bytes(wasm)
    dos,linux = images(tools,wasm)
    data = ZERO[:65534]+b'ABCD'+ZERO[65538:]
    for n,result in cases:
        expected = result,data
        assert host(js(path)+['--unreachable'],n,data) == expected
        assert xt(dos,n,data) == expected
        assert run64(linux,n,data,limit=10000) == expected
    return wasm


def test_len(tools,tmp_path):
    wasm = execute(tools,tmp_path,EXAMPLE,[(0,0),(4,270),(65539,TRAP)])
    # The count was already in a local. The field adds no runtime work.
    assert wasm == stage('view59.js',EXAMPLE.replace(b's.len',b's'))
    assert compile_wasm(tools,EXAMPLE.replace(b'original',b'len')) == wasm


def test_replace(tools,tmp_path):
    src = b"""export fn run(n:i32) -> i32 {
        let i = 0
        let total = 0
        view s = [0,n]
        scan i,s {
            s = [65534,s.len-1]
            total += s[i]
            i = i+1
        }
        return total+s.len
    }"""
    execute(tools,tmp_path,src,[(0,0),(1,TRAP),(2,66),(3,TRAP)])


def test_length_in_pair_and_call(tools,tmp_path):
    src = b"""fn twice(x:i32) -> i32 { return x+x }
    export fn run(n:i32) -> i32 {
        view a = [0,n]
        view b = [a.len,twice(a.len)]
        return b.len
    }"""
    execute(tools,tmp_path,src,[(0,0),(43690,87380),(43691,TRAP)])


def test_bare_return(tools):
    bad = b'export fn run(n:i32) -> i32 { view s = [0,n] return s }'
    p = subprocess.run(['node',ROOT/'tools/types63.js','1'],input=bad,capture_output=True)
    assert p.returncode and b'E63 error 24' in p.stderr and not p.stdout


def invalid(body):
    return (b'fn f(x:i32) -> i32 { return x }\n'
            b'export fn run(n:i32) -> i32 { let i = 0 view s = [0,n] '+
            body+b' return i }')


BAD = [b'i = s', b'i = s+1', b'i = f(s)', b'store8(0,s)', b'if s { i = 1 }',
       b'i = n.len', b'i = s.base', b'i = s.length', b'i = s.lenX', b's.len = 1',
       b's = n', b'i = [0,n]', b'view v = n', b'view v:i32 = [0,n]',
       b'view v = [s,n]', b's = [0,s]', b'let v = s', b's += s[i]',
       b'scan s,s { i = 1 }', b'scan i,n { i = 1 }', b'i += s[s]', b'i += n[i]']


@pytest.mark.parametrize('body', BAD)
def test_reject(tools,body):
    p = subprocess.run(['node',ROOT/'tools/twc.js',tools/'resident.wasm'],
                       input=invalid(body),capture_output=True)
    assert p.returncode == 24 and not p.stdout, p.stderr


@pytest.mark.binutils
def test_rebuild(stores,tmp_path):
    stats = rebuild(stores,tmp_path)
    assert stats['resident']['total'] == 16000
    assert stats['disk']['total'] == 14720


@pytest.mark.binutils
def test_dos_types(stores,tmp_path):
    expected = stage('types63.js',EXAMPLE)
    src = tmp_path/'INPUT.TW'
    for name,store in stores.items():
        for i,data in enumerate([EXAMPLE,*(invalid(body) for body in BAD)]):
            out = tmp_path/f'{name}{i}.was'
            src.write_bytes(data)
            r = compile_unit(store,src,out,Counter(),short=i==0)
            assert r['status'] == (24 if i else 0), data
            assert out.read_bytes() == (b'' if i else expected)


@pytest.mark.dos
@pytest.mark.binutils
def test_dosbox(stores,tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    for name in ('AWC.EXE','AWC.BIN'):
        shutil.copyfile(stores['disk'][0]/name,tmp_path/name)
    (tmp_path/'LEN.TW').write_bytes(EXAMPLE)
    (tmp_path/'BAD.TW').write_bytes(invalid(b'i = s'))
    (tmp_path/'TEST.BAT').write_bytes(
        b'@echo off\r\nawc <bad.tw >bad.was\r\nif errorlevel 25 goto done\r\n'
        b'if not errorlevel 24 goto done\r\nawc <len.tw >len.was\r\n:done\r\n')
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(),'-c',f'mount c "{tmp_path}"','-c','c:','-c','cycles max',
                    '-c','ver set 2 00','-c','call test.bat','-c','exit'],
                   cwd=tmp_path,env=env,capture_output=True,check=True,timeout=110)
    assert not (tmp_path/'BAD.WAS').read_bytes()
    assert (tmp_path/'LEN.WAS').read_bytes() == stage('types63.js',EXAMPLE)
