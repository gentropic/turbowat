"""E24. Execute only filters built from trusted local sources."""
import os
import platform
import shutil
import struct
import subprocess

import pytest

from build18 import ROOT
from test05 import host, input_memory, js

pytestmark = pytest.mark.backend
linux = pytest.mark.skipif(platform.system() != 'Linux' or platform.machine() != 'x86_64',
                           reason='requires Linux x86-64')
TOOLS = {'twc': 'src/frontend/module.tw', 'twe64': 'src/backend/emit64.tw',
         'twp64': 'src/backend/pack64.tw', 'upper': 'examples/upper.tw'}


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('e24')
    subprocess.run(['node', ROOT/'tools/build24.js', folder], check=True)
    return folder


@pytest.mark.binutils
def test_adapter(tmp_path, tools):
    assembler, linker = [os.getenv(n, n.lower()) for n in ('AS', 'LD')]
    if not all(map(shutil.which, (assembler, linker))):
        pytest.skip('requires GNU ELF binutils')
    subprocess.run([assembler, '--64', ROOT/'src/adapters/filter64.s', '-o', 'filter.o'],
                   cwd=tmp_path, check=True)
    subprocess.run([linker, '-m', 'elf_x86_64', '--oformat', 'binary', '-Ttext', '0',
                    '-o', 'filter.bin', 'filter.o'], cwd=tmp_path, check=True)
    assert (tmp_path/'filter.bin').read_bytes() == (tools/'twc').read_bytes()[232:404]


@pytest.mark.parametrize('size', [1, 3692, 3693, 65132])
def test_layout(tools, size):
    raw = bytes(i % 251 for i in range(size))
    total = size+404
    mem = input_memory(raw, base=65548, out=12, cap=total)
    status, after = host(js(tools/'pack64.wasm'), size, mem)
    assert status == total
    assert after[:12] == mem[:12] and after[12+total:] == mem[12+total:]
    image = after[12:12+total]
    assert image[404:] == raw
    assert struct.unpack_from('<16sHHIQQQIHHHHHH', image) == (
        b'\x7fELF\x02\x01\x01'+bytes(9), 2, 62, 1, 0x4000e8, 64, 0, 0, 64, 56, 3, 0, 0, 0)
    assert list(struct.iter_unpack('<IIQQQQQQ', image[64:232])) == [
        (1, 5, 0, 0x400000, 0x400000, total, total, 4096),
        (1, 6, 0, 0x420000, 0x420000, 0, 131072, 4096),
        (0x6474e551, 6, 0, 0, 0, 0, 0, 16)]
    assert image[232:404] == (tools/'twc').read_bytes()[232:404]


@pytest.mark.parametrize('n,out,cap,error', [(0, 12, 65536, 1), (1, 12, 404, 2),
    (65133, 12, 65536, 2), (3, 65549, 1000, 1), (1, 12, 65537, 1)])
def test_rejection(tools, n, out, cap, error):
    mem = input_memory(bytes(n), base=65548, out=out, cap=cap)
    assert host(js(tools/'pack64.wasm'), n, mem) == (2**32-error, mem)


def execute(path, data, status=0):
    p = subprocess.run([path], input=data, capture_output=True, env={'PATH': ''}, timeout=10)
    assert p.returncode == status and not p.stderr, (path, p.returncode)
    if status:
        assert not p.stdout
    return p.stdout


def build(folder, source):
    for name in ('twc', 'twe64', 'twp64'):
        source = execute(folder/name, source)
    return source


@linux
@pytest.mark.linux
def test_rebuild(tools, tmp_path):
    folder = tools
    for generation in ('second', 'third'):
        dest = tmp_path/generation
        dest.mkdir()
        for name, src in TOOLS.items():
            image = build(folder, (ROOT/src).read_bytes())
            assert image == (tools/name).read_bytes()
            (dest/name).write_bytes(image)
            (dest/name).chmod(0o755)
        assert execute(dest/'upper', b'TurboWAT!') == b'TURBOWAT!'
        folder = dest


@linux
@pytest.mark.linux
def test_io(tools, tmp_path):
    for data in [b'', bytes(range(256)), bytes(range(256))*240]:
        assert execute(tools/'upper', data) == data.upper()
    execute(tools/'upper', bytes(61441), 254)
    execute(tools/'twp64', b'', 1)
    execute(tools/'twe64', (tools/'module.wasm').read_bytes()+b'!', 6)
    for body, status in [('return -7', 7), ('return -256', 253), ('return 65537', 253),
                         ('return load32(131069)', 253), ('return 65536', 0)]:
        source = ('export fn run(n:i32)->i32 { '+body+' }').encode()
        path = tmp_path/'filter'
        path.write_bytes(build(tools, source))
        path.chmod(0o755)
        result = execute(path, b'', status)
        if status == 0:
            assert result == bytes(65536)
    with open('/dev/full', 'wb') as full:
        p = subprocess.run([tools/'upper'], input=b'x', stdout=full, timeout=10)
        assert p.returncode == 255
