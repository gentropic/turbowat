"""Rebuild the DOS host from the dense raw parser and GNU binutils."""
from pathlib import Path
from tempfile import TemporaryDirectory
from build import binutil,cmd,mz,ROOT
def image(raw):
    with TemporaryDirectory() as tmp:
        wd=Path(tmp)
        (wd/'module86c.bin').write_bytes(raw)
        cmd([binutil('as'),'--32','--divide',ROOT/'src/adapters/twc.s','-o','tw.o'],wd)
        cmd([binutil('ld'),'-m','elf_i386','--oformat','binary','-Ttext','0','-e','0','tw.o','-o','tw.bin'],wd)
        return mz((wd/'tw.bin').read_bytes())
if __name__=='__main__':
    exe=image((ROOT/'tests/fixtures/module86d.bin').read_bytes())
    (ROOT/'build').mkdir(exist_ok=True)
    (ROOT/'build/TWC.EXE').write_bytes(exe)
    print('TWC.EXE',len(exe),'bytes')
