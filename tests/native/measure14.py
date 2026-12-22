"""E14 stack probes for trusted local tools. Run separately from the timed XT."""
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from check import ROOT, xt


def measure(work, flag):
    subprocess.run(['node', ROOT/'tools/build11.js', flag, work], check=True)
    images = {name: (work/f'{name}.bin').read_bytes() for name in ('module', 'emit86', 'pack86')}

    def stage(tool, data, expected, label):
        # Model DOS file buffers and the meaningful part of the PSP command tail.
        mem = bytearray(131072)
        struct.pack_into('<4I', mem, 0, 4096, 65536, 65535, 0x4f540000)
        if tool == 'emit86':
            mem[36:41] = bytes([4]) + b' ' + flag.encode('ascii')
        mem[4096:4096+len(data)] = data
        size, after = xt(images[tool], len(data), bytes(mem), f'{flag} {tool} on {label}')
        output = after[65536:65536+size]
        if size != len(expected) or output != expected:
            raise ValueError(f'{flag} {tool} on {label} mismatch')
        return output

    for name, folder, exe in [
        ('module', 'src/frontend', 'TWC.EXE'),
        ('emit86', 'src/backend', 'TWE.EXE'),
        ('pack86', 'src/backend', 'TWP.EXE'),
        ('calls', 'examples', None),
    ]:
        source = (ROOT/folder/f'{name}.tw').read_bytes()
        wasm = stage('module', source, (work/f'{name}.wasm').read_bytes(), name)
        raw = stage('emit86', wasm, (work/f'{name}.bin').read_bytes(), name)
        if exe:
            stage('pack86', raw, (work/exe).read_bytes(), name)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as directory:
        for mode in ('-O0', '-Os', '-Oz'):
            measure(Path(directory), mode)
