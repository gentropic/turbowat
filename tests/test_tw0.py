"""TW0 stays separate from production recovery. Exercise its complete seed path."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.backend
@pytest.mark.binutils
def test_tw0(tmp_path):
    subprocess.run([sys.executable, ROOT/'experiments/tw0/run.py', 'all', '--out', tmp_path],
                   cwd=ROOT, check=True)
    for profile in ('tiny', 'base', 'dense'):
        folder = tmp_path/profile
        core = (folder/'core.bin').read_bytes()
        listing = (folder/'core.txt').read_text().splitlines()
        rebuilt = bytearray()
        for line in listing[1:]:
            offset, *row, check = line.split()
            assert int(offset, 16) == len(rebuilt)
            data = bytes.fromhex(' '.join(row))
            assert sum(data) % 256 == int(check, 16)
            rebuilt.extend(data)
        assert rebuilt == core
        assert len(core) <= 256
    assert (tmp_path/'dense/module.tw0').stat().st_size < (ROOT/'bootstrap/module.wasm').stat().st_size


TW0 = ROOT/'experiments/tw0'


@pytest.fixture(scope='module')
def console_kit(tmp_path_factory):
    kit = tmp_path_factory.mktemp('tw0')
    subprocess.run([sys.executable, TW0/'build_console.py', kit], cwd=ROOT, check=True)
    assert (kit/'core.bin').stat().st_size < 256
    return kit


def session(kit, lines):
    return subprocess.check_output([sys.executable, TW0/'console.py', kit],
                                   input=lines, cwd=ROOT, timeout=60)


@pytest.mark.backend
@pytest.mark.binutils
def test_console_rebuild(console_kit, tmp_path):
    kit = console_kit
    for name in ['second', 'third']:
        child = tmp_path/name
        subprocess.run([sys.executable, TW0/'console.py', kit, '--rebuild', child],
                       check=True, cwd=ROOT, timeout=120)
        for image in ('core.bin', 'bridge.tw0', 'translate.tw0', 'console.tw0'):
            assert (child/image).read_bytes() == (console_kit/image).read_bytes()
        kit = child
    check_console_wasm(kit)


def check_console_wasm(kit):
    # Independently compile the same sources under V8 and validate every module.
    subprocess.run(['node', '-e', """
        const {filter} = require('./compiler');
        const read = require('fs').readFileSync;
        const seed = read('bootstrap/module.wasm');
        const bridge = filter(seed, read('bootstrap/bridge.tw'));
        for (const name of ['bridge','translate','console']) {
            const folder = name === 'bridge' ? 'bootstrap/' : 'experiments/tw0/';
            const actual = read(process.argv[1]+'/'+name+'.wasm');
            new WebAssembly.Module(actual);
            require('assert').deepStrictEqual(actual, filter(bridge, read(folder+name+'.tw')));
        }
    """, kit], cwd=ROOT, check=True)


@pytest.mark.backend
@pytest.mark.binutils
def test_console_edit_and_run(console_kit):
    output = session(console_kit, b"""export fn run(n:i32) -> i32 {
mistake
}
:run
:set 2 return n*2
:list
:build
:run 21
:set 2 return n
:run -2147483648
:run 2147483647
:run 2147483648
:set 2
:list
:undo
return 123
}
:run
:new
import "tw0" "in" fn read() -> i32
import "tw0" "out" fn write(c:i32) -> i32
export fn run(n:i32) -> i32 {
let c = write(read())
let z = read()
return c+n
}
:run 1
A
:new
export fn run(n:i32) -> i32 { let x = load32(123) store32(123,8) return x }
:run
:run
:quit
""")
    assert b'err ' in output and b' @ ' in output
    assert b'{\nreturn n*2\n}\n' in output
    assert b' Wasm, ' in output and b' TW0\n> = 42\n' in output
    assert b'= -2147483648\n> = 2147483647\n> i32?' in output
    assert b'{\n}\n' in output and b'= 123\n' in output
    assert b'A= 66\n' in output and output.endswith(b'= 0\n> = 0\n> ')


@pytest.mark.backend
@pytest.mark.binutils
def test_console_boundary_and_errors(console_kit):
    output = session(console_kit, b'x'*61440 + b'\n' + b"""export fn run(n:i32) -> i32 { return n }
