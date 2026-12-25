"""Time prebuilt Linux match workloads, optionally interleaving two builds."""
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

rounds = 2**20
with tempfile.TemporaryDirectory() as tmp:
    for n in (2, 4, 16, 64, 256):
        for mode in ('literal', 'computed'):
            name = f'{mode}-{n}'
            expected = rounds * (n-1+(mode == 'computed')) // 2
            runs = {}
            for index, folder in enumerate(sys.argv[1:]):
                exe = Path(tmp)/str(index)
                exe.write_bytes((Path(folder)/name).read_bytes())
                exe.chmod(0o700)
                runs[exe] = []
            for _ in range(7):
                for exe, times in runs.items():
                    start = time.perf_counter_ns()
                    value = int(subprocess.check_output([exe, str(rounds)], timeout=15))
                    times.append((time.perf_counter_ns()-start)/rounds)
                    assert value == expected, (name, value, expected)
            print(name, *(round(statistics.median(t), 2) for t in runs.values()), 'ns/iteration')
