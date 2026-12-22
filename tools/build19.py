"""Prepare the public files for the private E19 XT floppy experiment."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from build import ROOT, binutil, cmd
from build18 import seed


def probe(*, version=False):
    with TemporaryDirectory() as wd:
        options = ['--defsym', 'version=1'] if version else []
        cmd([binutil('as'), '--32', *options, ROOT/'src/adapters/mem19.s', '-o', 'mem.o'], wd)
        cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0x100',
             '-e', '0x100', 'mem.o', '-o', 'mem.com'], wd)
        return (Path(wd)/'mem.com').read_bytes()


if __name__ == '__main__':
    folder = ROOT/'build/e18'
    seed(folder)
    (folder/'MEM.COM').write_bytes(probe())
    subprocess.run(['node', ROOT/'tools/build11.js', '-Oz'], cwd=ROOT, check=True)