:run -29
:new
export fn wrong(n:i32) -> i32 { return n }
:build
:new
import "tw0" "bad" fn bad(c:i32) -> i32
export fn run(n:i32) -> i32 { return bad(n) }
:run
:new
export fn run(n:i32) -> i32 { return n+1 }
:run 9
""")
    assert b'full\n' in output and b'= -29\n' in output
    assert output.count(b'link ') == 2
    assert output.endswith(b'= 10\n> ')


@pytest.mark.backend
@pytest.mark.binutils
def test_console_files(console_kit, tmp_path):
    cmd = [sys.executable, TW0/'console.py', console_kit]
    source = tmp_path/'answer.tw'
    body = b'export fn run(n:i32) -> i32 { return n+1 }\n'
    subprocess.run([*cmd, '--save', source], input=body+b':quit\n', check=True)
    assert source.read_bytes() == body
    assert subprocess.run([*cmd, '--save', source], input=b':quit\n').returncode
    assert source.read_bytes() == body
    output = subprocess.check_output([*cmd, '--load', source], input=b':run 41\n:quit\n')
    assert b'= 42\n' in output
    dest = tmp_path/'out'
    subprocess.run([*cmd, '--load', source, '--emit', dest], check=True)
    assert (dest/'answer.tw0').stat().st_size
    subprocess.run(['node', '-e', """
        const mod = new WebAssembly.Module(require('fs').readFileSync(process.argv[1]));
        require('assert').strictEqual(new WebAssembly.Instance(mod).exports.run(41), 42);
    """, dest/'answer.wasm'], check=True)



def run_diagnostic_386(core, boot):
    """Use the same initial RAM, terminal bytes and entry argument on the 386."""
    import unicorn as uc
    from unicorn import x86_const as x86

    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
    cpu.mem_map(0, len(boot))
    cpu.mem_write(0, boot)
    cpu.mem_write(0, core)
    for reg, value in [('EBX', 2), ('ESI', 0x4000), ('EDI', 0x10000), ('ESP', len(boot)-12)]:
        cpu.reg_write(getattr(x86, 'UC_X86_REG_'+reg), value)
    rx = iter([90, 0xffffffff])
    tx = bytearray()
    cpu.hook_add(uc.UC_HOOK_INSN, lambda *_: next(rx), None, 1, 0, x86.UC_X86_INS_IN)
    cpu.hook_add(uc.UC_HOOK_INSN, lambda m, p, w, v, c: tx.append(v),
                 None, 1, 0, x86.UC_X86_INS_OUT)
    cpu.emu_start(0, len(core), timeout=5_000_000)
    assert tx == b'Z'
    assert cpu.reg_read(x86.UC_X86_REG_ESP) == len(boot)
    assert cpu.reg_read(x86.UC_X86_REG_ECX) == 0
    return cpu.mem_read(0x10000, 260)


@pytest.mark.backend
@pytest.mark.binutils
@pytest.mark.parametrize('ops', [12, 16, 4])
def test_tw0_cpu_port(console_kit, tmp_path, ops):
    cc = os.getenv('CC') or shutil.which('clang') or shutil.which('cc')
    if not cc:
        pytest.skip('C99 compiler needed for the reference CPU')
    cpu = tmp_path/('twelve.exe' if os.name == 'nt' else 'twelve')
    subprocess.run([cc, '-std=c99', '-O3', f'-DOPS={ops}', TW0/'twelve.c', '-o', cpu], check=True)
    out = tmp_path/'machine'
    subprocess.run([sys.executable, TW0/'twelve.py', console_kit, out, '--ops', str(ops), '--verify', cpu],
                   check=True, timeout=300)
    if ops == 16:
        core = (out/'core16.bin').read_bytes()
        sector = (out/'core16.sector').read_bytes()
        assert len(core) <= 512
        assert sector == core.ljust(512, b'\0') == (out/'boot.img').read_bytes()[:512]
    check_console_wasm(out/'verification/third')
    assert (out/'boot.img').read_bytes() == (out/'verification/rebuilt.img').read_bytes()
    diag = out/'diagnostic.img'
    dump = tmp_path/'ram.img'
    assert subprocess.check_output([cpu, diag, dump], input=b'Z', timeout=10) == b'Z'
    baseline = run_diagnostic_386((console_kit/'core.bin').read_bytes(), diag.read_bytes())
    assert dump.read_bytes()[0x10000:0x10000+260] == baseline
    # Byte I/O includes all values. In particular, 255 is distinct from EOF.
    assert subprocess.check_output([cpu, diag], input=b'\xff', timeout=10) == b'\xff'
    for text in [b':run\n:quit\n', b'export fn run(n:i32) -> i32 { return n }\n:run -2147483648\n:quit\n']:
        assert subprocess.check_output([cpu, out/'boot.img'], input=text, timeout=10) == session(console_kit, text)
    bad = tmp_path/'bad.img'
    # The 16-op CPU has no unused high nibble. Give it an invalid register.
    first = {4: b'\x20\x00', 12: b'\xc0', 16: b'\xc0\x10'}[ops]
    bad.write_bytes(first.ljust(524288, b'\0'))
    rejected = subprocess.run([cpu, bad], capture_output=True, timeout=10)
    error = b'invalid register' if ops == 16 else b'undefined opcode'
    assert rejected.returncode and error in rejected.stderr
