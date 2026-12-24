"""Two DOS generations with real 8086 code and emulated DOS file calls."""
from collections import Counter
import argparse
import json
from pathlib import Path
import subprocess
import shutil
import struct
import sys
from tempfile import TemporaryDirectory

sys.path[:0] = [str(Path(__file__).parent/'native'), str(Path(__file__).resolve().parents[1]/'tools')]
from dos import ROOT, build
from realmode import invoke


def allocated(size):
    return (size+1023)//1024*1024


def generation(seed, work, bounds, slot, sources, reference, separate):
    work.mkdir()
    peaks = {}
    totals = Counter()

    def step(tool, source, name, **opts):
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
        # Replay the same writes under both placements. During AWL the plan
        # grows while temporary files shrink. Their maxima need not coincide.
        live = sum(allocated(p.stat().st_size) for p in work.iterdir() if p != dest)
        combined = live + report['work_peak']
        if tool=='AWL':
            split = live + report['scratch_peak']
            print('Separate plan KiB', allocated(report['output'])//1024)
        else:
            plan_file = work/'C.PLN'
            split = combined - (allocated(plan_file.stat().st_size) if plan_file.exists() else 0)
        for layout, size in [('combined',combined),('split',split)]:
            if size > peaks.get(layout,(0,None))[0]:
                peaks[layout] = (size,name)
        assert (split if separate else combined) <= 354*1024, (name, combined, split)
        print(name, report['output'], 'scratch', report['scratch'], 'B KiB combined',
              combined//1024, 'split', split//1024, flush=True)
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
    for layout,(size,name) in peaks.items():
        print(layout, 'peak B KiB', size//1024, 'at', name)
    print('Nine identical files', flush=True)
    return peaks


def rebuild(root, extended=False, separate=False):
    reference = root/'reference'
    if extended or separate:
        command = ['node', ROOT/'tests/extended-dos.js', reference, '--json']
        if separate:
            command.append('--work')
        data = json.loads(subprocess.check_output(command))
        bounds, slot = data['bounds'], data['slot']
    else:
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
        peaks = generation(seed, work, bounds, slot, sources, reference, separate or extended)
        if separate:
            assert peaks['combined'][0] > 354*1024, 'Stress kit must outgrow one work disk'
        if i==1:
            first = peaks
        else:
            assert first == peaks
        assert original == [f.read_bytes() for f in inputs]
        seed = work


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    kits = parser.add_mutually_exclusive_group()
    kits.add_argument('--extended', action='store_true', help='five extra compiler units and a separate plan disk')
    kits.add_argument('--work', action='store_true', help='ten extra units and a separate plan disk')
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        rebuild(Path(folder), args.extended, args.work)
