"""Compare the return value and both memory pages for one trusted 8086 image."""
import sys

from check import ROOT, xt
from test05 import host, input_memory


def compare(name, mode):
    if name not in ("module", "decode") or mode not in ("86", "86c", "86d"):
        raise ValueError("unknown fixture")
    source = "tests/fixtures/boundary.wasm" if name == "decode" else "examples/sum.tw"
    data = (ROOT / source).read_bytes()
    memory = input_memory(data)
    wasm = ROOT / "bootstrap" / f"{name}.wasm"
    expected = host(["node", ROOT / "tools/runner.js", wasm], len(data), memory)
    blob = (ROOT / "tests/fixtures" / f"{name}{mode}.bin").read_bytes()
    if xt(blob, len(data), memory) != expected:
        raise AssertionError((name, mode))


if __name__ == "__main__":
    compare(*sys.argv[1:])
