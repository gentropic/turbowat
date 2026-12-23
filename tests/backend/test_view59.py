"""E59. Compare two independent views against a byte-by-byte reference."""
import os
import shutil
import subprocess

import pytest

from build18 import ROOT, loader, seed, stage
from build42 import source
from build52 import build
from build58 import emitter
from check import MASK, TRAP, ZERO, xt
from dosbox import dosbox
from measure18 import invoke
from speed53 import images
from test05 import host, js
from test_slice51 import run64
from test_slice54 import GUARD, SUM
from test_write35 import require_tools

pytestmark = pytest.mark.backend
TWO = (ROOT/'tests/fixtures/views59.tw').read_bytes()
LIMIT = len(ZERO)


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('views59')
    build(folder)
    for name,fn in [('stream','frontend()'),('resident','frontend(false)')]:
        src = source(fn,'view59')
        wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
        (folder/(name+'.wasm')).write_bytes(wasm)
        assert stage('view59.js',src)==wasm
    return folder


def program(tools,tmp_path,src):
    wasm = stage('view59.js',src,'1')
    assert wasm==stage('twc.js',src,tools/'resident.wasm')
    module = tmp_path/'views.wasm'
    module.write_bytes(wasm)
    dos,linux = images(tools,wasm)

    def check(n,memory,result,after):
        expected = result,bytes(after)
        assert host(js(module)+['--unreachable'],n,memory)==expected
        assert xt(dos,n,memory)==expected
        assert run64(linux,n,memory,limit=10000)==expected
    return wasm,check


def test_two_views(tools,tmp_path):
    wasm,check = program(tools,tmp_path,TWO)
    # Two base/count pairs, plus b[i]. Only a[i] inherits the scan test.
    assert wasm.count(GUARD)==5
    for base,n in [(65534,4),(65535,4),(16,4),(LIMIT-4,4),(0,LIMIT),(LIMIT-2,2),
                   (LIMIT,0),(LIMIT,1),(LIMIT+1,0),(MASK,2),(1,MASK),(0,0x80000000)]:
        mem = bytearray(ZERO)
        mem[:4] = base.to_bytes(4,'little')
        mem[65534:65539] = b'ABCDE'
        mem[-4:] = b'\xff\x80XY'
        after = mem.copy()
        result = TRAP
        if base+n<=LIMIT:  # Python arithmetic cannot wrap at 32 bits.
            total = 0
            for i in range(4):
                total += after[65534+i]
                after[16:20] = total.to_bytes(4,'little')
                if i>=n:
                    break
                total += after[base+i]
            else:
                result = total
        check(n,bytes(mem),result,after)


@pytest.mark.parametrize('replacement,result',[
    (b's = [131071,1]',90), (b's = [131072,0]',TRAP),
    (b's = [131071,2]',TRAP), (b's = [0xffffffff,2]',TRAP),
    (b's = 0',TRAP), (b's = 2',65), (b'i = s',TRAP), (b's = [2,0]',TRAP),
    (b's = [131071,0] s = 1',90), (b's = [131071,0] s = 2',TRAP),
])
def test_replace(tools,tmp_path,replacement,result):
    src = SUM.replace(b'view s = n',b'view s = [65534,n]').replace(
        b'total += s[i]',b'store8(32,1) '+replacement+b' total += s[i] store8(33,1)')
    src = src.replace(b'i = i+1',b'i = 3')
    _,check = program(tools,tmp_path,src)
    before = bytearray(ZERO)
    before[65534] = 65
    before[-1] = 90
    after = before.copy()
    after[32] = 1
    after[33] = int(result!=TRAP)
    check(1,bytes(before),result,after)


def test_empty_and_order(tools,tmp_path):
    src = b"""fn mark(x:i32,y:i32) -> i32 {
        store8(8,load8(8)*10+x)
        return y
    }
    export fn run(n:i32) -> i32 {
        view s = [mark(1,n), mark(2,0)]
        return s
    }"""
    _,check = program(tools,tmp_path,src)
    after = bytearray(ZERO)
    after[8] = 12
    check(LIMIT,ZERO,0,after)
    check(LIMIT+1,ZERO,TRAP,after)


