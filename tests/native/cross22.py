"""Guard the DOS cross-build with the E18 Unicorn harness."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from measure18 import invoke
from build18 import ROOT, loader, seed, stage


def cross(tmp_path):
    affine = (ROOT/'examples/affine.tw').read_bytes()
    seed(tmp_path)
    source = subprocess.check_output(['node', '-e',
        "process.stdout.write(require('./tools/output17').source('emit64'))"], cwd=ROOT)
    (tmp_path/'X.TW').write_bytes(source)
    (tmp_path/'A.TW').write_bytes(affine)

    def run(key, src, dest):
        row = invoke(key, loader(key, 4), tmp_path, tmp_path/src, tmp_path/dest,
                     dos=2, short=True, trace=True)
        assert row['status'] == 0 and row['data'] == 4096
        print(dest, row)
        return (tmp_path/dest).read_bytes()

    wasm = run('C', 'X.TW', 'X.WAS')
    assert wasm == stage('twc.js', source)
    raw = run('E', 'X.WAS', 'X.BIN')
    assert raw == stage('emit86.js', wasm, '-Oz')
    # The E18 loader uses a fixed file name in this disposable directory.
    (tmp_path/'TWE.BIN').write_bytes(raw)
    target = run('C', 'A.TW', 'A.WAS')
    assert target == stage('twc.js', affine)
    assert run('E', 'A.WAS', 'A.BIN') == stage('emit64.js', target)
    # Force backwards patching across many output blocks and input refills.
    for name, src in [('MOD', 'src/frontend/module.tw'), ('SELF', 'src/backend/emit64.tw')]:
        source = (ROOT/src).read_bytes()
        (tmp_path/f'{name}.TW').write_bytes(source)
        target = run('C', f'{name}.TW', f'{name}.WAS')
        assert target == stage('twc.js', source)
        assert run('E', f'{name}.WAS', f'{name}.BIN') == stage('emit64.js', target)


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        cross(Path(folder))
