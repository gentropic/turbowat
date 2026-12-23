"""E54. Exercise the streaming compiler and its output independently."""
import os
import shutil
import subprocess

import pytest

from build18 import ROOT, loader, stage
from build52 import build
from check import MASK, TRAP, xt
from dosbox import dosbox
from measure18 import invoke
from speed53 import CAPACITY, DATA, MEMORY, images, kernel
from test05 import host, js
from test_slice51 import run64
from test_write35 import require_tools

pytestmark = pytest.mark.backend
SUM = (ROOT/'tests/fixtures/sum54.tw').read_bytes()
READ = b'total += s[i]'
GUARD = bytes.fromhex('49 0440 05 00 0b')


def compile54(src, mode='loop', block=64):
    return stage('slice54.js', src, mode, str(block))


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('emit54')
    build(folder)
    return folder


@pytest.mark.parametrize('reuse', [False, True])
def test_loop(tools, tmp_path, reuse):
    mode = 'loop' if reuse else 'per-read'
    wasm = compile54(SUM, mode)
    # E54 declares a fourth local for the view count copied from parameter 0.
    # Compare all instructions from the loop header through the final end.
    header = bytes.fromhex('0240 0340')
    ref = kernel(reuse)
    assert wasm[wasm.index(header):] == ref[ref.index(header):].replace(b'\x20\x00', b'\x20\x03')
    assert compile54(SUM, mode, 1) == wasm
    module = tmp_path/'sum.wasm'
    module.write_bytes(wasm)
    dos, linux = images(tools, wasm)
    print(mode, len(wasm), len(dos), len(linux))
    for n in (0, 1, 2, 3, 4, 1024, CAPACITY, CAPACITY+1, MASK):
        expected = (sum(DATA[:n]) if n <= CAPACITY else TRAP, MEMORY)
        assert host(js(module)+['--unreachable'], n, MEMORY) == expected
        assert xt(dos, n, MEMORY) == expected
        assert run64(linux, n, MEMORY, limit=12000000) == expected


@pytest.mark.parametrize('body', [
    b'i = s total += s[i]',
    b's = 0 total += s[i]',
    b'if n { i = s } total += s[i]',
    b'if n { total = 1 } else { i = s } total += s[i]',
    b'while i < 1 { i = s } total += s[i]',
    b'scan i,s { i = s } total += s[i]',
    b'total += s[n]',
    b'total = f(n) total += s[i]',
    b'i += s[i] total += s[i]',
])
def test_fallback(body):
    src = SUM.replace(READ, body)
    if b'f(n)' in body:
        src = b'fn f(x:i32) -> i32 { return x }\n' + src
    wasm = compile54(src, block=1)
    # A replacement count also requires a capacity check. Look specifically
    # for the final access guard rather than counting all kinds of checks.
    index = 0 if body.endswith(b's[n]') else 1
    assert bytes([32,index,32,3]) + GUARD in wasm


@pytest.mark.parametrize('body', [
    b's = 0 total += s[i]',
    b's = -1 i = s',  # replacing the view traps even without a read
    b'if n { i = s } total += s[i]',
    b'i = -1 total += s[i]',
    b'scan i,s { i = s } total += s[i]',
])
def test_stale_fact(body, tools, tmp_path):
    src = SUM.replace(READ, body)
    wasm = compile54(src)
    module = tmp_path/'invalidated.wasm'
    module.write_bytes(wasm)
    dos, linux = images(tools, wasm)
    expected = TRAP, MEMORY
    assert host(js(module)+['--unreachable'], 2, MEMORY) == expected
    assert xt(dos, 2, MEMORY) == expected
    assert run64(linux, 2, MEMORY) == expected


