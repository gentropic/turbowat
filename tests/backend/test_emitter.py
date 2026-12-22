import os
import shutil
import subprocess
import sys

import pytest

from check import ROOT
from build10 import build

pytestmark = pytest.mark.backend


def test_emitter_boundaries():
    subprocess.run(['node', 'tests/backend/emit86.js'], cwd=ROOT, check=True)


@pytest.mark.binutils
def test_emitter_bootstrap(tmp_path):
    for tool in ("AS", "LD"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool} to GNU ELF binutils")
    build(tmp_path)
    assert (tmp_path/'module.wasm').read_bytes() == (ROOT/'bootstrap/module.wasm').read_bytes()
    assert (tmp_path/'module.bin').read_bytes() == (ROOT/'tests/fixtures/module86.bin').read_bytes()
    for name, exe in [('module', 'TWC.EXE'), ('emit86', 'TWE.EXE')]:
        raw = (tmp_path/f'{name}.bin').read_bytes()
        assert raw in (tmp_path/exe).read_bytes()


@pytest.mark.parametrize("suite", ["test08", "test09", "test10", "test12", "test27"])
def test_emitted_code(suite):
    subprocess.run([sys.executable, ROOT/f'tests/native/{suite}.py', '--portable'], check=True)


@pytest.mark.parametrize("data,status", [(b'bad', 3), (bytes(61441), 254)])
def test_no_partial_output(data, status):
    p = subprocess.run(['node', ROOT/'tools/emit86.js'], input=data, capture_output=True)
    assert p.returncode == status and not p.stdout


@pytest.mark.parametrize("args", [["-OZ"], ["-Os", "-O0"], ["-O9"]])
def test_invalid_emitter_option(args):
    result = subprocess.run(["node", ROOT/"tools/emit86.js", *args],
                            input=(ROOT/"bootstrap/module.wasm").read_bytes(), capture_output=True)
    assert result.returncode == 13 and not result.stdout
