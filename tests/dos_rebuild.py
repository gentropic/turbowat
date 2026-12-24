"""Two DOS generations with real 8086 code and emulated DOS file calls."""
from collections import Counter
from pathlib import Path
import shutil
import struct
import sys
from tempfile import TemporaryDirectory

sys.path[:0] = [str(Path(__file__).parent/'native'), str(Path(__file__).resolve().parents[1]/'tools')]
from dos import ROOT, build
from realmode import invoke


def allocated(size):
    return (size+1023)//1024*1024


def generation(seed, work, bounds, slot, sources, reference):
    work.mkdir()
    peak = 0
    totals = Counter()

    def step(tool, source, name, **opts):
        nonlocal peak
        dest = work/name
        embedded = tool.startswith('AW')
        exe = tool if embedded else 'AWC' if tool=='C' else 'TWE'
        host = seed if exe in ('AWC','TWE','AWX') else work
        folder = seed if tool=='E' else work
        report = invoke(tool, (host/(exe+'.EXE')).read_bytes(), folder, source, dest,
                        dos=2, timeout_us=180_000_000, **opts)
        assert report['status']==0 and report['total']<=23504, report
        if tool=='C':
            loads = report['loads']
            traffic = sum(bounds[bounds.index(p)+1]-p for p in loads)
            totals.update(loads=len(loads), bytes=traffic)
            print(name, 'overlay loads', len(loads), 'bytes', traffic)
        used = sum(allocated(p.stat().st_size) for p in work.iterdir())
        if tool=='AWL':
            used += report['work_peak'] - allocated(report['output'])
        elif report['scratch']:
            used += allocated(report['scratch']) + 1024  # private directory
        assert used <= 354*1024, (name, used)
        peak = max(used, peak)
        print(name, report['output'], 'scratch', report['scratch'], 'work KiB', used//1024, flush=True)
        return dest

    def emit(src, dest):
        exe = (seed/'TWE.EXE').read_bytes()
        size = struct.unpack_from('<H',exe,10)[0]*16-2288-1024
        path = step('E', src, dest, code_bytes=size, record_io=Counter())
        src.unlink()
        return path

    def wrap(raw, modes):
        for mode in modes:
            name = 'AW'+mode+'.EXE'
            step('AWX', raw, name, tail=b' '+mode.encode())
            assert (work/name).read_bytes() == (reference/name).read_bytes()
        raw.unlink()

    # AWC opens its companion in the working directory.
    shutil.copyfile(seed/'AWC.BIN', work/'AWC.BIN')
    for name, src, expected in sources:
        path = step('C', src, name, application=True, overlay=bounds,
                    code_bytes=slot, record_io=Counter())
        assert path.read_bytes() == (reference/expected).read_bytes()
    (work/'AWC.BIN').unlink()
    wrap(emit(work/'NEAR.WAS','NEAR.BIN'), 'L')
    plan = step('AWL', reference/'units.lst', 'C.PLN')
    for unit in (reference/'units.lst').read_text().splitlines():
        (work/(unit+'.WAS')).unlink()
    wrap(emit(work/'LOAD.WAS','LOAD.BIN'), 'PBE')
    step('AWP', plan, 'AWC.EXE')
    step('AWB', plan, 'AWC.BIN')
    plan.unlink()
    step('AWE', emit(work/'EMIT.WAS','TWE.BIN'), 'TWE.EXE')
    wrap(emit(work/'DISK.WAS','DISK.BIN'), 'X')
    files = sorted(p.name for p in work.iterdir())
    assert len(files)==9
    for name in files:
        assert (work/name).read_bytes() == (reference/name).read_bytes(), name
    print('Compiler overlay loads', totals['loads'], 'bytes', totals['bytes'])
    print('Nine identical files, peak work KiB', peak//1024, flush=True)
    return peak


def rebuild(root):
    reference = root/'reference'
    bounds, slot = build(reference)
    units = (reference/'units.lst').read_text().splitlines()
    sources = [(u+'.WAS', reference/(u+'.TW'), u+'.WAS') for u in units]
    for name, backend in [('NEAR','near'), ('LOAD','loader86'), ('EMIT','stream'), ('DISK','disk86')]:
        sources.append((name+'.WAS', ROOT/'compiler/backend'/(backend+'.tw'), backend+'.wasm'))
    seed = root/'seed'
    seed.mkdir()
    for file in ['AWC.EXE','AWC.BIN','TWE.EXE','TWE.BIN','AWX.EXE']:
        shutil.copyfile(reference/file, seed/file)
    inputs = list(seed.iterdir()) + [s for _,s,_ in sources] + [reference/'units.lst']
    seed_size = sum(allocated(f.stat().st_size) for f in inputs)
    print('Seed and sources KiB', seed_size//1024)
    original = [f.read_bytes() for f in inputs]
    for i in (1,2):
        work = root/str(i)
        generation(seed, work, bounds, slot, sources, reference)
        assert original == [f.read_bytes() for f in inputs]
        seed = work


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        rebuild(Path(folder))
