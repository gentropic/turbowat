"""Build and exercise each TWBox platform independently."""
from pathlib import Path
import os
import json
import shutil
import platform
import struct
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.backend


@pytest.fixture(scope='module', params=['single','linked'])
def layout(request):
    return ['--linked'] if request.param=='linked' else []


@pytest.fixture(scope='module')
def compact(tmp_path_factory):
    return build_box(tmp_path_factory, '--target', 'windows')


@pytest.fixture(scope='module')
def windows_box(layout, request, tmp_path_factory):
    if not layout:
        return request.getfixturevalue('compact')
    return build_box(tmp_path_factory, '--target', 'windows', *layout)


@pytest.fixture(scope='module')
def box(layout, request, tmp_path_factory):
    if layout:
        return request.getfixturevalue('linked_box')
    return build_box(tmp_path_factory, '--target', 'dos')


@pytest.fixture(scope='module')
def linked_box(tmp_path_factory):
    return build_box(tmp_path_factory, '--linked', '--target', 'dos')


def build_box(tmp_path_factory, *options):
    directory = tmp_path_factory.mktemp('twbox')
    subprocess.run(['node', ROOT/'tools/twbox.js', directory, '--all', *options], check=True,
                   env=dict(os.environ, AS='missing-as', LD='missing-ld'))
    return directory


@pytest.mark.parametrize('layout',[[],['--linked']],ids=['single','linked'])
def test_independent_targets(tmp_path, layout):
    # A minimal x64 checkout. No DOS sources, linker, adapter or assembler.
    for folder in ['bootstrap','compiler','src','examples/streams']:
        shutil.copytree(ROOT/folder,tmp_path/folder,ignore=shutil.ignore_patterns('backend'))
    backend = tmp_path/'compiler/backend'
    backend.mkdir()
    for source in ['x86_64.tw','app64.tw','pe64.tw','win64.tw']:
        shutil.copyfile(ROOT/'compiler/backend'/source,backend/source)
    tools = tmp_path/'tools'
    tools.mkdir()
    for script in ['twbox.js','resources.js','stream-images.js','area64.js']:
        shutil.copyfile(ROOT/'tools'/script,tools/script)

    def build(name, *options, status=0, script='twbox.js'):
        dest = tmp_path/name
        result = subprocess.run(['node',tools/script,dest,*options], cwd=tmp_path,
                                capture_output=True,text=True,timeout=30)
        assert result.returncode==status, result
        return dest, result

    full,_ = build('modern',*layout,'--all')
    assert not list(full.glob('*.exe')) and not list(full.glob('*.layout.json'))
    partial,failure = build('partial',*layout,'--all','--target','dos','--target','all',status=1)
    for name in ['twbox','true','false','echo','yes','cat','head','wc']:
        assert f'{name} (dos):' in failure.stderr
        for file in [Path(name),Path('windows')/(name+'.exe')]:
            assert (full/file).read_bytes() == (partial/file).read_bytes()
    assert not list(partial.glob('*.exe')) and not list(partial.glob('*.layout.json'))

    win,_ = build('win',*layout,'--target','windows')
    assert not (win/'twbox').exists()
    assert (win/'windows/twbox.exe').read_bytes()==(full/'windows/twbox.exe').read_bytes()
    # Take the Windows emitter out of this copy as well.
    (tmp_path/'compiler/backend/win64.tw').rename(tmp_path/'unavailable.tw')
    linux,_ = build('linux',*layout,'--target','linux')
    assert not (linux/'windows').exists()
    assert (linux/'twbox').read_bytes()==(full/'twbox').read_bytes()
    other,err = build('other',*layout,'--target','windows','--target','linux',status=1)
    assert 'twbox (windows):' in err.stderr
    assert (other/'twbox').read_bytes()==(linux/'twbox').read_bytes()
    assert not (other/'windows/twbox.exe').exists()
    if layout:
        _,report = build('sizes','--target','linux',script='resources.js')
        row = json.loads(report.stdout)['results']['twbox']
        assert row['elf']==(linux/'twbox').stat().st_size and 'dos' not in row and 'pe' not in row
    (tmp_path/'compiler/backend/x86_64.tw').rename(tmp_path/'unavailable-x64.tw')
    wasm,_ = build('wasm',*layout,'--wasm')
    assert not (wasm/'windows').exists() and not (wasm/'twbox').exists()
    assert (wasm/('MAIN.WAS' if layout else 'twbox.wasm')).read_bytes().startswith(b'\0asm')


