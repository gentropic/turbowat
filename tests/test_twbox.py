"""Run the generated MZ image with only DOS handle I/O and exit services."""
from pathlib import Path
import platform
import struct
import subprocess
import sys

import pytest
import unicorn as uc
from unicorn import x86_const as reg

ROOT = Path(__file__).resolve().parents[1]
pytestmark = [pytest.mark.backend, pytest.mark.binutils]


@pytest.fixture(scope='module')
def box(tmp_path_factory):
    directory = tmp_path_factory.mktemp('twbox')
    subprocess.run(['node', ROOT/'tools/twbox.js', directory, '--all'], check=True)
    return directory


def dos(path, tail, data=b'', limit=None, chunk=4096, files=None, fault=None):
    image = path.read_bytes()
    h = struct.unpack_from('<14H', image)
    assert h[0] == 0x5a4d and h[3] == 0 and h[4] == 2
    assert 512*h[2] - (-h[1] % 512) == len(image)
    assert len(image)-32 + 16*h[5] == h[7]*16+h[8]
    assert len(tail) <= 126
    m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
    base = 0x20000
    stack = base+h[7]*16
    m.mem_map(base-4096, 4096+((stack+h[8]-base+4095)//4096)*4096)
    m.mem_write(base, image[32:])
    m.mem_write(base-128, bytes([len(tail)])+tail+b'\r')
    for r, value in [(reg.UC_X86_REG_CS, base//16), (reg.UC_X86_REG_SS, stack//16),
                     (reg.UC_X86_REG_SP, h[8]), (reg.UC_X86_REG_DS, base//16-16),
                     (reg.UC_X86_REG_ES, base//16-16)]:
        m.reg_write(r, value)
    streams = {0: data}
    positions = {0: 0}
    status = None
    outputs = {1: bytearray(), 2: bytearray()}

    def interrupt(cpu, number, unused):
        nonlocal status
        assert number == 0x21
        op = cpu.reg_read(reg.UC_X86_REG_AH)
        if op == 0x4c:
            status = cpu.reg_read(reg.UC_X86_REG_AL)
            cpu.emu_stop()
            return
        addr = cpu.reg_read(reg.UC_X86_REG_DS)*16+cpu.reg_read(reg.UC_X86_REG_DX)
        fd = cpu.reg_read(reg.UC_X86_REG_BX)
        size = cpu.reg_read(reg.UC_X86_REG_CX)
        if op != 0x3e:
            assert stack-65536 <= addr < addr+size <= stack
        n = min(size, chunk)
        flags = cpu.reg_read(reg.UC_X86_REG_EFLAGS) & ~1
        if op == 0x3d:
            assert cpu.reg_read(reg.UC_X86_REG_AL) == 0
            assert cpu.mem_read(addr+size, 1) == b'\0' and 5 not in streams
            name = bytes(cpu.mem_read(addr, size))
            if name in (files or {}):
                n = 5
                streams[n] = files[name]
                positions[n] = 0
            else:
                n = 2
                flags |= 1
        elif op == 0x3e:
            assert fd == 5
            del streams[fd]
            if fault == 'close':
                flags |= 1
        elif op == 0x3f and fault == 'read':
            flags |= 1
        elif op == 0x3f:
            pos = positions[fd]
            part = streams[fd][pos:pos+n]
            if part:
                cpu.mem_write(addr, part)
            n = len(part)
            positions[fd] += n
        else:
            assert op == 0x40 and fd in outputs
            if fd == 1 and limit is not None:
                n = min(n, limit-len(outputs[1]))
            if n:
                outputs[fd].extend(cpu.mem_read(addr, n))
            else:
                flags |= 1
                n = 5
        cpu.reg_write(reg.UC_X86_REG_EFLAGS, flags)
        cpu.reg_write(reg.UC_X86_REG_AX, n)

    m.hook_add(uc.UC_HOOK_INTR, interrupt)
    m.emu_start(base, 0, timeout=10_000_000)
    assert status is not None and set(streams) == {0}
    return status, bytes(outputs[1]), bytes(outputs[2])


@pytest.mark.parametrize('name,args,data,status,out,err', [
    ('true', b'', b'', 0, b'', b''),
    ('false', b'', b'', 1, b'', b''),
    ('echo', b'"a b" "" c', b'', 0, b'a b  c\n', b''),
    ('cat', b'', bytes(range(256))*3, 0, bytes(range(256))*3, b''),
    ('head', b'-n 1', b'abc\r\nxyz\n', 0, b'abc\r\n', b''),
    ('head', b'-n 2147483648', b'', 2, b'', b'twbox: invalid arguments\n'),
    ('wc', b'', b'a\0b\r\nc d\nlast', 0, b'      2       4      13\n', b''),
    ('wc', b'-lc', b'abcdef\ngh', 0, b'      1       9\n', b''),
    ('yes', b'"hello there"', b'', 1, b'hello there\n'*3, b'twbox: I/O error\n'),
])
def test_dos(box, name, args, data, status, out, err):
    for command, tail in [('twbox', name.encode()+b' '+args), (name, args)]:
        actual = dos(box/(command+'.exe'), b' '+tail, data,
                     len(out) if name == 'yes' else None, chunk=2)
        assert actual == (status, out, err)


def test_dos_binary_stream(box):
    blob = bytes(range(256))*4097
    assert dos(box/'twbox.exe', b' cat', blob) == (0, blob, b'')
    assert dos(box/'twbox.exe', b' wc -c', blob) == (0, b'1048832\n', b'')


def test_dos_unbalanced_quote(box):
    assert dos(box/'twbox.exe', b' echo "unfinished') == (2, b'', b'twbox: invalid arguments\n')


@pytest.mark.skipif(sys.platform != 'linux' or platform.machine() != 'x86_64', reason='native Linux ELF')
def test_linux(box):
    for cmd in [[box/'twbox', 'wc'], [box/'wc']]:
        r = subprocess.run(cmd, input=b'a\0b c\n', capture_output=True, check=True, timeout=5)
        assert r.stdout == b'      1       2       6\n' and not r.stderr


@pytest.mark.parametrize('command,args,expected', [
    ('cat', b'"one two" - last', b'1\n2\x00stdin\nlast'),
    ('head', b'-n 1 "one two" last', b'==> one two <==\n1\n\n==> last <==\nlast'),
    ('wc', b'-c "one two" - last', b'      4 one two\n      6 -\n      4 last\n     14 total\n'),
    ('wc', b'last', b'0 1 4 last\n'),
])
def test_dos_files(box, command, args, expected):
    files = {b'one two': b'1\n2\0', b'last': b'last'}
    for app, tail in [('twbox', command.encode()+b' '+args), (command, args)]:
        assert dos(box/(app+'.exe'), b' '+tail, b'stdin\n', files=files, chunk=1) == (0, expected, b'')


def test_dos_close_paths(box):
    files = {b'ok': b'abc'}
    app = box/'twbox.exe'
    assert dos(app, b' cat bad ok', files=files) == (1, b'abc', b'twbox: bad: input error\n')
    for op in ['read', 'close']:
        result = dos(app, b' cat ok', files=files, fault=op)
        assert result == (1, b'abc' if op == 'close' else b'', b'twbox: ok: input error\n')
    assert dos(app, b' cat ok', files=files, limit=1) == (1, b'a', b'twbox: I/O error\n')
    assert dos(app, b' head -n 0 ok', files=files) == (0, b'', b'')
