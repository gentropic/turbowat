"""Check the timer and payload without requiring a private 86Box installation."""
import os
import shutil
import struct
import subprocess

import pytest

from dos06 import ROOT, image
from dosbox import dosbox
from build19 import probe


@pytest.mark.dos
@pytest.mark.binutils
def test_xt_memory_probe(tmp_path):
    for tool in ("AS", "LD", "DOSBOX"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool}")
    (tmp_path/"MEM.COM").write_bytes(probe())
    (tmp_path/"TEST.BAT").write_bytes(b"@echo off\r\nMEM.COM >RAM.BIN\r\nexit\r\n")
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    subprocess.run([*dosbox(), "-c", f'mount c "{tmp_path}"', "-c", "c:", "-c", "test.bat"],
                   env=env, check=True, capture_output=True, timeout=30)
    kib, paragraphs = struct.unpack("<HH", (tmp_path/"RAM.BIN").read_bytes())
    assert 0 < paragraphs*16 < kib*1024


@pytest.mark.dos
@pytest.mark.binutils
@pytest.mark.parametrize("mode", ["86c", "86d"])
def test_timed_compiler(mode, tmp_path):
    for tool in ("AS", "LD", "DOSBOX"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool}")
    raw = (ROOT / f"tests/fixtures/module{mode}.bin").read_bytes()
    exe = image(raw, bench=True)
    assert raw in exe
    (tmp_path / "BENCH.EXE").write_bytes(exe)
    shutil.copyfile(ROOT / "src/frontend/module.tw", tmp_path / "MODULE.TW")
    (tmp_path / "TEST.BAT").write_bytes(
        b"@echo off\r\nbench < module.tw > out.was\r\n"
        b"if errorlevel 1 goto end\r\necho ok>ok.txt\r\n:end\r\nexit\r\n"
    )
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    subprocess.run(
        [*dosbox(), "-c", f'mount c "{tmp_path}"', "-c", "c:", "-c", "cycles 10000",
         "-c", "test.bat"],
        env=env, check=True, capture_output=True, timeout=60,
    )
    assert (tmp_path / "OK.TXT").exists()
    assert (tmp_path / "OUT.WAS").read_bytes() == (ROOT / "bootstrap/module.wasm").read_bytes()
    start, end = struct.unpack("<II", (tmp_path / "CLOCK.BIN").read_bytes())
    assert 0 < (end - start) % 0x1800B0 < 60 * 19
