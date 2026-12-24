"""Compare current host costs without changing the compiler or build products."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from dos import ROOT, build

sys.path.insert(0, str(ROOT/'tests/native'))
from realmode import invoke


def workstation():
    report = json.loads(subprocess.check_output(['node','tools/bench.js'],cwd=ROOT))
    command = ['tw.js','check','examples/points.tw']
    times = []
    for _ in range(21):
        start = perf_counter_ns()
        subprocess.run(['node',*command],cwd=ROOT,check=True)
        times.append((perf_counter_ns()-start)/1e6)
    # Sample process memory separately so the probe does not affect timing.
    probe = "require('./tw.js'); console.log(process.resourceUsage().maxRSS)"
    rss = [int(subprocess.check_output(['node','-e',probe,*command],cwd=ROOT))
           for _ in range(5)]
    report['fresh_check_points'] = dict(median_ms=round(median(times),3),
                                         median_peak_rss_kib=median(rss))
    return report


def dos(folder):
    bounds,slot = build(folder)
    names = (folder/'units.lst').read_text().splitlines()[2:]
    overlays = dict(zip(bounds[1:-1],names,strict=True))
    sizes = {overlays[a]:b-a for a,b in zip(bounds[1:-1],bounds[2:])}
    cases = {}
    for name in ('points','named','methods','abi/scene'):
        src = ROOT/'examples'/(name+'.tw')
        output = folder/(src.stem+'.out')
        reference = folder/(src.stem+'.ref')
        subprocess.run(['node','tw.js','compile',src,'-o',reference],cwd=ROOT,check=True)
        io = Counter()
        stats = invoke('C',(folder/'AWC.EXE').read_bytes(),folder,src,output,
                       application=True,overlay=bounds,code_bytes=slot,dos=2,
                       record_io=io,trace=True)
        assert stats['status']==0 and output.read_bytes()==reference.read_bytes()
        loads = [overlays[p] for p in stats['loads']]
        counts = Counter(loads)
        assert stats['code']==bounds[1]+sum(sizes[k]*n for k,n in counts.items())
        transitions = Counter(' -> '.join(pair) for pair in zip(loads,loads[1:]))
        cases[name] = dict(process_bytes=stats['total'],stack_written=stats['stack_used'],
                           scratch_bytes=stats['scratch'],scratch_io=io,output_bytes=stats['output'],
                           code_bytes_read=stats['code'],loads=len(loads),by_overlay=counts,
                           transitions=dict(transitions.most_common()))
    return dict(resident_bytes=bounds[1],slot_bytes=slot,overlay_bytes=sizes,cases=cases)


if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        print(json.dumps(dict(workstation=workstation(),dos=dos(Path(tmp))),indent=2))
