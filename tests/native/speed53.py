"""E53. Generate two versions of the same bounded byte sum for the XT timer."""
import json
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

from check import ROOT, ZERO, xt
from roundtrip import leb
from speed26 import assemble
from test05 import host, js
from test07 import wrap

sys.path.insert(0, str(ROOT/'tools'))
from build18 import stage
from build52 import build

BASE = 65534
CAPACITY = len(ZERO) - BASE
DATA = bytes(range(256)) * 256 + b'\x00\x01'
MEMORY = ZERO[:BASE] + DATA
N = 1024


def const(x):
    return b'\x41' + leb(x, signed=True)


def kernel(reuse, *, ahead=False):
    """Only the unchanged induction variable of this exact loop is proven."""
    count, i, total = b'\x20\x00', b'\x20\x01', b'\x20\x02'
    add, lt, guard = b'\x6a', b'\x49', bytes.fromhex('0440 05 00 0b')
    # Validate the whole view once, including the empty slice.
    code = count + const(CAPACITY + 1) + lt + guard
    code += bytes.fromhex('0240 0340') + i + count + lt + bytes.fromhex('45 0d01')
    index = i + const(1) + add if ahead else i
    if not reuse or ahead:
        code += index + count + lt + guard
    code += total + const(BASE) + index + add + bytes.fromhex('2d0000 6a 2102')
    if ahead:
        # Commit each successful prefix before the next potentially failing read.
        code += const(16) + total + bytes.fromhex('360200')
    code += i + const(1) + add + bytes.fromhex('2101 0c00 0b 0b') + total
    return wrap(code, locals=bytes.fromhex('01 02 7f'))


def images(folder, wasm):
    return (stage('emit86.js', wasm, '-O2', folder/'emit86.wasm'),
            stage('emit64.js', wasm, folder/'emit64.wasm'))


def prepare(out):
    records = []
    build(out)
    with TemporaryDirectory() as tmp:
        for num, mode in enumerate(('per-read', 'loop')):
            wasm = kernel(reuse=mode == 'loop')
            raw, x64 = images(out, wasm)
            module = out/f'{mode}.wasm'
            module.write_bytes(wasm)
            expected = sum(DATA[:N])
            answer = (expected, MEMORY)
            if host(js(module), N, MEMORY) != answer or xt(raw, N, MEMORY) != answer:
                raise ValueError(f'{mode} failed before timing')
            timer = assemble(Path(tmp), 'timer.s', input=N, expected=expected, entry=0, slice53=1)
            stem = f'S{num:02}'
            (out/f'{stem}.COM').write_bytes(timer + raw)
            records.append(dict(stem=stem, case='sum', mode=mode, n=N, expected=expected,
                                bytes=len(raw), wasm=len(wasm), x64=len(x64)))
    (out/'cases.json').write_text(json.dumps(records, indent=2)+'\n')


if __name__ == '__main__':
    prepare(ROOT/'build/e53')
