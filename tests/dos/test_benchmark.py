"""Check the timer and payload without requiring a private 86Box installation."""
import os
import shutil
import struct
import sys
import subprocess

import pytest

from dos06 import ROOT, image
from dosbox import dosbox
from build19 import probe
from build18 import loader


@pytest.mark.binutils
def test_dos2_code_slot():
    for tool in ("AS", "LD"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool}")
    normal = loader('C', 4)
    small = loader('C', 4, small_code=True)
    assert len(normal) == len(small)
    # MZ min/max extra paragraphs and initial SS all move by one KiB.
    for offset in (10, 12, 14):
        assert struct.unpack_from('<H', normal, offset)[0] - struct.unpack_from('<H', small, offset)[0] == 64
    assert struct.unpack_from('<H', small, 16)[0] == 1024
    assert 256 + len(small) - 32 + 16 * struct.unpack_from('<H', small, 10)[0] <= 23504


@pytest.mark.dos
@pytest.mark.binutils
@pytest.mark.parametrize("version", [False, True])
def test_xt_memory_probe(tmp_path, version):
    for tool in ("AS", "LD", "DOSBOX"):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f"set {tool}")
    (tmp_path/"MEM.COM").write_bytes(probe(version=version))
    (tmp_path/"TEST.BAT").write_bytes(b"@echo off\r\nver set 2 11\r\nMEM.COM >RAM.BIN\r\nexit\r\n")
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    subprocess.run([*dosbox(), "-c", f'mount c "{tmp_path}"', "-c", "c:", "-c", "test.bat"],
                   env=env, check=True, capture_output=True, timeout=30)
    report = (tmp_path/"RAM.BIN").read_bytes()
    assert report[4:] == (bytes([2, 11]) if version else b'')
    kib, paragraphs = struct.unpack("<HH", report[:4])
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


@pytest.mark.binutils
def test_program_timer():
    for tool in ('AS', 'LD'):
        if not shutil.which(os.getenv(tool, tool.lower())):
            pytest.skip(f'set {tool}')
    subprocess.run([sys.executable, ROOT/'tests/native/speed26.py', '--check'], check=True)
