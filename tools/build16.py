"""Build the E16 experimental DOS filters with refillable stdin windows."""
import argparse
import subprocess

from dos06 import ROOT, image


def build(out, chunk=512):
    out.mkdir(parents=True, exist_ok=True)
    for tool, name, base, capacity in [('twc', 'TWCR', 2672, 2624), ('emit86', 'TWER', 608, 592),
                                       ('pack86', 'TWPR', 36, 32)]:
        wasm = subprocess.check_output(
            ['node', '-e', "process.stdout.write(require('./tools/refill').compile(process.argv[1]))",
             tool], cwd=ROOT)
        raw = subprocess.check_output(['node', ROOT/'tools/emit86.js', '-Oz'], input=wasm)
        exe = image(raw, command_tail=True, refill=(chunk, base, capacity))
        (out/f'{name}.EXE').write_bytes(exe)
        print(name, len(exe), 'bytes, input window', chunk)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chunk', type=int, default=512)
    build(ROOT/'build/e16', parser.parse_args().chunk)
