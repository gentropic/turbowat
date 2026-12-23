"""Compare E47 and E06 after removing their different startup paragraphs."""
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build18 import ROOT
from segments import link


def normalized(exe,first):
    count,header = struct.unpack_from('<HH',exe,6)
    code = bytearray(exe[16*(header+first):])
    relocations = []
    # The startup relocation is specific to each host.
    for i in range(1,count):
        off,seg = struct.unpack_from('<HH',exe,28+4*i)
        pos = 16*(seg-first)+off
        target, = struct.unpack_from('<H',code,pos)
        struct.pack_into('<H',code,pos,target-first)
        relocations.append(pos)
    return code,relocations


def compare(wasm,exe):
    with TemporaryDirectory() as tmp:
        back = Path(tmp)/'back'
        ref = Path(tmp)/'ref.exe'
        subprocess.run(['cc','-std=c99',ROOT/'seed/back.c','-o',back],check=True)
        with wasm.open('rb') as stream:
            stats = link(stream,ref,back,limit=128)
        assert len(stats['segments'])==2 and stats['far']==2
        reference = ref.read_bytes()
        first = (len(reference)//16-struct.unpack_from('<H',reference,8)[0]
                 -sum((size+15)//16 for size in stats['segments']))
        assert normalized(reference,first)==normalized(exe.read_bytes(),45)


if __name__=='__main__':
    import sys
    compare(*map(Path,sys.argv[1:]))
