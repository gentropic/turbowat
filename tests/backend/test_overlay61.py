"""E61. Run the actual DOS compiler with one replaceable code window."""
import os
import shutil
import subprocess

import pytest

from build import ROOT, binutil
from build18 import loader, stage
from build60 import link, linker
from build61 import build
from dosbox import dosbox
from measure18 import invoke
from test_write35 import require_tools

pytestmark = [pytest.mark.backend, pytest.mark.binutils]
NAMES = ['STREAM','LEX','EXPR','STMT','MODULE']
PLAN = ('\r\n'.join(NAMES)+'\r\n').encode()
VIEWS = ROOT/'tests/fixtures/views59.tw'


@pytest.fixture(scope='module')
def compilers(tmp_path_factory):
    require_tools()
    if not shutil.which(binutil('nm')):
        pytest.skip('set NM')
    root = tmp_path_factory.mktemp('overlay')
    ref = root/'resident'
    ref.mkdir()
    awn = ref/'AWN.WAS'
    awn.write_bytes(stage('twc.js', linker(), ROOT/'bootstrap/module.wasm'))
    exe = loader('C', 3, application_tools=True, named=True, packed=True, wide=True)
    variants = [(ref, exe, 18432, None)]
    for paired in (False, True):
        folder = root/('paired' if paired else 'small')
        raw, bounds, capacity = build(folder, paired=paired)
        assert raw == link(folder, PLAN, awn)
        variants.append((folder, (folder/'AWC.EXE').read_bytes(), capacity, bounds))
    (ref/'AWC.BIN').write_bytes(raw)
    return variants


def compile_unit(variant, src, dest, **options):
    folder, exe, capacity, bounds = variant
    result = invoke('C', exe, folder, src, dest, application=True, dos=2,
                    code_bytes=capacity, overlay=bounds, **options)
    assert not (folder/'TW18').exists()
    return result


def test_rebuild(compilers, tmp_path):
    ref, small, paired = compilers
    for variant in compilers:
        folder, _, _, bounds = variant
        out = tmp_path/folder.name
        out.mkdir()
        reads = switches = 0
        for name in NAMES:
            dest = out/(name+'.WAS')
            r = compile_unit(variant, small[0]/(name+'.TW'), dest)
            assert r['status'] == 0
            assert dest.read_bytes() == (small[0]/dest.name).read_bytes()
            if bounds:
                loads = r['loads']
                assert loads[0] == loads[-1] == bounds[-2]
                assert all(a != b for a,b in zip(loads, loads[1:]))
                assert r['code'] == bounds[1]+sum(bounds[bounds.index(p)+1]-p for p in loads)
                switches += len(loads)
            reads += r['code']
        assert link(out, PLAN, ref[0]/'AWN.WAS') == (ref[0]/'AWC.BIN').read_bytes()
        print(folder.name, r['total'], switches, reads)
        if variant == small:
            assert r['total'] < 16000
            small_reads = reads
        if variant == paired:
            assert r['total'] < 18500 and reads < small_reads


def test_nested(compilers, tmp_path):
    expected = stage('view59.js', VIEWS.read_bytes(), '1')
    for variant in compilers:
        dest = tmp_path/variant[0].name
        r = compile_unit(variant, VIEWS, dest, trace=True, count_instructions=True)
        print(dest.name, r)
        assert r['status'] == 0 and dest.read_bytes() == expected
        if variant == compilers[1]:
            # MODULE -> STMT -> EXPR -> STMT, finally back to MODULE.
            _, expr, stmt, module, _ = variant[3]
            assert any(r['loads'][i:i+4] == [module, stmt, expr, stmt]
                       for i in range(len(r['loads'])))
            assert r['loads'][-1] == module
            short = tmp_path/'short'
            r = compile_unit(variant, VIEWS, short, short=True)
            assert r['status'] == 0 and short.read_bytes() == expected


def test_rejected_source(compilers, tmp_path):
    src = tmp_path/'BAD.TW'
    src.write_bytes(b'export fn run(n:i32) -> i32 { return unknown(n) }')
    statuses = []
    for variant in compilers:
        dest = tmp_path/variant[0].name
        r = compile_unit(variant, src, dest)
        statuses.append(r['status'])
        assert not dest.read_bytes()
    assert len(set(statuses)) == 1 and 0 < statuses[0] < 254


def test_truncated_overlay(compilers, tmp_path):
    folder, exe, capacity, bounds = compilers[1]
    data = (folder/'AWC.BIN').read_bytes()
    (tmp_path/'AWC.BIN').write_bytes(data[:-1])
    dest = tmp_path/'out'
    r = compile_unit((tmp_path, exe, capacity, bounds), VIEWS, dest)
    assert r['status'] == 255 and not dest.read_bytes()


@pytest.mark.dos
def test_dos(compilers, tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    folder = compilers[1][0]
    for name in ('AWC.EXE','AWC.BIN','MODULE.TW'):
        shutil.copyfile(folder/name, tmp_path/name)
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles max',
                    '-c', 'ver set 2 00', '-c', 'awc <module.tw >out.was', '-c', 'exit'],
                   cwd=tmp_path, env=env, capture_output=True, check=True, timeout=110)
    assert (tmp_path/'OUT.WAS').read_bytes() == (folder/'MODULE.WAS').read_bytes()
