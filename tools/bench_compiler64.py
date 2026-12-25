"""Linux only. Measure the prepared compiler in a local temporary directory."""
import json
from pathlib import Path
import select
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns


def benchmark(folder, wd):
    cases = json.loads((folder/'cases.json').read_text())
    inputs = {c['name'].replace('\\', '/'): i for i,c in enumerate(cases)}
    exe = wd/'twc'
    shutil.copyfile(folder/'twc', exe)
    exe.chmod(0o700)
    kit = wd/'kit'
    shutil.copytree(folder/'kit', kit)
    options = dict(env={'PATH':'/nonexistent'}, cwd=kit)

    def measure(command):
        samples = []
        for _ in range(32):
            start = perf_counter_ns()
            subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, **options)
            samples.append((perf_counter_ns()-start)/1e6)
        return round(median(samples[1:]), 3)

    report = {}
    for name in ['examples/points.tw','examples/methods.tw','LEX','wide']:
        src = wd/'src.tw'
        shutil.copyfile(folder/f'{inputs[name]}.tw', src)
        report[name] = measure([exe, src])
    dest = wd/'next'
    report['rebuild'] = measure(['/bin/sh', 'tools/rebuild-linux.sh', exe, dest])
    assert exe.read_bytes() == dest.read_bytes()

    tool = wd/'twmake'
    app = wd/'parts'
    report['build_twmake'] = measure(['/bin/sh','tools/rebuild-linux.sh',exe,tool,'--twmake'])
    report['native_rebuild'] = measure([tool,'--make','--kit',exe,dest,'tools/twc.units'])
    assert exe.read_bytes() == dest.read_bytes()
    report['native_twmake'] = measure([tool,'--make','--kit',exe,dest,'tools/twmake.units'])
    assert tool.read_bytes() == dest.read_bytes()
    report['build_parts'] = measure([tool,'--make',app,
                                     'PARTS=examples/abi/parts.tw','MAIN=examples/abi/combine.tw'])
    assert app.read_bytes() == (folder/'app').read_bytes()

    # Same executable, stdin snapshot and process setup. Compare the
    # in-memory digest with an equally sized copy and an empty hash.
    def profile(mode, path):
        samples = []
        with path.open('rb') as stream:
            for _ in range(32):
                stream.seek(0)
                start = perf_counter_ns()
                subprocess.run([tool,mode],stdin=stream,stdout=subprocess.DEVNULL,
                               check=True,**options)
                samples.append((perf_counter_ns()-start)/1e6)
        return round(median(samples[1:]),3)

    empty = wd/'empty'
    empty.touch()
    report['hash_empty'] = profile('--hash',empty)
    report['hash_tool'] = profile('--hash',tool)
    report['hash_wide'] = profile('--hash',src)
    report['copy_wide'] = profile('--copy',src)

    cache = wd/'cache'
    cache.mkdir()
    driver = [tool,'--make']
    for case, specs in [('parts',['PARTS=examples/abi/parts.tw','MAIN=examples/abi/combine.tw']),
                        ('wide',[f'MAIN={src}'])]:
        if case=='wide':
            report['build_wide'] = measure(driver+[app,*specs])
        expected = app.read_bytes()
        report['cached_'+case] = measure(driver+['--cache',cache,app,*specs])
        assert app.read_bytes()==expected

    # Pause the link process during the final write. A full pipe keeps
    # the mappings alive for /proc without sampling the shell or parent.
    bundle = wd/'bundle'
    with bundle.open('wb') as stream:
        # Build exactly the manifest used by the native rebuild. Link
        # order affects addresses even when every module is identical.
        for line in (kit/'tools/twc.units').read_text().splitlines():
            label, source = line.split('=',1)
            stream.write(label.encode()+b'\n')
            stream.flush()
            subprocess.run([exe,source],stdout=stream,check=True,**options)
        stream.write(b'END\n')
    with bundle.open('rb') as data, subprocess.Popen(
        [exe,'--link'], stdin=data, stdout=subprocess.PIPE, pipesize=4096, **options
    ) as child:
        if not select.select([child.stdout], [], [], 10)[0]:
            child.kill()
            raise TimeoutError('No link output')
        status = Path('/proc',str(child.pid),'status').read_text().splitlines()
        memory = {line.split(':')[0]:int(line.split()[1]) for line in status
                  if line.startswith(('VmSize:', 'VmRSS:', 'VmHWM:', 'RssAnon:'))}
        assert child.stdout.read() == exe.read_bytes() and child.wait() == 0
    return dict(median_ms=report, twc_bytes=exe.stat().st_size, twmake_bytes=tool.stat().st_size, link_kib=memory, bundle_bytes=bundle.stat().st_size)


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        print(json.dumps(benchmark(Path(sys.argv[1]), Path(tmp)), indent=2))
