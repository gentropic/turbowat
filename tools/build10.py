"""Bootstrap baseline DOS tools using the Wasm frontend, Node and GNU ELF binutils."""
import subprocess

from dos06 import ROOT, image


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    emitter = out/'emit86.wasm'
    for name, source, exe in [
        ('emit86', 'src/backend/emit86.tw', 'TWE.EXE'),
        ('module', 'src/frontend/module.tw', 'TWC.EXE'),
        ('calls', 'examples/calls.tw', None),
    ]:
        wasm = subprocess.check_output(['node', ROOT/'tools/twc.js'], input=(ROOT/source).read_bytes())
        (out/f'{name}.wasm').write_bytes(wasm)
        raw = subprocess.check_output(['node', ROOT/'tools/emit86.js', emitter], input=wasm)
        (out/f'{name}.bin').write_bytes(raw)
        print(name, len(wasm), 'Wasm bytes,', len(raw), 'native bytes')
        if exe:
            binary = image(raw)
            (out/exe).write_bytes(binary)
            print(exe, len(binary), 'bytes')


if __name__ == '__main__':
    build(ROOT/'build/e10')
