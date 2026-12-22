"""Run both generations on the guest using the same batch as the XT."""
import os
import shutil
import subprocess

import pytest

from dos06 import ROOT
from dosbox import dosbox


@pytest.mark.dos
def test_bootstrap(tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip("set DOSBOX")
    build = tmp_path / "host"
    subprocess.run(["node", ROOT/"tools/build11.js", build], check=True)
    guest = tmp_path / "guest"
    guest.mkdir()
    for exe in ("TWC.EXE", "TWE.EXE", "TWP.EXE"):
        shutil.copyfile(build/exe, guest/exe)
    for src in ("src/frontend/module.tw", "src/backend/emit86.tw",
                "src/backend/pack86.tw", "examples/calls.tw"):
        shutil.copyfile(ROOT/src, guest/src.split("/")[-1].upper())
    (guest/"STUB.BIN").write_bytes(bytes.fromhex("31d2b80c00e80400b44ccd21"))
    batch = (ROOT/"tests/dos/bootstrap.bat").read_text().splitlines()
    (guest/"TEST.BAT").write_bytes(("\r\n".join(batch + ["exit", ""])).encode("ascii"))
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    subprocess.run(
        [*dosbox(), "-c", f'mount c "{guest}"', "-c", "c:", "-c", "cycles 20000",
         "-c", "test.bat"], env=env, check=True, capture_output=True, timeout=100,
    )
    for name, expected in [
        ("NEWC.EXE", "TWC.EXE"), ("NEWE.EXE", "TWE.EXE"), ("NEWP.EXE", "TWP.EXE"),
        ("AGAIN.EXE", "TWP.EXE"), ("CALLS.WAS", "calls.wasm"), ("CALLS.BIN", "calls.bin"),
    ]:
        assert (guest/name).read_bytes() == (build/expected).read_bytes(), name
    assert (guest/"OK.TXT").read_text().strip() == "OK"
