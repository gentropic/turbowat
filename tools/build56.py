"""E56 DOS filters. Keep the workstation references off the build floppy."""
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from build18 import ROOT, loader, stage
from build52 import source
from build55 import build as compact


def streaming(tool):
    return subprocess.check_output(
        ['node', '-e', "process.stdout.write(require('./tools/output17').source(process.argv[1]))",
         tool], cwd=ROOT).decode().replace('\r\n', '\n')


def build(folder):
    system, work, ref = (folder/name for name in ('A', 'B', 'ref'))
    for path in (system, work, ref):
        path.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        compact(Path(tmp))
        (system/'AWC.BIN').write_bytes((Path(tmp)/'AWC.BIN').read_bytes())
    (system/'AWC.EXE').write_bytes(loader('C', 3, system_drive=True, application_tools=True,
                                          named=True, packed=True, wide=True))
    for key, src, limit in [('E', source('emit86', text=streaming('emit86'), dos=True), 16384),
                            ('P', streaming('pack86').encode(), 4096)]:
        wasm = stage('twc.js', src, ROOT/'bootstrap/module.wasm')
        raw = stage('emit86.js', wasm, '-Oz')
        name = 'TW'+key
        if len(raw) >= limit:
            raise ValueError(f'{name} needs {len(raw)} bytes, slot {limit}')
        (system/f'{name}.BIN').write_bytes(raw)
        (system/f'{name}.EXE').write_bytes(loader(key, 4, system_drive=True))
    emitter = folder/'emit56.wasm'
    emitter.write_bytes(stage('twc.js', source('emit86', dos=True)))
    for name in ('SUM', 'BAD'):
        src = (ROOT/'tests/fixtures'/f'{name.lower()}56.tw').read_bytes()
        (work/f'{name}.TW').write_bytes(src)
        wasm = stage('slice54.js', src)
        raw = stage('emit86.js', wasm, '-Oz', emitter)
        exe = stage('pack86.js', raw)
        for ext, data in [('WAS', wasm), ('BIN', raw), ('EXE', exe)]:
            (ref/f'{name}.{ext}').write_bytes(data)
    sample = b'ABCD'
    (ref/'INPUT.DAT').write_bytes(sample)
    (ref/'SUM.OUT').write_bytes(sum(sample).to_bytes(4, 'little'))
    (ref/'BAD.OUT').write_bytes(b'')


if __name__ == '__main__':
    build(ROOT/'build/e56')
