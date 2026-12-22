"""Guard the DOS cross-build with the E18 Unicorn harness."""
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory

from measure18 import invoke
from build18 import ROOT, loader, seed, stage


def cross(tmp_path):
    affine = (ROOT/'examples/affine.tw').read_bytes()
    seed(tmp_path)

    def run(key, src, dest):
        row = invoke(key, loader(key, 4), tmp_path, tmp_path/src, tmp_path/dest,
                     dos=2, short=True, trace=True)
        assert row['status'] == 0 and row['data'] == 4096
        print(dest, row)
        return (tmp_path/dest).read_bytes()

    def build(name, tool):
        source = subprocess.check_output(['node', '-e',
            "process.stdout.write(require('./tools/output17').source(process.argv[1]))", tool], cwd=ROOT)
        (tmp_path/f'{name}.TW').write_bytes(source)
        wasm = run('C', f'{name}.TW', f'{name}.WAS')
        assert wasm == stage('twc.js', source)
        raw = run('E', f'{name}.WAS', f'{name}.BIN')
        assert raw == stage('emit86.js', wasm, '-Oz')
        return raw

    # Build both tools before replacing the E18 loader inputs.
    emitter = build('X', 'emit64')
    packager = build('P', 'pack64')
    (tmp_path/'TWE.BIN').write_bytes(emitter)
    (tmp_path/'TWP.BIN').write_bytes(packager)
    (tmp_path/'A.TW').write_bytes(affine)
    target = run('C', 'A.TW', 'A.WAS')
    assert target == stage('twc.js', affine)
    assert run('E', 'A.WAS', 'A.BIN') == stage('emit64.js', target)
    # Force backwards patching across many output blocks and input refills.
    for name, src in [('MOD', 'src/frontend/module.tw'), ('SELF', 'src/backend/emit64.tw'),
                      ('PACK', 'src/backend/pack64.tw'), ('UPPER', 'examples/upper.tw')]:
        source = (ROOT/src).read_bytes()
        (tmp_path/f'{name}.TW').write_bytes(source)
        target = run('C', f'{name}.TW', f'{name}.WAS')
        assert target == stage('twc.js', source)
        raw = run('E', f'{name}.WAS', f'{name}.BIN')
        assert raw == stage('emit64.js', target)
        assert run('P', f'{name}.BIN', f'{name}.ELF') == stage('pack64.js', raw)
    if platform.system() == 'Linux' and platform.machine() == 'x86_64':
        for name in ('MOD', 'SELF', 'PACK', 'UPPER'):
            (tmp_path/f'{name}.ELF').chmod(0o755)
        data = (ROOT/'examples/upper.tw').read_bytes()
        for name in ('MOD', 'SELF', 'PACK'):
            data = subprocess.check_output([tmp_path/f'{name}.ELF'], input=data, timeout=10)
        assert data == (tmp_path/'UPPER.ELF').read_bytes()
        assert subprocess.check_output([tmp_path/'UPPER.ELF'], input=b'TurboWAT!', timeout=10) == b'TURBOWAT!'


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        cross(Path(folder))
