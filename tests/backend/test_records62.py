"""E62. Compare one compiler image with two DOS name stores."""
from collections import Counter
import os
import shutil
import subprocess
from time import perf_counter

import pytest

from build import ROOT, binutil
from build18 import stage
from build60 import link, linker
from build62 import build
from dosbox import dosbox
from measure18 import invoke
from test_write35 import require_tools

pytestmark = [pytest.mark.backend, pytest.mark.binutils]
NAMES = ['STREAM','LEX','EXPR','STMT','MODULE']


@pytest.fixture(scope='module')
def stores(tmp_path_factory):
    return make_stores(tmp_path_factory.mktemp('records'), build)


def make_stores(root, builder):
    require_tools()
    if not shutil.which(binutil('nm')):
        pytest.skip('set NM')
    builds = builder(root)
    assert builds['resident'] == builds['disk']
    assert (root/'resident/AWC.BIN').read_bytes() == (root/'disk/AWC.BIN').read_bytes()
    return {name:(root/name, *info) for name,info in builds.items()}


def compile_unit(store, src, out, stats, **opts):
    folder, _, bounds, capacity = store
    exe = (folder/'AWC.EXE').read_bytes()
    start = perf_counter()
    result = invoke('C', exe, folder, src, out, application=True, overlay=bounds,
                    record_io=stats, code_bytes=capacity, dos=2, **opts)
    stats['seconds'] += perf_counter()-start
    assert not (folder/'TW18').exists()
    return result


def test_rebuild(stores, tmp_path):
    results = rebuild(stores, tmp_path)
    ram, disk = results['resident'], results['disk']
    assert disk['total'] < ram['total'] and disk['total'] < 15000
    assert disk['code'] == ram['code']
    for key in ('read','write','seeks'):
        assert disk[key] > ram[key]


def rebuild(stores, tmp_path):
    results = {}
    awn = tmp_path/'AWN.WAS'
    awn.write_bytes(stage('twc.js', linker(), ROOT/'bootstrap/module.wasm'))
    for name,store in stores.items():
        folder, raw, _, _ = store
        out = tmp_path/name
        out.mkdir()
        stats = Counter()
        for unit in NAMES:
            dest = out/(unit+'.WAS')
            r = compile_unit(store, folder/(unit+'.TW'), dest, stats)
            assert r['status'] == 0
            assert dest.read_bytes() == (folder/dest.name).read_bytes()
            stats['code'] += r['code']
        plan = ('\r\n'.join(NAMES)+'\r\n').encode()
        assert link(out, plan, awn) == raw
        stats['total'] = r['total']
        print(name, dict(stats))
        results[name] = stats
    return results


def exports(extra=0):
    # 48 x 32 + 16 = 1,552 bytes. The export prefix must cross the cache.
    names = [('f'+str(i)).ljust(31 if i<48 else 15+extra,'x') for i in range(49)]
    return ''.join(f'export fn {s}() -> i32 {{ return 0 }}\n' for s in names).encode()


@pytest.mark.parametrize('data,status', [
    (exports(), 0), (exports(1), 16),
    (''.join(f'export fn fn{i:03}() -> i32 {{ return 0 }}\n' for i in range(253)).encode(), 0),
    (b'export fn memory() -> i32 { return 0 }', 18),
    (b'import "M" "f" fn a() -> i32\nimport "M" "f" fn b() -> i32\n', 23),
    (b'import "'+b'M'*127+b'" "'+b'f'*127+b'" fn a() -> i32\n'
     b'export fn run() -> i32 { return a() }', 0),
], ids=['full','overflow','all-indices','reserved','duplicate','page-crossing'])
def test_boundaries(stores, tmp_path, data, status):
    src = tmp_path/'INPUT.TW'
    src.write_bytes(data)
    expected = b'' if status else stage('twc.js', data)
    for name,store in stores.items():
        out = tmp_path/name
        r = compile_unit(store, src, out, Counter(), short=len(data)<512)
        assert r['status'] == status and out.read_bytes() == expected


def test_disk_full(stores, tmp_path):
    store = stores['disk']
    out = tmp_path/'FAIL.WAS'
    r = compile_unit(store, store[0]/'MODULE.TW', out, Counter(), disk_limit=1600)
    assert r['status'] == 255 and not out.read_bytes()


@pytest.mark.dos
def test_dos(stores, tmp_path):
    if not shutil.which(dosbox()[0]):
        pytest.skip('set DOSBOX')
    folder = stores['disk'][0]
    for name in ('AWC.EXE','AWC.BIN','MODULE.TW'):
        shutil.copyfile(folder/name, tmp_path/name)
    (tmp_path/'FULL.TW').write_bytes(exports())
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([*dosbox(), '-c', f'mount c "{tmp_path}"', '-c', 'c:', '-c', 'cycles max',
                    '-c', 'ver set 2 00', '-c', 'awc <module.tw >out.was',
                    '-c', 'awc <full.tw >full.was', '-c', 'exit'],
                   cwd=tmp_path, env=env, capture_output=True, check=True, timeout=110)
    assert (tmp_path/'OUT.WAS').read_bytes() == (folder/'MODULE.WAS').read_bytes()
    assert (tmp_path/'FULL.WAS').read_bytes() == stage('twc.js', exports())
    assert not (tmp_path/'TW18').exists()
