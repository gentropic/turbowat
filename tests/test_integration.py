"""Run the standalone suites in separate processes, including their __main__ checks."""
import os
import platform
import shutil
import subprocess
import sys

import pytest

from check import ROOT


def run(script):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, [ROOT / "tools", ROOT / "tests/native"])))
    subprocess.run([sys.executable, ROOT / script], cwd=ROOT, env=env, check=True)


def build_page(stage):
    run("tools/demo.py" if stage == "03" else f"tools/demo{stage}.py")


@pytest.mark.parametrize("stage", ["03", "04", "05", "07"])
def test_web_build(stage):
    build_page(stage)
    if stage in ("05", "07"):
        name = f"TurboWAT-E{stage}.html"
        assert (ROOT / "build" / name).read_bytes() == (ROOT / "web" / name).read_bytes()


@pytest.mark.browser
@pytest.mark.parametrize("stage", ["03", "04", "05", "07"])
def test_browser(stage):
    if not os.getenv("CHROMIUM"):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            if not os.path.isfile(p.chromium.executable_path):
                pytest.skip("install Playwright Chromium or set CHROMIUM")
    if stage in ("03", "04"):
        build_page(stage)
    run(f"tests/browser/browser{stage}.py")


@pytest.mark.dos
@pytest.mark.parametrize("stage", ["05", "06", "07"])
def test_dos(stage):
    if not shutil.which(os.getenv("DOSBOX", "dosbox")):
        pytest.skip("set DOSBOX to DOSBox or DOSBox-X")
    if stage != "07" and not all(shutil.which(os.getenv(t, t.lower())) for t in ("AS", "LD")):
        pytest.skip("set AS and LD to GNU ELF binutils")
    run(f"tests/dos/testdos{stage}.py")


@pytest.mark.linux
@pytest.mark.skipif(sys.platform != "linux" or platform.machine() != "x86_64", reason="Linux x86-64")
@pytest.mark.parametrize("suite", ["check", "testffi", "test03", "test04", "test05", "test06", "test07", "test08", "test09", "test10", "test12"])
def test_native(suite):
    if suite == "test06" and not shutil.which(os.getenv("DOSBOX", "dosbox")):
        pytest.skip("set DOSBOX")
    if suite == "test07" and not shutil.which(os.getenv("OBJDUMP_WASM", "wasm-objdump")):
        pytest.skip("set OBJDUMP_WASM")
    run(f"tests/native/{suite}.py")