@pytest.mark.binutils
@pytest.mark.parametrize('target',['windows','linux','dos'])
def test_assembled_adapters(tmp_path_factory, tmp_path, target):
    box = build_box(tmp_path_factory, '--target', target)
    subprocess.run(['node', ROOT/'tools/twbox.js', tmp_path, '--all','--reference','--target',target], check=True)
    for src in box.glob('*.tw'):
        name = src.stem
        if target=='windows':
            assert (box/'windows'/(name+'.exe')).read_bytes() == (tmp_path/'windows'/(name+'.exe')).read_bytes()
        elif target=='dos':
            # GNU pads the final paragraph with NOPs. Our MZ uses zeros.
            mz = (box/(name+'.exe')).read_bytes()
            ref = (tmp_path/(name+'.exe')).read_bytes()
            end = len(mz.rstrip(b'\0'))
            assert len(mz)==len(ref) and len(mz)-end<=16 and mz[:end]==ref[:end]
        else:
            # The compact ELF omits section headers. Compare all instructions
            # except the displacement to each linker's independently placed BSS.
            elf = (box/name).read_bytes()
            ref = (tmp_path/name).read_bytes()
            assert struct.unpack_from('<Q',ref,96)[0] == len(elf)
            # lea rsi,[rip+pages] follows argv setup. Check the full
            # instruction and resolve its disp32 against each RW segment.
            for image in (elf,ref):
                assert image[240:243]==bytes.fromhex("48 8d 35")
                entry = struct.unpack_from('<Q',image,24)[0]
                pages = struct.unpack_from('<Q',image,64+56+16)[0]
                assert entry+15+struct.unpack_from('<i',image,243)[0]==pages
            assert elf[232:243]==ref[232:243] and elf[247:]==ref[247:len(elf)]


