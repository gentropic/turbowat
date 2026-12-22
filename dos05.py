"""Rebuild the DOS host from the compact raw parser and GNU binutils."""
from pathlib import Path
from tempfile import TemporaryDirectory
from build import cmd,mz,ROOT
def image(raw):
    with TemporaryDirectory() as tmp:
        wd=Path(tmp)
        (wd/'module86c.bin').write_bytes(raw)
        cmd(['as','--32',ROOT/'adapters/twc.s','-o','tw.o'],wd)
        cmd(['ld','-m','elf_i386','--oformat','binary','-Ttext','0','-e','0','tw.o','-o','tw.bin'],wd)
        return mz((wd/'tw.bin').read_bytes())
if __name__=='__main__':
    exe=image((ROOT/'module86c.bin').read_bytes())
    (ROOT/'TWC05.EXE').write_bytes(exe)
    print('TWC.EXE',len(exe),'bytes')
