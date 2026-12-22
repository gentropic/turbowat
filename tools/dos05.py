"""Rebuild the DOS host from the compact raw parser and GNU binutils."""
from dos06 import ROOT, image

if __name__=='__main__':
    exe=image((ROOT/'tests/fixtures/module86c.bin').read_bytes())
    (ROOT/'build').mkdir(exist_ok=True)
    (ROOT/'build/TWC05.EXE').write_bytes(exe)
    print('TWC05.EXE',len(exe),'bytes')