def test_effects(tools, tmp_path):
    src = SUM.replace(READ, b'total += s[i] store32(16,total) i = i+1 total += s[i]')
    module = tmp_path/'effects.wasm'
    wasm = compile54(src)
    module.write_bytes(wasm)
    dos, linux = images(tools, wasm)
    # n=3. Read indices 0,1,2. Publish 0 then 3. Index 3 must trap.
    after = MEMORY[:16] + b'\x03\x00\x00\x00' + MEMORY[20:]
    expected = TRAP, after
    assert host(js(module)+['--unreachable'], 3, MEMORY) == expected
    assert xt(dos, 3, MEMORY) == expected
    assert run64(linux, 3, MEMORY) == expected


def test_identity_and_depth():
    src = SUM.replace(b'view s', b'view t = n view s').replace(READ, b'total += t[i]')
    assert compile54(src).count(GUARD) == 3
    deep = SUM.replace(READ, b'scan i,s { '*30 + READ + b' }'*30 + READ)
    assert compile54(deep, block=1).count(GUARD) == 2
    straight = SUM.replace(READ, (b'total = total+1 '+READ+b' ')*256)
    assert compile54(straight, block=1).count(GUARD) == 1


@pytest.mark.parametrize('src', [
    SUM.replace(b'view s', b'let s'), SUM.replace(b'let total', b'const total'),
    SUM.replace(READ, b'total += s[j]'), SUM.replace(READ, b'total += s[i+1]'),
    SUM.replace(READ, b'total += s[i'), SUM.replace(b'scan i,s', b'scan i s'),
    SUM.replace(READ, b'scan i,s { '*31 + READ + b' }'*31),
])
def test_rejected(src):
    p = subprocess.run(['node', ROOT/'tools/slice54.js'], input=src, capture_output=True)
    assert p.returncode and b'E54 error' in p.stderr and not p.stdout


def compiler(mode):
    expr = "require('./tools/indices45').frontend(true)" if mode == 'base' else (
        "require('./tools/slice54').frontend(" + ('true' if mode == 'loop' else 'false') + ")")
    src = subprocess.check_output(['node', '-e', 'process.stdout.write('+expr+')'], cwd=ROOT)
    wasm = stage('twc.js', src, ROOT/'bootstrap/module.wasm')
    dos = stage('emit86.js', wasm, '-Oz')
    print(mode, len(wasm), len(dos), len(stage('emit64.js', wasm)))
    return dos


@pytest.mark.binutils
@pytest.mark.parametrize('mode', ['base', 'per-read', 'loop'])
def test_compiler_cost(mode, tmp_path):
    require_tools()
    code = compiler(mode)
    (tmp_path/'AWC.BIN').write_bytes(code)
    src = tmp_path/'SUM.TW'
    src.write_bytes(SUM if mode!='base' else SUM.replace(b'view s', b'let s')
                    .replace(b'scan i,s', b'while i<s').replace(READ, b'total = total+load8(65534+i)'))
    exe = loader('C', 3, application_tools=True, named=True, packed=True, wide=True,
                 slice54=mode!='base')
    dest = tmp_path/'SUM.WAS'
    row = invoke('C', exe, tmp_path, src, dest, short=True, trace=True, dos=2,
                 application=True, code_bytes=(18 if mode=='base' else 20)*1024)
    print(row)
    assert row['status'] == 0
    expected = stage('twc.js', src.read_bytes()) if mode=='base' else compile54(SUM, mode)
    assert dest.read_bytes() == expected


@pytest.mark.dos
@pytest.mark.binutils
def test_dos_compiler(tmp_path):
    require_tools()
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    exe = loader('C', 3, application_tools=True, named=True, packed=True, wide=True,
                 slice54=True)
    (tmp_path/'AWC.EXE').write_bytes(exe)
    (tmp_path/'AWC.BIN').write_bytes(compiler('loop'))
    (tmp_path/'SUM.TW').write_bytes(SUM)
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles max',
                    '-c', 'ver set 2 00', '-c', 'AWC <SUM.TW >SUM.WAS', '-c', 'exit'],
                   env=env, cwd=tmp_path, capture_output=True, check=True, timeout=120)
    assert (tmp_path/'SUM.WAS').read_bytes() == compile54(SUM)
