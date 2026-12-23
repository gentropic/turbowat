"""E57. Two 8086 encodings of the same compiler, with one timed loader."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build18 import ROOT, loader, stage
from build55 import build as compact


def build(folder):
    folder.mkdir(parents=True, exist_ok=True)
    host = loader('C', 3, application_tools=True, named=True, packed=True, wide=True,
                  system_drive=True, slice54=True, timed57=True)
    if host.count(b'AWC.BIN') != 1:
        raise ValueError('Expected a single compiler filename')
    with TemporaryDirectory() as tmp:
        kit = Path(tmp)
        compact(kit)
        self_wasm = (kit/'AWC.WAS').read_bytes()
        for label, binary in [('A54', stage('emit86.js', self_wasm, '-Oz')),
                              ('A55', (kit/'AWC.BIN').read_bytes())]:
            if len(binary) >= 20480:
                raise ValueError('Compiler exceeds code slot')
            (folder/f'{label}.EXE').write_bytes(host.replace(b'AWC.BIN', f'{label}.BIN'.encode()))
            (folder/f'{label}.BIN').write_bytes(binary)
        cases = {
            'SUM': (ROOT/'examples/sum.tw').read_bytes(),
            'SLICE': (ROOT/'tests/fixtures/sum54.tw').read_bytes(),
            'UNIT': (b'export fn run(n:i32) -> i32 {\n    let x = n\n' +
                     b'    x = x*3+1\n'*256 + b'    return x\n}\n'),
            'SELF': (kit/'AWC.TW').read_bytes(),
        }
        for name, src in cases.items():
            wasm = stage('slice54.js', src)
            if name == 'SELF' and wasm != self_wasm:
                raise ValueError('Compiler no longer reproduces its own Wasm')
            (folder/f'{name}.TW').write_bytes(src)
            (folder/f'{name}.WAS').write_bytes(wasm)
        (folder/'cases.json').write_text(json.dumps(list(cases))+'\n')


if __name__ == '__main__':
    build(ROOT/'build/e57')
