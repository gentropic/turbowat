"""Run the disk-backed 8086 bootstrap tools against the resident build."""
from collections import Counter
import struct
import subprocess

import pytest

from dos import ROOT, build
from realmode import invoke

pytestmark = pytest.mark.backend


@pytest.fixture(scope='module')
def kit(tmp_path_factory):
    folder = tmp_path_factory.mktemp('disk86')
    build(folder)
    return folder


def run(kit, name, source, output, *, work=None, **options):
    report = invoke(name, (kit/(name+'.EXE')).read_bytes(), work or kit, source, output,
                    timeout_us=180_000_000, **options)
    assert report['total'] <= 23504
    return report


def test_disk_link_and_package(kit, tmp_path):
    units = kit/'units.lst'
    expected = subprocess.check_output(
        ['node', ROOT/'tools/link.js', 'near.wasm', '256', '65535', '--dos-kit'],
        cwd=kit, input=units.read_bytes())
    plan = tmp_path/'C.PLN'
    io = Counter()
    report = run(kit, 'AWL', units, plan, short=True, dos=2, record_io=io)
    assert not report['status'] and not (kit/'TW18').exists()
    assert plan.read_bytes() == expected
    _,raw,units,calls = struct.unpack_from('<4I',expected)
    end = 65536+2*calls
    assert io['truncate',end] == io['truncate',raw] == 1
    directory = 16+4*units
    peak = max(report['scratch']+directory, end+directory+4*calls, raw+len(expected))
    assert peak < report['scratch']+len(expected)
    print(report, io)
    for tool, name in [('AWP','AWC.EXE'), ('AWB','AWC.BIN')]:
        output = tmp_path/name
        report = run(kit, tool, plan, output, short=True, dos=2)
        print(report)
        assert not report['status']
        assert output.read_bytes() == (kit/name).read_bytes()


def emit(kit, source, binary, tail=b''):
    exe = (kit/'TWE.EXE').read_bytes()
    slot = struct.unpack_from('<H', exe, 10)[0]*16 - 2288 - 1024
    report = invoke('E', exe, kit, source, binary,
                    code_bytes=slot, tail=tail, short=True, dos=2, record_io=Counter())
    assert report['total'] <= 23504 and not report['status']


@pytest.mark.parametrize('tail', [b'', b'  ', b' A:\\TWE.BIN ', b'\tD:\\TW\\TWE.BIN\t', b' '+b'X'*125])
def test_emitter_round_trip(kit, tmp_path, tail):
    binary = tmp_path/'TWE.BIN'
    emit(kit, kit/'stream.wasm', binary, tail)
    assert binary.read_bytes() == (kit/'TWE.BIN').read_bytes()
    output = tmp_path/'TWE.EXE'
    report = run(kit, 'AWE', binary, output, short=True, dos=2)
    print(report)
    assert not report['status']
    assert output.read_bytes() == (kit/'TWE.EXE').read_bytes()


def test_link_errors(kit, tmp_path):
    units = tmp_path/'units.lst'
    units.write_bytes(b'MISSING\r\n')
    directory = tmp_path/'TW18'
    for i, opts in enumerate([{}, {'fail_create':True}, {'disk_limit':128}]):
        if 'disk_limit' in opts:
            units.write_bytes(b'STREAM\r\n')
            (tmp_path/'STREAM.WAS').write_bytes((kit/'STREAM.WAS').read_bytes())
        io = Counter()
        report = run(kit, 'AWL', units, tmp_path/str(i), work=tmp_path, record_io=io, **opts)
        if 'disk_limit' in opts:
            assert io['seeks']
        assert report['status'] and not directory.exists()
    directory.mkdir()
    scratch = directory/'TW18.$$$'
    scratch.write_bytes(b'keep')
    report = run(kit, 'AWL', units, tmp_path/'collision', work=tmp_path, dos=2)
    assert report['status'] and scratch.read_bytes() == b'keep'


def test_pack_errors(kit, tmp_path):
    bad = tmp_path/'bad'
    bad.write_bytes(struct.pack('<4I', 67, 100, 3, 1))
    for tool in ('AWP','AWB'):
        assert run(kit, tool, bad, tmp_path/tool)['status']
    assert run(kit, 'AWE', kit/'TWE.BIN', tmp_path/'AWE', disk_limit=64)['status']


@pytest.mark.parametrize('backend,tools', [('near',['AWL']), ('loader86',['AWP','AWB','AWE'])])
def test_embedded_code(kit, tmp_path, backend, tools):
    binary = tmp_path/'CODE.BIN'
    emit(kit, kit/(backend+'.wasm'), binary)
    raw = binary.read_bytes()
    for tool in tools:
        image = (kit/(tool+'.EXE')).read_bytes()
        # Only the two hook prologues may differ from the DOS emission.
        start = image.index(raw[48:]) - 48
        assert image[start:start+6] == raw[:6]
        assert image[start+9:start+45] == raw[9:45]
        assert image[start+6] == image[start+45] == 0xe9
        assert image[start+len(raw):] == bytes((-start-len(raw)) % 16)


@pytest.mark.parametrize('backend,modes', [('near','L'), ('loader86','PBE'), ('disk86','X')])
def test_wrap(kit, tmp_path, backend, modes):
    raw = tmp_path/'RAW.BIN'
    emit(kit, kit/(backend+'.wasm'), raw)
    for mode in modes:
        name = 'AW'+mode+'.EXE'
        out = tmp_path/name
        report = run(kit, 'AWX', raw, out, dos=2, short=True,
                     tail=b'  '+mode.lower().encode()+b' ')
        assert not report['status']
        assert out.read_bytes() == (kit/name).read_bytes()


def test_wrap_errors(kit, tmp_path):
    raw = tmp_path/'RAW.BIN'
    emit(kit, kit/'near.wasm', raw)
    for i, tail in enumerate([b'', b'  ', b'Q', b'L X', b'LL']):
        out = tmp_path/str(i)
        assert run(kit, 'AWX', raw, out, tail=tail)['status']
        assert not out.stat().st_size
    assert run(kit, 'AWX', raw, tmp_path/'full', tail=b'L', disk_limit=2048)['status']
    for i, data in enumerate([bytes(69), bytes(70), raw.read_bytes()+bytes(4096)]):
        raw.write_bytes(data)
        out = tmp_path/('bad'+str(i))
        assert run(kit, 'AWX', raw, out, tail=b'L')['status']
        assert not out.stat().st_size
