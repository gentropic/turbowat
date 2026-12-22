"""E17 output spool, in-place patches and external patch log."""
import subprocess
import sys

import pytest

from check import ROOT
from test07 import wrap

pytestmark = pytest.mark.backend


def test_spool(tmp_path):
    # The if's forward jump spans more than 32 KiB of dense output.
    code = bytes.fromhex('20000440' + '200041016a2100'*4300 + '0b2000')
    (tmp_path/'far.wasm').write_bytes(wrap(code))
    subprocess.run(['node', 'tests/backend/spool.js', tmp_path], cwd=ROOT, check=True)


@pytest.mark.linux
@pytest.mark.skipif(sys.platform != 'linux', reason='C seed comparison on Linux')
def test_spool_seed(tmp_path):
    seed = tmp_path/'front'
    subprocess.run(['gcc', '-Os', '-std=c99', ROOT/'seed/front.c', '-o', seed], check=True)
    wasm = tmp_path/'ref.wasm'
    for tool in ('twc', 'emit86', 'pack86'):
        def generate(expr):
            return subprocess.check_output(['node', '-e',
                "const s=require('./tools/output17'); process.stdout.write("+expr+")", tool], cwd=ROOT)
        subprocess.run([seed, wasm], input=generate('s.source(process.argv[1],true)'), check=True)
        assert wasm.read_bytes() == generate('s.compile(process.argv[1])')
