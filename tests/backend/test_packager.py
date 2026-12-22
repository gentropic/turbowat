"""E12 DOS packaging, including exact file-page and memory boundaries."""
import os
import shutil
import struct
import subprocess

import pytest

from check import MASK, ROOT
from dos06 import image
from test05 import host, input_memory, js

pytestmark = pytest.mark.backend


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    out = tmp_path_factory.mktemp("e11")
    subprocess.run(["node", ROOT/"tools/build11.js", out], check=True)
    return out


@pytest.mark.binutils
def test_packager_reference(tools):
    for tool in ("AS", "LD"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool}")
    for name, exe in [("module", "TWC"), ("emit86", "TWE"), ("pack86", "TWP")]:
        raw = (tools/f"{name}.bin").read_bytes()
        assert (tools/f"{exe}.EXE").read_bytes() == image(raw, command_tail=True)


@pytest.mark.parametrize("n", [1, 6, 7, 278, 279, 294, 295, 65318])
def test_packager_boundaries(tools, n):
    raw = bytes(i % 251 for i in range(n))
    size = (218+n+15) & -16
    # Put output first to also exercise a nonstandard layout.
    mem = input_memory(raw, base=65548, out=12, cap=size)
    status, after = host(js(tools/"pack86.wasm"), n, mem)
    assert status == size
    assert after[:12] == mem[:12] and after[12+size:] == mem[12+size:]
    exe = after[12:12+size]
    pages = (size-32)//16
    assert struct.unpack("<16H", exe[:32]) == (
        0x5a4d, size % 512, (size+511)//512, 0, 2, 0x2400, 0x2400,
        pages+0x2000, 0x4000, 0, 0, 0, 28, 0, 0, 0,
    )
    assert int.from_bytes(exe[36:38], "little") == pages
    assert exe[218:] == raw + bytes(size-218-n)


@pytest.mark.parametrize("src,n,out,cap,error", [
    (12, 0, 65536, 65536, 1), (12, -1, 65536, 65536, 1),
    (12, 1, 65536, 223, 2), (12, 65319, 65536, 65536, 2),
    (11, 1, 65536, 65536, 1), (4096, 1, 11, 192, 1),
    (4096, 2, 4097, 192, 1), (4096, 1, 3905, 192, 1),
    (12, 1, 65537, 65536, 1), (131071, 2, 12, 192, 1),
    (131073, 1, 12, 224, 1), (12, 1, 131073, 0, 1),
    (12, 2147483647, 65536, 65536, 1), (4096, 1, 65536, 0xffffffff, 1),
])
def test_packager_rejects_without_writes(tools, src, n, out, cap, error):
    mem = input_memory(b"", base=src, out=out, cap=cap)
    assert host(js(tools/"pack86.wasm"), n, mem) == ((-error & MASK), mem)
