"""Run verified E25 floppy artifacts on Linux x86-64 and reproduce each one."""
import argparse
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {'twc': 'src/frontend/module.tw', 'twe64': 'src/backend/emit64.tw',
           'twp64': 'src/backend/pack64.tw', 'upper': 'examples/upper.tw'}


def verify(guest, work):
    reference = work/'reference'
    subprocess.run(['node', ROOT/'tools/build24.js', reference], check=True)
    for name in SOURCES:
        data = (guest/name).read_bytes()
        if data != (reference/name).read_bytes():
            raise ValueError(f'{name} differs from desktop build')
        (work/name).write_bytes(data)
        (work/name).chmod(0o755)

    def run(name, data):
        return subprocess.check_output([work/name], input=data, timeout=15,
                                       cwd=work, env={'PATH': ''})

    for name, source in SOURCES.items():
        data = (ROOT/source).read_bytes()
        for tool in ('twc', 'twe64', 'twp64'):
            data = run(tool, data)
        if data != (work/name).read_bytes():
            raise ValueError(f'{name} did not reproduce')
        print(name, len(data), 'bytes reproduced')
    output = run('upper', b'Hello from the 48 KiB PC!\n')
    if output != b'HELLO FROM THE 48 KIB PC!\n':
        raise ValueError('unexpected filter output')
    print(output.decode(), end='')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('guest', type=Path, help='verified floppy directory from bench86.mjs')
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        parser.error('requires Linux x86-64')
    with TemporaryDirectory() as folder:
        verify(args.guest, Path(folder))
