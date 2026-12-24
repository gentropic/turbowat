"""Package the inputs for both Linux recovery paths as deterministic ustar."""
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def inputs():
    paths = {
        'bootstrap/module.wasm', 'bootstrap/module.tw', 'bootstrap/bridge.tw',
        'seed/recover.c', 'seed/front.c', 'seed/io.h',
        'tools/recover-linux.sh', 'tools/rebuild-linux.sh',
        'examples/abi/parts.tw', 'examples/abi/combine.tw',
        'docs/runbooks/SEED.md',
    }
    for graph in ['tools/twc.units', 'tools/twmake.units']:
        paths.add(graph)
        for line in (ROOT/graph).read_text(encoding='ascii').splitlines():
            _, source = line.split('=', 1)
            if not source.startswith('compiler/') or '..' in source.split('/'):
                raise ValueError(source)
            paths.add(source)
    return sorted(paths)


def pack(output):
    with tarfile.open(output, 'x', format=tarfile.USTAR_FORMAT) as archive:
        for name in inputs():
            # No checkout times, owner IDs, platform flags or generated files.
            entry = tarfile.TarInfo(name)
            entry.size = (ROOT/name).stat().st_size
            with (ROOT/name).open('rb') as stream:
                archive.addfile(entry, stream)


if __name__ == '__main__':
    dest = Path(sys.argv[1])
    pack(dest)
    print(f'{dest}: {dest.stat().st_size:,} bytes')
