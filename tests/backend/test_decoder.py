import os
import shutil
import subprocess
import sys

import pytest

from check import ROOT
from dos06 import image
from oracle07 import oracle

pytestmark = pytest.mark.backend
FIXTURES = ROOT / "tests/fixtures"
BOOT = ROOT / "bootstrap"


@pytest.mark.wasm
def test_mutations():
    subprocess.run(["node", ROOT / "tests/backend/mutate07.js"], check=True)


@pytest.mark.parametrize("name,report", [("module", "frontend"), ("decode", "decoder")])
def test_report(name, report):
    data = (BOOT / f"{name}.wasm").read_bytes()
    output = subprocess.check_output(["node", ROOT / "tools/decode.js"], input=data)
    assert output == (FIXTURES / f"{report}.rpt").read_bytes()


@pytest.mark.wabt
@pytest.mark.parametrize("name", ["module", "decode"])
def test_wabt(name, tmp_path, monkeypatch):
    if not shutil.which(os.getenv("OBJDUMP_WASM", "wasm-objdump")):
        pytest.skip("set OBJDUMP_WASM to wasm-objdump")
    monkeypatch.chdir(tmp_path)
    data = (BOOT / f"{name}.wasm").read_bytes()
    expected, _, _ = oracle(data)
    assert subprocess.check_output(["node", ROOT / "tools/decode.js"], input=data) == expected


@pytest.mark.parametrize("mode", ["86", "86c", "86d"])
@pytest.mark.parametrize("name", ["module", "decode"])
def test_8086(name, mode):
    # Keep Unicorn's native memory mapping outside pytest's Windows fault handler.
    subprocess.run([sys.executable, ROOT / "tests/native/compare.py", name, mode], check=True)


@pytest.mark.binutils
@pytest.mark.parametrize("name,exe", [("module", "TWC"), ("decode", "TWD")])
def test_dos_image(name, exe):
    for tool in ("AS", "LD"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool} to GNU ELF binutils")
    assert image((FIXTURES / f"{name}86d.bin").read_bytes()) == (BOOT / f"{exe}.EXE").read_bytes()