def test_slots_and_legacy(tools,tmp_path):
    _,check = program(tools,tmp_path,SUM)
    mem = ZERO[:65534]+b'ABCD'+ZERO[65538:]
    check(4,mem,266,mem)
    prefix = b'export fn run(n:i32) -> i32 {\n'
    locals_ = b''.join(f'let v{i} = 0\n'.encode() for i in range(21))
    tail = b'view s = [0,n] return s }'
    _,check = program(tools,tmp_path,prefix+locals_+tail)
    check(LIMIT,ZERO,LIMIT,ZERO)
    for bad in [prefix+locals_+b'let extra = 0\n'+tail,
                SUM.replace(b'view s = n',b'let s = [0,n]'),
                SUM.replace(b's[i]',b's[]'),SUM.replace(b'scan i,s',b'scan ,s'),
                *(SUM.replace(b'view s = n',b'view s = '+expr) for expr in
                  [b'[0]',b'[,n]',b'[0,]',b'[0,n',b'[0,n,1]',b'[s,n]'])]:
        proc = subprocess.run(['node',ROOT/'tools/view59.js','1'],input=bad,capture_output=True)
        assert proc.returncode and b'E59 error' in proc.stderr and not proc.stdout


@pytest.mark.binutils
def test_dos_slot(tools,tmp_path):
    require_tools()
    raw = stage('emit86.js',stage('twc.js',emitter()),'-Oz')
    (tmp_path/'TWE.BIN').write_bytes(raw)
    compiler = tmp_path/'AWC.BIN'
    dense = loader('E',4,compact58=True)
    row = invoke('E',dense,tmp_path,tools/'stream.wasm',compiler,short=True,dos=2)
    assert row['status']==0 and compiler.stat().st_size<18432
    exe = loader('C',3,application_tools=True,named=True,packed=True,wide=True)
    out = tmp_path/'TWO.WAS'
    row = invoke('C',exe,tmp_path,ROOT/'tests/fixtures/views59.tw',out,
                 short=True,trace=True,dos=2,application=True)
    print(compiler.stat().st_size,row)
    assert row['status']==0 and row['total']==23408
    assert out.read_bytes()==stage('view59.js',TWO)


@pytest.mark.dos
@pytest.mark.binutils
def test_dos_rebuild(tools,tmp_path):
    require_tools()
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    a,b = tmp_path/'A', tmp_path/'B'
    a.mkdir()
    seed(b)
    (b/'TWE.BIN').write_bytes(stage('emit86.js',stage('twc.js',emitter()),'-Oz'))
    (b/'AWC.TW').write_bytes(source('frontend()','view59'))
    (a/'NEWC.EXE').write_bytes(loader('C',4,small_code=True))
    (a/'DENSE.EXE').write_bytes(loader('E',4,compact58=True))
    (a/'AWC.EXE').write_bytes(loader('C',3,application_tools=True,named=True,packed=True,wide=True))
    (b/'INPUT.DAT').write_bytes(b'ABCD')
    lines = ['B:']

    def step(cmd):
        lines.extend([cmd,'if errorlevel 1 exit'])

    step('A:NEWC <AWC.TW >AWC.WAS')
    step('A:DENSE <AWC.WAS >AWC.BIN')
    step('A:AWC <AWC.TW >AGAIN.WAS')
    for name,count in [('GOOD',4),('BAD',3)]:
        src = TWO.replace(b'load32(0), n',f'4096, {count}'.encode())
        src = src.replace(b'scan i,a',b'store32(65534,load32(4096)) scan i,a')
        src = src.replace(b'return total',b'store32(65536,total) return 4')
        (b/f'{name}.TW').write_bytes(src)
        step(f'A:AWC <{name}.TW >{name}.WAS')
        step(f'TWE <{name}.WAS >{name}.BIN')
        step(f'TWP <{name}.BIN >{name}.EXE')
    step('GOOD <INPUT.DAT >GOOD.OUT')
    lines += ['BAD <INPUT.DAT >BAD.OUT','if errorlevel 254 exit','if not errorlevel 253 exit',
              'echo PASS >DONE.TXT','exit','']
    (a/'RUN.BAT').write_bytes('\r\n'.join(lines).encode())
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(time_limit=180),'-c',f'mount a "{a}"','-c',f'mount b "{b}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:','-c','run.bat'],
                   cwd=tmp_path,env=env,capture_output=True,check=True,timeout=210)
    assert (b/'AWC.WAS').read_bytes()==(b/'AGAIN.WAS').read_bytes()==(tools/'stream.wasm').read_bytes()
    for name in ('GOOD','BAD'):
        assert (b/f'{name}.WAS').read_bytes()==stage('view59.js',(b/f'{name}.TW').read_bytes())
    assert (b/'DONE.TXT').read_bytes().strip()==b'PASS'
    assert (b/'GOOD.OUT').read_bytes()==(532).to_bytes(4,'little')
    assert (b/'BAD.OUT').read_bytes()==b''
