"""Build the DOS emitter and cross-check the single-function examples on Linux."""
import subprocess

from dos06 import ROOT, image


def build(out, back):
    out.mkdir(parents=True, exist_ok=True)
    for name, source in [('emit86', 'src/backend/emit86.tw'), ('affine', 'examples/affine.tw'),
                         ('sum', 'examples/sum.tw')]:
        wasm = subprocess.check_output(['node', ROOT / 'tools/twc.js'], input=(ROOT / source).read_bytes())
        (out / f'{name}.wasm').write_bytes(wasm)
        mode = '86d' if name == 'emit86' else '86'
        subprocess.run([back, mode, out / f'{name}.bin'], input=wasm, check=True)
        if mode == '86':
            emitted = subprocess.check_output(
                ['node', ROOT / 'tools/emit86.js', out / 'emit86.wasm'], input=wasm)
            if emitted != (out / f'{name}.bin').read_bytes():
                raise ValueError(f'{name} output differs from back.c mode 86')
            print(name, len(emitted), 'bytes verified')
    exe = image((out / 'emit86.bin').read_bytes())
    (out / 'TWE.EXE').write_bytes(exe)
    print('TWE.EXE', len(exe), 'bytes')


if __name__ == '__main__':
    build(ROOT / 'build', ROOT / 'build/back')
