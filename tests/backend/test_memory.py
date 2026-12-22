"""E15 trace accounting, independent of timing and private DOS media."""
import json
import subprocess
import sys

import pytest

from check import ROOT
from measure15 import OUT, SRC, Trace

pytestmark = pytest.mark.backend


def test_trace_windows():
    trace = Trace('module', 32, '-O0')
    for i in (0, 1, 2, 0, 5, 4):
        trace(SRC+i, 1, False, 0)
    for i in (2, 3, 0, 1):
        trace(OUT+i, 1, True, 0)
    trace(OUT+1, 1, False, 0)
    trace(OUT+4, 1, True, 0)
    trace(OUT, 1, True, 0)
    assert (trace.front, trace.window, trace.gap) == (6, 3, 2)
    assert (trace.high, trace.before_move, trace.span) == (5, 4, 5)
    assert (trace.late, trace.reads, trace.rewrites) == (2, 1, 1)
    for addr, write in [(SRC, True), (SRC+32, False), (OUT+5, False), (2624, True)]:
        with pytest.raises(ValueError):
            trace(addr, 1, write, 0)


@pytest.fixture(scope='module')
def dense():
    # Isolate Unicorn from the Windows pytest fault handler, as in test_emitter.
    data = subprocess.check_output([sys.executable, ROOT/'tests/native/measure15.py', '-Oz'])
    rows = [json.loads(line) for line in data.splitlines()]
    return {(r['tool'], r['case']): r for r in rows}


def test_guarded_dense_replay(dense):
    successful = [r for r in dense.values() if r['case'] != 'invalid']
    assert len(successful) == 14
    assert all(r['packed_end'] <= r['mapped'] == 32768 for r in successful)


def test_trace_names_and_input(dense):
    rows = {case: r for (tool, case), r in dense.items() if tool == 'module'}
    assert rows['identifier']['input_window'] == 32
    assert rows['comment']['input_window'] < 32
    assert rows['names']['name_bytes'] == 47*32 + 4 + 24*32
    assert rows['invalid']['input_window'] == 8193
    assert rows['invalid']['output'] == 0


def test_trace_emitter(dense):
    row = dense['emit86', 'module']
    assert row['input_window'] == 1 and row['consumed'] == row['source']
    assert row['revisits'] == row['gap'] == row['output_reads'] == 0
    assert 1 < row['after_stub_window'] < row['output_window']


def test_trace_packager(dense):
    for case in ('module', 'emit86', 'pack86'):
        row = dense['pack86', case]
        assert row['input_window'] == row['output_window'] == 1
        assert row['scratch_touched'] == row['scratch_end'] == 12
        assert row['packed_end'] == 12 + row['source'] + row['output']