def dos(path, tail, data=b'', limit=None, chunk=4096, files=None, fault=None, usage=None, layout=None, machine=None, reads=None):
    import unicorn as uc
    from unicorn import x86_const as reg
    image = path.read_bytes()
    h = struct.unpack_from('<14H', image)
    assert h[0] == 0x5a4d and h[3] == 0 and h[4] == 2
    assert 512*h[2] - (-h[1] % 512) == len(image)
    assert len(image)-32 + 16*h[5] == h[7]*16+h[8]
    assert len(tail) <= 126
    m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
    # Place the PSP above the observed 48 KiB DOS 2 resident footprint.
    # This models the same resident cost at 64 KiB, without booting DOS.
    base = 0x20000 if machine is None else 49152-23504+256
    stack = base+h[7]*16
    low = (base-256)//4096*4096
    top = machine or ((stack+h[8]+4095)//4096)*4096
    assert stack+h[8] <= top
    m.mem_map(low, top-low)
    m.mem_write(base, image[32:])
    # A DOS allocation need not start clean.
    m.mem_write(base+len(image)-32, b'\xa5'*(stack-base-len(image)+32))
    m.mem_write(base-128, bytes([len(tail)])+tail+b'\r')
    for r, value in [(reg.UC_X86_REG_CS, base//16), (reg.UC_X86_REG_SS, stack//16),
                     (reg.UC_X86_REG_SP, h[8]), (reg.UC_X86_REG_DS, base//16-16),
                     (reg.UC_X86_REG_ES, base//16-16)]:
        m.reg_write(r, value)
    streams = {0: data}
    positions = {0: 0}
    status = None
    outputs = {1: bytearray(), 2: bytearray()}

    # Start after the loader's zero fill. Track the highest addressed
    # byte per guest page, plus the stack depth observed on guest access.
    first = base+len(image)-32
    if layout is None:
        metadata = path.with_suffix('.layout.json')
        layout = json.loads(metadata.read_text()) if metadata.exists() else [65536]*((stack-first)//65536)
    assert sum(layout)==stack-first
    starts = [first+sum(layout[:i]) for i in range(len(layout))]
    if usage is not None:
        usage.update(pageEnds=[0]*len(layout), stack=0)
        def access(cpu, kind, addr, size, value, user):
            depth = h[8]-cpu.reg_read(reg.UC_X86_REG_SP)
            usage['stack'] = max(usage['stack'], depth)
            if usage['stack'] and first <= addr < stack and size:
                last = addr+size-1
                i = max(j for j,start in enumerate(starts) if addr>=start)
                assert last < starts[i]+layout[i]
                usage['pageEnds'][i] = max(usage['pageEnds'][i], last-starts[i]+1)
        m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, access)

    def interrupt(cpu, number, unused):
        nonlocal status
        assert number == 0x21, f"unexpected interrupt {number}"
        op = cpu.reg_read(reg.UC_X86_REG_AH)
        if op == 0x4c:
            status = cpu.reg_read(reg.UC_X86_REG_AL)
            cpu.emu_stop()
            return
        addr = cpu.reg_read(reg.UC_X86_REG_DS)*16+cpu.reg_read(reg.UC_X86_REG_DX)
        fd = cpu.reg_read(reg.UC_X86_REG_BX)
        size = cpu.reg_read(reg.UC_X86_REG_CX)
        if op != 0x3e:
            # In these fixtures each service provider has a frame/raw pair.
            raw = cpu.reg_read(reg.UC_X86_REG_DS)*16
            index = starts.index(raw)
            assert index%2 and raw <= addr < addr+size <= raw+layout[index]
        n = min(size, chunk)
        flags = cpu.reg_read(reg.UC_X86_REG_EFLAGS) & ~1
        if op == 0x3d:
            assert cpu.reg_read(reg.UC_X86_REG_AL) == 0
            assert addr+size < raw+layout[index]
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
            if reads is not None:
                reads.append(size)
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
        if usage is not None and op in (0x3f,0x40) and not (flags&1):
            access(cpu, None, addr, n, None, None)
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
def test_linux(tmp_path_factory, layout):
    box = build_box(tmp_path_factory, '--target', 'linux', *layout)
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


def test_windows_image(windows_box):
    box = windows_box
    import pefile
    for name in ['twbox', 'true', 'false', 'echo', 'yes', 'cat', 'head', 'wc']:
        with pefile.PE(str(box/'windows'/(name+'.exe'))) as pe:
            assert pe.FILE_HEADER.Machine == 0x8664
            assert pe.OPTIONAL_HEADER.Magic == 0x20b
            assert pe.OPTIONAL_HEADER.Subsystem == 3
            # The two 3 KiB programs exceed pefile's 50% zero-byte heuristic
            # because of PE padding. Check section extents and entry directly.
            image = (box/'windows'/(name+'.exe')).read_bytes()
            assert pe.OPTIONAL_HEADER.AddressOfEntryPoint == pe.sections[-1].VirtualAddress
            assert pe.sections[-1].IMAGE_SCN_MEM_EXECUTE
            for section in pe.sections:
                assert 0 < section.Misc_VirtualSize <= section.SizeOfRawData
                assert section.PointerToRawData+section.SizeOfRawData <= len(image)
            assert not [w for w in pe.get_warnings() if not w.startswith('Byte 0x00 makes up ')]
            assert {e.dll.lower() for e in pe.DIRECTORY_ENTRY_IMPORT} == {b'kernel32.dll', b'shell32.dll'}
            assert all(not (s.IMAGE_SCN_MEM_EXECUTE and s.IMAGE_SCN_MEM_WRITE) for s in pe.sections)


@pytest.mark.skipif(sys.platform != 'win32', reason='native Windows PE')
def test_windows(windows_box, tmp_path):
    box = windows_box
    import os
    env = dict(os.environ, PATH='')
    name = 'a\u00e7\u00e3o \u65e5\u672c \U0001f30d.txt'
    other = 'two words'
    data = bytes(range(256))*8192 + b'last\x1a\r\n'
    (tmp_path/name).write_bytes(data)
    (tmp_path/other).write_bytes(b'first\r\nnext\n')
    args = ['a b', '', 'c"d', 'trailing slash\\', name]
    cases = [
        (['true'], b'', 0, b'', b''),
        (['false'], b'', 1, b'', b''),
        (['echo', *args], b'', 0, (' '.join(args)+'\n').encode(), b''),
        (['cat'], data, 0, data, b''),
        (['cat', name, '-', other], b'\x00', 0, data+b'\x00first\r\nnext\n', b''),
        (['cat', 'missing', other], b'', 1, b'first\r\nnext\n', b'twbox: missing: input error\n'),
        (['head', '-n', '1', other], b'', 0, b'first\r\n', b''),
        (['wc', '-c', name], b'', 0, f'{len(data)} {name}\n'.encode(), b''),
        (['wc', '-x'], b'', 2, b'', b'twbox: invalid arguments\n'),
    ]
    folder = box/'windows'
    for args, stdin, status, out, err in cases:
        for cmd in [[folder/'twbox.exe', *args], [folder/(args[0]+'.exe'), *args[1:]]]:
            r = subprocess.run(cmd, cwd=tmp_path, input=stdin, capture_output=True, env=env, timeout=10)
            assert r.returncode == status and r.stderr == err and r.stdout == out, (cmd, r.returncode, r.stderr)

    # A real producer and consumer, including early pipe closure by head.
    for prefix in [[], [folder/'twbox.exe']]:
        def command(name, *args):
            return prefix+[name if prefix else folder/(name+'.exe'), *args]
        with subprocess.Popen(command('yes', name), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env) as producer:
            try:
                r = subprocess.run(command('head', '-n', '3'), stdin=producer.stdout,
                                   capture_output=True, timeout=5, env=env, check=True)
                assert r.stdout == ((name+'\n')*3).encode() and not r.stderr
                producer.stdout.close()
                producer.wait(timeout=5)
            finally:
                if producer.poll() is None:
                    producer.kill()


def test_wasm_stream_cli(tmp_path_factory, layout, tmp_path):
    box = build_box(tmp_path_factory, '--wasm', *layout)
    cli = ['node', ROOT/'runtime/streams.js']
    if (box/'WATIO.WAS').exists():
        cli.extend(['--units',box/'WATIO.WAS',box/'MAIN.WAS','--'])
    else:
        cli.append(box/'twbox.wasm')
    data = tmp_path/'bytes.bin'
    data.write_bytes(bytes(range(256))*17)
    assert subprocess.check_output([*cli,'cat',data]) == data.read_bytes()


def test_windows_stream_link(compact, tmp_path):
    box = compact
    output = tmp_path/'standalone.exe'
    cli = ['node', ROOT/'tw.js', 'build', 'windows']
    subprocess.run([*cli, box/'twbox.tw', '-o', output], check=True)
    expected = (box/'windows/twbox.exe').read_bytes()
    assert output.read_bytes() == expected
    # Same physical area32 arguments, incompatible source signature.
    bad = tmp_path/'bad.tw'
    bad.write_text('frames area32 import "platform" "readFile" fn wrong(p:i32,n:i32)->i32 '
                   'export fn run(n:i32)->i32{return wrong(0,n)}')
    r = subprocess.run([*cli, bad, '-o', output], capture_output=True)
    assert r.returncode and b'Invalid platform signature' in r.stderr
    assert output.read_bytes() == expected


@pytest.mark.skipif(sys.platform != 'win32' or platform.machine().lower() not in ('amd64','x86_64'),
                    reason='native Windows x64 tools')
def test_native_windows_streams(windows_box, tmp_path):
    box = windows_box
    # Only the seed and independent assembly oracle need the development host.
    seed = tmp_path/'twc.exe'
    subprocess.run(['node', ROOT/'tw.js', 'host', 'windows', '-o', seed], check=True)
    shell = shutil.which('pwsh') or shutil.which('powershell')
    tw, make = tmp_path/'tw.exe', tmp_path/'twmake.exe'
    src, out = tmp_path/'joined.tw', tmp_path/'native.exe'
    cache = tmp_path/'cache'
    cache.mkdir()

    def invoke(*args, success=True):
        r = subprocess.run(args, env=dict(os.environ, PATH=''), cwd=ROOT,
                           capture_output=True, timeout=60)
        assert (r.returncode == 0) == success, (args, r.returncode, r.stderr)
        return r.stdout

    for dest, flag in [(tw,'-Tw'), (make,'-TwMake')]:
        invoke(shell, '-NoProfile', '-File', ROOT/'tools/rebuild-windows.ps1', seed, dest, flag)
    linked = (box/'WATIO.WAS').exists()
    libraries = ['WATIO=src/libwat/stdio.tw'] if linked else []
    invoke(shell, '-NoProfile', '-File', ROOT/'tools/join-twbox.ps1', src,
           *(['-Linked'] if linked else []))
    assert src.read_bytes() == (box/'twbox.tw').read_bytes()
    wasm = tmp_path/'box.wasm'
    invoke(tw, 'compile', src, '-o', wasm)
    assert wasm.read_bytes() == (box/('MAIN.WAS' if linked else 'twbox.wasm')).read_bytes()
    invoke(tw, 'run', src, success=False)
    for name in ['echo','cat','head','wc','yes','twbox']:
        unit = src if name=='twbox' else box/(name+'.tw')
        expected = (box/'windows'/(name+'.exe')).read_bytes()
        commands = [(make,out,*libraries,f'MAIN={unit}')]
        if not linked:
            commands.append((tw,'build',unit,'-o',out))
        for command in commands:
            invoke(*command)
            assert out.read_bytes() == expected
    command = (make,'--cache',cache,out,*libraries,f'MAIN={src}')
    invoke(*command)
    timestamp = out.stat().st_mtime_ns
    invoke(*command)
    assert out.stat().st_mtime_ns == timestamp
    data = tmp_path/'a\u00e7\u00e3o.bin'
    data.write_bytes(bytes(range(256))*33)
    assert invoke(out,'cat',data) == data.read_bytes()
    for old, new in [('platform','external'), ('readFile','notAFile'),
                     ('handle:i32','handle:u32'), ('p:i32,n:i32,handle:i32','p:i32,n:i32'),
                     ('run(n:i32)', 'run(n:u32)')]:
        # The unused import still has to satisfy its declared contract.
        text = 'frames area32 auto\nimport "platform" "readFile" fn f(p:i32,n:i32,handle:i32)->i32\n'
        text += 'export fn run(n:i32)->i32{return 0}'
        src.write_text(text.replace(old,new))
        for bad in [(tw,'build',src,'-o',out), (make,out,f'MAIN={src}'), command]:
            invoke(*bad, success=False)
            assert out.read_bytes() == expected


def test_dos_stream_graph(tmp_path):
    env = dict(os.environ, AS='missing-as', LD='missing-ld')
    subprocess.run(['node', ROOT/'tw.js','build',tmp_path],env=env,check=True)
    for name in ('PRINT','MAIN'):
        source = ROOT/'examples/streams'/(name.lower()+'.tw')
        subprocess.run(['node', ROOT/'tw.js','compile',source,'-o',tmp_path/(name+'.WAS'),
                        '--unit',name],env=env,check=True)
    app = tmp_path/'reverse.exe'
    image = subprocess.check_output(
        ['node',ROOT/'tools/link.js','near.wasm','17','--dos-streams'],
        cwd=tmp_path,env=env,input=b'PRINT\r\nMAIN\r\n')
    app.write_bytes(image)
    layout = [16,65536,16,65536]
    assert struct.unpack_from('<H',image,10)[0] == sum(layout)//16+256
    assert dos(app,b' first "second word"',layout=layout)==(0,b'second word\nfirst\n',b'')
    assert dos(app,b' first',layout=layout)==(2,b'',b'')


@pytest.mark.parametrize('target',['dos','native'])
def test_resource_profiles(tmp_path,target):
    opts = ['--target','dos'] if target=='dos' else []
    report = json.loads(subprocess.check_output(['node',ROOT/'tools/resources.js',tmp_path,*opts],cwd=ROOT))
    rows = report['results']
    assert rows['newline']['services']==['write']
    for key in (['wasm','dos'] if target=='dos' else ['wasm','elf','pe']):
        assert rows['newline'][key]<rows['double'][key]<rows['twbox'][key]
    for name,tail,data,expected in [
        ('newline', b'', b'', b'\n'),
        ('double', b' 2147483647', b'', b'4294967294\n'),
        ('twbox', b' wc -c', b'x'*8193, b'8193\n')
    ]:
        row = rows[name]
        folder = tmp_path/name
        if target=='native':
            assert row['x64Pages']==3
            assert 'dos' not in row and not (folder/'dos.exe').exists()
            if sys.platform not in ('win32','linux') or platform.machine().lower() not in ('amd64','x86_64'):
                pytest.skip('requires a native x64 host')
            exe = folder/('windows.exe' if sys.platform=='win32' else 'linux')
            assert subprocess.check_output([exe,*tail.decode().split()],input=data)==expected
            continue
        assert row['dosBytes']==sum(row['dosLayout'])
        assert row['dosProcess']==row['dos']-32+row['dosBytes']+4096+256
        assert row['dosProcess']<=23504+16384
        assert row['dosLayout']==dict(newline=[32,16,16], double=[48,512,32],
                                      twbox=[48,512,128])[name]
        usage = {}
        assert dos(folder/'dos.exe', tail, data, usage=usage, layout=row["dosLayout"])==(0,expected,b'')
        assert 0<usage['stack']<4096
        assert 0<usage['pageEnds'][1]<=row['dosLayout'][1]
        assert all(usage['pageEnds'])
        print(name,row,usage)
        runtime = ['node',ROOT/'runtime/streams.js','--units',folder/'WATIO.WAS',folder/'MAIN.WAS','--']
        assert subprocess.check_output([*runtime,*tail.decode().split()],input=data)==expected
        if name=='twbox':
            for args,stdin in [
                (['echo','x'*120], b''),
                (['head','-n','2'], b'a'*4095+b'\nsecond\nthird\n'),
                (['wc'], b'abc '*1023+b'longword\n'*1000),
                (['wc','-x'], b'')
            ]:
                ref = subprocess.run([*runtime,*args],input=stdin,capture_output=True,timeout=10)
                tail = (' '+' '.join(args)).encode()
                assert dos(folder/'dos.exe',tail,stdin,layout=row['dosLayout']) == (
                    ref.returncode,ref.stdout,ref.stderr)


def test_dos_one_page_bounds(tmp_path):
    subprocess.run(['node',ROOT/'tw.js','build',tmp_path],check=True)
    for off in (65532,65533,65536):
        src = tmp_path/'main.tw'
        src.write_text(f"""memory 1 1 export fn run(n:i32)->i32 {{
            let p = n+{off}
            store32(p,40)
            return load32(p)+memsize()+memgrow(0)
        }}""")
        subprocess.run(['node',ROOT/'tw.js','compile',src,'-o',tmp_path/'MAIN.WAS','--unit','MAIN'],check=True)
        image = subprocess.check_output(['node',ROOT/'tools/link.js','near.wasm','17','--dos-streams'],
                                        cwd=tmp_path,input=b'MAIN\n')
        assert struct.unpack_from('<H',image,10)[0]==4096+256
        app = tmp_path/'one.exe'
        app.write_bytes(image)
        if off==65532:
            assert dos(app,b'')==(42,b'',b'')
        else:
            with pytest.raises(AssertionError,match='unexpected interrupt 3'):
                dos(app,b'')


def test_dos_packed_boundary(tmp_path):
    subprocess.run(['node',ROOT/'tw.js','build',tmp_path],check=True)
    src = tmp_path/'main.tw'
    src.write_text("""memory 2 2 export fn run(n:i32)->i32 {
        let old = load32(65535)
        store32(65535,38)
        return old+load32(65535)+memsize()+memgrow(0)
    }""")
    subprocess.run(['node',ROOT/'tw.js','compile',src,'-o',tmp_path/'MAIN.WAS','--unit','MAIN'],check=True)
    image = subprocess.check_output(['node',ROOT/'tools/link.js','near.wasm','17','--dos-streams'],
                                    cwd=tmp_path,input=b'MAIN\n')
    app = tmp_path/'packed.exe'
    app.write_bytes(image)
    assert dos(app,b'',layout=[65536,16])==(42,b'',b'')


def test_dos_small_machine(linked_box):
    box = linked_box
    path = b'p'*120
    data = b'ab ' * 2048 + b'c\n'
    assert dos(box/'twbox.exe', b' cat '+path, files={path:data}, machine=65536)==(0,data,b'')
    assert dos(box/'twbox.exe', b' wc -w', data, machine=65536)==(0,b'2049\n',b'')


@pytest.mark.recovery48
def test_dos_recovery_applets(linked_box):
    box = linked_box
    data = b'ab ' * 2048 + b'c\n'
    for command,args,status,out in [('true',b'',0,b''), ('false',b'',1,b''),
                                    ('echo',b' hello',0,b'hello\n'),
                                    ('cat',b'',0,data), ('head',b' -n 1',0,data)]:
        assert dos(box/(command+'.exe'),args,data,machine=49152)==(status,out,b'')
    assert dos(box/'yes.exe',b'',limit=4,machine=49152)==(1,b'y\ny\n',b'twbox: I/O error\n')


@pytest.mark.parametrize('capacity',[61,257,512,4096])
def test_dos_workspace(tmp_path,capacity):
    subprocess.run(['node',ROOT/'tools/twbox.js',tmp_path,'--linked','--dos-buffer',str(capacity)],check=True)
    app = tmp_path/'twbox.exe'
    layout = json.loads(app.with_suffix('.layout.json').read_text())
    assert layout == [48, (capacity+15)//16*16, 128]
    reads = []
    data = bytes(range(256))*32
    assert dos(app,b' cat',data,reads=reads)==(0,data,b'')
    assert reads == [capacity]*((len(data)+capacity-1)//capacity+1)
    assert dos(app,b' wc -c',data)==(0,b'8192\n',b'')
    if capacity==61:
        usage = (2,b'',b'twbox: invalid arguments\n')
        assert dos(app,b' cat a',files={b'a':data})==usage
        assert dos(app,b' yes '+b'x'*61,limit=70)==usage
        assert dos(app,b' echo '+b'x'*62)==usage
    else:
        path = b'p'*110
        assert dos(app,b' wc -c '+path,files={path:data})==(0,b'8192 '+path+b'\n',b'')
