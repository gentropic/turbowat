"""Compare E35 and E36 DOS tools and native programs with WABT and V8."""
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
from build36 import greet, menu
from dosbox import dosbox

pytestmark = [pytest.mark.backend, pytest.mark.wabt]


@pytest.fixture(scope='module', params=[False, True], ids=['write','io'])
def io(request):
    return request.param


@pytest.fixture(scope='module')
def work(tmp_path_factory, io):
    if not shutil.which(binutil('wat2wasm')):
        pytest.skip('set WAT2WASM')
    folder = tmp_path_factory.mktemp('app35')
    subprocess.run(['node', ROOT/'tools/app35.js', folder, *(['--io'] if io else [])], check=True)
    hello(folder)
    if io:
        greet(folder)
        menu(folder)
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
    '(import "platform" "read" (func (param i32) (result i32)))',
    '(import "platform" "read" (func (param i32 i32) (result i32)))'*2,
    '(import "platform" "read" (func (param i32 i32) (result i32)))'
    '(import "platform" "noop" (func (param i32 i32) (result i32)))',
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
def test_adapter(work, tmp_path, io):
    require_tools()
    cmd([binutil('as'), '--32', '--divide', '--defsym', 'interactive=1' if io else 'write_only=1',
         ROOT/'src/adapters/dos.s', '-o', 'host.o'], tmp_path)
    cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0',
         '-e', '0', 'host.o', '-o', 'host.bin'], tmp_path)
    adapter = bytearray((tmp_path/'host.bin').read_bytes())
    assert len(adapter)==(512 if io else 416)
    exe = (work/'HELLO.EXE').read_bytes()
    struct.pack_into('<H', adapter, 4, (len(exe)-32)//16)
    assert exe[32:32+len(adapter)] == adapter
    assert (work/'HELLO.TXT').read_bytes() == b'Hello, world!'


def input_cases(work):
    read = '(import "platform" "read" (func $r (param i32 i32) (result i32)))'
    write = '(import "platform" "write" (func $w (param i32 i32) (result i32)))'
    greeting = (work/'GREET.WAS').read_bytes()
    yield greeting, b'Arthur\r\n', b'Name? Hi, Arthur!', 0
    yield greeting, b'', b'Name? ', 0
    # Force multiple reads, a digit wrap, and a quit before the last choice.
    prompts = b''.join(bytes([digit])+b' | 1:+1  2:x2  Q:quit > ' for digit in b'012486')
    yield (work/'MENU.WAS').read_bytes(), b'1'+b' '*64+b'2222Q1', prompts, 0
    # Reverse the declaration order. Copy only the bytes returned by DOS.
    for p, data in [(0,b'abc'), (65535,b'XYZ'), (130817,b'Z'*255)]:
        yield assemble(f'i32.const {p} i32.const {p} i32.const 255 call $r call $w',
                       read+write), data, data, len(data)
    # Read-only modules can consume binary bytes. EOF leaves memory untouched.
    yield assemble('''(local i32)
        i32.const 131071 i32.const 1 call $r local.set 1
        i32.const 131071 i32.const 1 call $r
        i32.const 131071 i32.load8_u i32.add''', read), b'\x80', b'', 128
    # Rejection must happen before consuming any bytes.
    for p, n in [(131071,2), (-1,1), (0,0), (0,256), (0,65537)]:
        yield assemble(f'''(local i32)
            i32.const {p} i32.const {n} call $r local.set 1
            i32.const 0 i32.const 0 i32.const 1 call $r call $w
            local.get 1 i32.add''', read+write), b'Q', b'Q', 0


@pytest.mark.binutils
@pytest.mark.dos
def test_dos_applications(work, tmp_path, io):
    require_tools()
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    workstation(tmp_path)
    system, disk = tmp_path/'A', tmp_path/'B'
    tools = tmp_path/'tools'
    application(tools, io=io)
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
    if io:
        for wasm, data, output, status in input_cases(work):
            name = f'OUT{len(expected)}'
            path = disk/(name+'.WAS')
            path.write_bytes(wasm)
            (disk/(name+'.IN')).write_bytes(data)
            reference = subprocess.run(['node', ROOT/'tools/write35.js', path],
                                       input=data, capture_output=True)
            assert (reference.stdout, reference.returncode) == (output, status), reference.stderr
            step(f'A:AWE <{name}.WAS >{name}.BIN')
            step(f'A:AWP <{name}.BIN >{name}.EXE')
            step(f'{name} <{name}.IN >{name}.TXT', status)
            expected.append(output)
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
