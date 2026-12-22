import subprocess

import pytest

from check import ROOT

pytestmark = pytest.mark.wasm


def compile_tw(source, *args):
    return subprocess.check_output(["node", ROOT / "tools/twc.js", *args], input=source)


def test_fixed_point(tmp_path):
    source = (ROOT / "src/frontend/module.tw").read_bytes()
    first = tmp_path / "first.wasm"
    first.write_bytes(compile_tw(source))
    assert first.read_bytes() == (ROOT / "bootstrap/module.wasm").read_bytes()
    assert compile_tw(source, first) == first.read_bytes()


@pytest.mark.parametrize("name", ["lexer", "expr", "body", "decode"])
def test_reference(name):
    source = "src/backend" if name == "decode" else "src/frontend"
    reference = "bootstrap" if name == "decode" else "tests/fixtures"
    assert compile_tw((ROOT / source / f"{name}.tw").read_bytes()) == (
        ROOT / reference / f"{name}.wasm"
    ).read_bytes()


def test_sum():
    wasm = compile_tw((ROOT / "examples/sum.tw").read_bytes())
    script = """
    const mod = new WebAssembly.Module(require('fs').readFileSync(0));
    console.log(new WebAssembly.Instance(mod).exports.run(12));
    """
    assert subprocess.check_output(["node", "-e", script], input=wasm).strip() == b"144"
