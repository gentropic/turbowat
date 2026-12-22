"""Compare the E35 DOS tools and native programs with WABT and V8."""
import os
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from build import ROOT, binutil, cmd
from build34 import workstation
from build35 import application, hello
from dosbox import dosbox

pytestmark = [pytest.mark.backend, pytest.mark.wabt]


@pytest.fixture(scope='module')
def work(tmp_path_factory):
    if not shutil.which(binutil('wat2wasm')):
        pytest.skip('set WAT2WASM')
    folder = tmp_path_factory.mktemp('app35')
    subprocess.run(['node', ROOT/'tools/app35.js', folder], check=True)
    hello(folder)
    return folder


def assemble(body, imports='(import "platform" "write" (func $w (param i32 i32) (result i32)))'):
    text = f'''(module {imports} (memory (export "memory") 2 2)
        (func (export "run") (param i32) (result i32) {body}))'''
    with TemporaryDirectory() as wd:
        out = Path(wd)/'app.wasm'
        subprocess.run([binutil('wat2wasm'), '-', '-o', out], input=text.encode(), check=True)
        return out.read_bytes()


@pytest.mark.parametrize('imports', [
    '', '(import "platform" "other" (func))',
    '(import "platform" "write" (func (param i32) (result i32)))',
    '(import "platform" "write" (func (param i32 i32)))',
    '(import "platform" "write" (func (param i32 i64) (result i32)))',
    '(import "platform" "write" (func (param i32 i32) (result i32)))'*2,
    '(import "platforM" "write" (func (param i32 i32) (result i32)))',
    '(import "platform" "visit" (func (param i32 i32) (result i32)))',
])
def test_import_contract(work, imports):
    wasm = assemble('i32.const 0', imports)
    result = subprocess.run(['node', ROOT/'tools/emit86.js', work/'AWE.wasm'],
                            input=wasm, capture_output=True)
    assert result.returncode in (3, 5, 7) and not result.stdout


def require_tools():
    for tool in ('as','ld'):
        if not shutil.which(binutil(tool)):
            pytest.skip('set '+tool.upper())


@pytest.mark.binutils
def test_adapter(work, tmp_path):
    require_tools()
    cmd([binutil('as'), '--32', '--divide', '--defsym', 'write_only=1',
         ROOT/'src/adapters/dos.s', '-o', 'host.o'], tmp_path)
    cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0',
         '-e', '0', 'host.o', '-o', 'host.bin'], tmp_path)
    adapter = bytearray((tmp_path/'host.bin').read_bytes())
    assert len(adapter)==416
    exe = (work/'HELLO.EXE').read_bytes()
    struct.pack_into('<H', adapter, 4, (len(exe)-32)//16)
    assert exe[32:448] == adapter
    assert (work/'HELLO.TXT').read_bytes() == b'Hello, world!'


@pytest.mark.binutils
@pytest.mark.dos
def test_dos_applications(work, tmp_path):
    require_tools()
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    workstation(tmp_path)
    system, disk = tmp_path/'A', tmp_path/'B'
    tools = tmp_path/'tools'
    application(tools)
    batch = ['@echo off', 'B:']

    def step(command, code=0):
        batch.append(command)
        if code<255:
            batch.append(f'if errorlevel {code+1} goto fail')
        if code:
            batch.append(f'if not errorlevel {code} goto fail')

    for key in ('AWE','AWP'):
        for ext in ('.EXE','.BIN'):
            shutil.copyfile(tools/(key+ext), system/(key+ext))
        shutil.copyfile(tools/(key+'.TW'), disk/(key+'.TW'))
        step(f'A:TWC <{key}.TW >{key}.WAS')
        step(f'A:TWE <{key}.WAS >{key}.BIN')

    (disk/'HUGE.BIN').write_bytes(bytes(65089))
    batch.extend(['A:AWP <HUGE.BIN >HUGE.EXE','if not errorlevel 1 goto fail'])
    cases = [(work/'HELLO.WAS').read_bytes()]
    for address, count, value in [(0,1,32), (131071,1,126), (65535,2,65),
                                  (131071,2,65), (-1,1,None), (0,0,None),
                                  (0,256,None), (0,65537,65), (0,1,127)]:
        init = '' if value is None else f'i32.const {address} i32.const {value} i32.store8'
        cases.append(assemble(f'{init} i32.const {address} i32.const {count} call $w'))
    # A nonzero import type index, an internal call and a full 255-byte write.
    stores = ' '.join(f'i32.const {p} i32.const 0x41414141 i32.store align=1'
                      for p in range(65409,65665,4))
    cases.append(assemble(f'{stores} i32.const 65409 call $print', '''
        (type (func (param i32) (result i32)))
        (import "platform" "write" (func $w (param i32 i32) (result i32)))
        (func $print (param i32) (result i32) local.get 0 i32.const 255 call $w)'''))
    expected = []
    for i, wasm in enumerate(cases):
        name = f'OUT{i}'
        (disk/(name+'.WAS')).write_bytes(wasm)
        reference = subprocess.run(['node', ROOT/'tools/write35.js'], input=wasm, capture_output=True)
        assert reference.returncode in (0,1,255) and not reference.stderr
        step(f'A:AWE <{name}.WAS >{name}.BIN')
        step(f'A:AWP <{name}.BIN >{name}.EXE')
        step(f'{name} >{name}.TXT', reference.returncode)
        expected.append(reference.stdout)
    assert expected[-1] == b'A'*255
    batch += ['echo OK>PASS.TXT', ':fail', 'exit', '']
    (system/'APP.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    prefix = dosbox()
    if '-time-limit' in prefix:
        prefix[prefix.index('-time-limit')+1] = '240'
    subprocess.run([*prefix, '-c', f'mount a "{system}"', '-c', f'mount b "{disk}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:', '-c','app.bat'],
                   cwd=tmp_path, env=env, check=True, capture_output=True, timeout=255)
    assert (disk/'PASS.TXT').exists()
    for name in ['AWE.WAS','AWE.BIN','AWP.WAS','AWP.BIN']:
        assert (disk/name).read_bytes() == (tools/name).read_bytes()
    for i, output in enumerate(expected):
        assert (disk/f'OUT{i}.TXT').read_bytes() == output
    assert (disk/'OUT0.EXE').read_bytes() == (work/'HELLO.EXE').read_bytes()
