"""Rebuild the DOS host from the dense raw parser and GNU binutils."""
from pathlib import Path
from tempfile import TemporaryDirectory
from build import binutil,cmd,mz,ROOT
def image(raw, *, bench=False, command_tail=False, refill=None):
    with TemporaryDirectory() as tmp:
        wd=Path(tmp)
        (wd/'module86c.bin').write_bytes(raw)
        options=['--defsym','bench=1'] if bench else []
        if command_tail: options += ['--defsym','command_tail=1']
        if refill is not None:
            refill_size, base, capacity = refill
            if bench or not command_tail or not 1 <= refill_size <= 8192:
                raise ValueError('invalid DOS refill configuration')
            if raw[:3] != b'\x52\x50\xe8' or raw[5:9] != b'\xc3\x55\x89\xe5':
                raise ValueError('expected E16 entry and function prologue')
            options += ['--defsym', f'refill_size={refill_size}', '--defsym', f'refill_base={base}',
                        '--defsym', f'refill_cap={capacity}']
        cmd([binutil('as'),'--32','--divide',*options,ROOT/'src/adapters/twc.s','-o','tw.o'],wd)
        cmd([binutil('ld'),'-m','elf_i386','--oformat','binary','-Ttext','0','-e','0','tw.o','-o','tw.bin'],wd)
        return mz((wd/'tw.bin').read_bytes())
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bench',action='store_true',help='build both BIOS-timed variants')
    args=parser.parse_args()
    (ROOT/'build').mkdir(exist_ok=True)
    targets={'c':'BENCHC.EXE','d':'BENCHD.EXE'} if args.bench else {'d':'TWC.EXE'}
    for mode,name in targets.items():
        exe=image((ROOT/f'tests/fixtures/module86{mode}.bin').read_bytes(),bench=args.bench)
        (ROOT/'build'/name).write_bytes(exe)
        print(name,len(exe),'bytes')
