"""TW0 stays separate from production recovery. Exercise its complete seed path."""
from pathlib import Path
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
