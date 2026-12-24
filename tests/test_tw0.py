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
