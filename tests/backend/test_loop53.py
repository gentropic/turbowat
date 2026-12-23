"""E53. Compare guard placement, guest reads and writes before a trap."""
import pytest

from build52 import build
from check import MASK, TRAP, xt
from speed26 import check_timers
from speed53 import BASE, CAPACITY, DATA, MEMORY, N, images, kernel, prepare
from test05 import host, js
from test_slice51 import run64
from test_write35 import require_tools

pytestmark = pytest.mark.backend


@pytest.mark.binutils
def test_slice_timer(tmp_path):
    require_tools()
    prepare(tmp_path)
    check_timers(tmp_path)


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('emit53')
    build(folder)
    return folder


@pytest.mark.parametrize('reuse', [False, True], ids=['per-read', 'loop'])
@pytest.mark.parametrize('ahead', [False, True], ids=['current', 'next'])
def test_sum(tools, tmp_path, reuse, ahead):
    wasm = kernel(reuse, ahead=ahead)
    if ahead:
        # i < count cannot prove i + 1 < count.
        assert wasm == kernel(False, ahead=True)
    else:
        assert len(kernel(True)) < len(kernel(False))
    module = tmp_path/'sum.wasm'
    module.write_bytes(wasm)
    dos, linux = images(tools, wasm)
    for n in (0, 1, 2, 3, 4, N, CAPACITY, CAPACITY+1, 1 << 31, MASK):
        result, after = TRAP, MEMORY
        if n <= CAPACITY:
            if not ahead or not n:
                result = sum(DATA[:n])
            elif n > 1:
                prefix = sum(DATA[1:n]).to_bytes(4, 'little')
                after = MEMORY[:16] + prefix + MEMORY[20:]
        expected = result, after
        assert host(js(module) + ['--unreachable'], n, MEMORY) == expected
        assert run64(linux, n, MEMORY, limit=12000000) == expected
        # Trace small runs. The exact upper limit also exercises the final byte.
        if n == CAPACITY:
            assert xt(dos, n, MEMORY) == expected
        else:
            observed, writes = [], []

            def trace(addr, size, write, value):
                if write:
                    writes.append((addr, size, value))
                else:
                    assert size == 1
                    observed.append(addr)

            assert xt(dos, n, MEMORY, trace=trace) == expected
            end = n if n <= CAPACITY else 0
            assert observed == list(range(BASE + int(ahead), BASE + end))
            if not ahead or end < 2:
                assert not writes
