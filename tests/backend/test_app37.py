"""Only execute locally built programs from trusted E36/E37 fixtures."""
import os
import select
import shutil
import struct
import subprocess

import pytest

from build import ROOT, binutil, cmd
from build36 import greet, menu
from test05 import host, input_memory, js
from test_pack64 import build, execute, linux
from test_write35 import assemble, input_cases, require_tools

pytestmark = [pytest.mark.backend, pytest.mark.wabt]


@pytest.fixture(scope='module')
def app(tmp_path_factory):
    if not shutil.which(binutil('wat2wasm')):
        pytest.skip('set WAT2WASM')
    folder = tmp_path_factory.mktemp('app37')
    dos = folder/'dos'
    dos.mkdir()
    subprocess.run(['node', ROOT/'tools/app35.js', dos, '--io'], check=True)
    greet(dos)
    menu(dos)
    subprocess.run(['node', ROOT/'tools/build37.js', folder, dos], check=True)
    return folder


@pytest.mark.binutils
def test_adapter(app, tmp_path):
    require_tools()
    cmd([binutil('as'), '--64', ROOT/'src/adapters/app64.s', '-o', 'app.o'], tmp_path)
    cmd([binutil('ld'), '-m', 'elf_x86_64', '--oformat', 'binary', '-Ttext', '0',
         '-o', 'app.bin', 'app.o'], tmp_path)
    assert (tmp_path/'app.bin').read_bytes() == (app/'menu').read_bytes()[232:440]


@pytest.mark.parametrize('n', [65096,65097])
def test_max_image(app, n):
    mem = input_memory(bytes(n), base=65548, out=12)
    code, data = host(js(app/'awp64.wasm'), n, mem)
    if n==65096:
        assert code == 65536
        assert struct.unpack_from('<Q', data, 12+96)[0] == code
        assert data[12+440:12+code] == bytes(n)
    else:
        assert code == 2**32-2 and data == mem


@pytest.mark.parametrize('imports', [
    '', '(import "platform" "read" (func (param i32) (result i32)))',
    '(import "platform" "write" (func (param i32 i32) (result i32)))'*2,
    '(import "platform" "read" (func (param i32 i32) (result i32)))'*2,
    '(import "platform" "other" (func (param i32 i32) (result i32)))',
])
def test_bad_imports(app, imports):
    wasm = assemble('i32.const 0',imports)
    p = subprocess.run(['node', ROOT/'tools/emit64.js', app/'awe64.wasm'],
                       input=wasm, capture_output=True)
    assert p.returncode in (3,5,7) and not p.stdout


def translate(app, wasm):
    return execute(app/'awp64', execute(app/'awe64',wasm))


@linux
@pytest.mark.linux
def test_native_rebuild(app):
    for tool in ['awc64','awe64','awp64']:
        assert build(app/'filters', (app/(tool+'.tw')).read_bytes()) == (app/tool).read_bytes()
        assert execute(app/'awc64', (app/(tool+'.tw')).read_bytes()) == (app/(tool+'.wasm')).read_bytes()
    assert execute(app/'awc64', (ROOT/'examples/menu.tw').read_bytes()) == (app/'dos/MENU.WAS').read_bytes()
    for program in ['GREET','MENU']:
        wasm = (app/'dos'/(program+'.WAS')).read_bytes()
        assert translate(app,wasm) == (app/program.lower()).read_bytes()


@linux
@pytest.mark.linux
def test_prompt_before_eof(app):
    # Never close stdin to solicit a response. Wait for each prompt before
    # sending the next choice, and require Q to terminate on its own.
    with subprocess.Popen([app/'menu'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env={'PATH':''}, bufsize=0) as p:
        try:
            for digit, key in [(b'0',b'1'),(b'1',b'2'),(b'2',b'q')]:
                want = digit+b' | 1:+1  2:x2  Q:quit > '
                while want:
                    assert select.select([p.stdout],[],[],5)[0], 'blocked waiting for a prompt'
                    part = p.stdout.read(len(want))
                    assert part and want.startswith(part)
                    want = want[len(part):]
                p.stdin.write(key+b'\n')
            assert p.wait(timeout=5)==0 and p.stdout.read()==b''
        finally:
            if p.poll() is None:
                p.kill()


@linux
@pytest.mark.linux
def test_scripted_io(app, tmp_path):
    path = tmp_path/'fixture'
    for wasm,data,expected,status in input_cases(app/'dos'):
        (tmp_path/'in.wasm').write_bytes(wasm)
        path.write_bytes(translate(app,wasm))
        path.chmod(0o755)
        for args in [[path],['node',ROOT/'tools/write35.js',tmp_path/'in.wasm']]:
            result = subprocess.run(args, input=data, capture_output=True, timeout=10)
            assert (result.returncode,result.stdout,result.stderr)==(status,expected,b'')


@linux
@pytest.mark.linux
def test_write_and_trap(app, tmp_path):
    path = tmp_path/'fixture'
    # A bad second byte or invalid range must produce no partial output.
    for p,n in [(0,2),(131071,2),(0,0),(0,256)]:
        wasm = assemble(f'i32.const {p} i32.const 65 i32.store8 i32.const {p} i32.const {n} call $w')
        path.write_bytes(translate(app,wasm))
        path.chmod(0o755)
        execute(path,b'',255)
    # SYSCALL clobbers R11. A later trap needs the original entry stack.
    wasm = assemble('''i32.const 0 i32.const 65 i32.store8
        i32.const 0 i32.const 1 call $w local.set 0
        i32.const 131071 i32.load''')
    path.write_bytes(translate(app,wasm))
    result = subprocess.run([path], capture_output=True, timeout=5)
    assert (result.stdout,result.returncode)==(b'A',253)
    reader,writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer,'wb') as pipe:
        result = subprocess.run([app/'greet'],input=b'',stdout=pipe,timeout=5)
        assert result.returncode==1
