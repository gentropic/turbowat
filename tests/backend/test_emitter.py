import subprocess
import sys

import pytest

from check import ROOT

pytestmark = pytest.mark.backend


def test_emitter_boundaries():
    subprocess.run(['node', 'tests/backend/emit86.js'], cwd=ROOT, check=True)


@pytest.mark.parametrize("suite", ["test08", "test09"])
def test_emitted_code(suite):
    subprocess.run([sys.executable, ROOT/f'tests/native/{suite}.py', '--portable'], check=True)


@pytest.mark.parametrize("data,status", [(b'bad', 3), (bytes(61441), 254)])
def test_no_partial_output(data, status):
    p = subprocess.run(['node', ROOT/'tools/emit86.js'], input=data, capture_output=True)
    assert p.returncode == status and not p.stdout
