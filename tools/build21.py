"""Prepare DOS 2 trials. All third-party inputs and binaries stay under build/."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from build import ROOT, binutil, cmd
from build18 import loader
from build19 import probe

MS = '2d04cacc5322951f187bb17e017c12920ac8ebe2'
BIOS = 'f20e8e0b08bf4df09f78e7f83dfc0cc702b2eb27'
OUT = ROOT/'build'


def blob(repo, revision, path):
    return subprocess.check_output(['git', '-C', repo, 'show', revision+':'+path])


def geometry(text):
    # Pinned DOSBIOS defaults to 1.44 MiB. Match the FAT12 BPB in bench86.
    fields = {'sectors per cluster': ('0x01','0x02'), 'number of dir entries': ('0x00e0','0x0070'),
              'number of sectors': ('0x0b40','0x02d0'), 'media descriptor': ('0xf0','0xfd'),
              'sectors per FAT': ('0x0009','0x0002')}
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        for field, (old, new) in fields.items():
            if field in line:
                lines[i] = line.replace(old,new)
    text = ''.join(lines).replace('[cs:nsect], 18','[cs:nsect], 9')
    # Transfer one sector per BIOS request. Keep the original routine after
    # the return so the measured loader layout is reproducible.
    return text.replace('split:', 'split: mov word [cs:ccnt],1\n ret\noldsplit:', 1)


def system_files(ms, bios):
    for name in ('COMMAND.COM','MSDOS.SYS'):
        (OUT/name).write_bytes(blob(ms, MS, 'v2.0/bin/'+name))
    with TemporaryDirectory() as wd:
        folder = Path(wd)
        names = subprocess.check_output(['git','-C',bios,'ls-tree','-r','--name-only',BIOS,
                                         'bios','boot/boot.asm','newinit/NEWINIT.BIN'])
        for name in names.decode().splitlines():
            data = blob(bios, BIOS, name)
            if name=='bios/floppy.asm':
                data = geometry(data.decode()).encode()
            # AUX and PRN are reserved device names on Windows.
            for device in ('aux','prn'):
                old = 'bios/'+device+'.asm'
                new = 'bios/tw_'+device+'.asm'
                name = name.replace(old,new)
                if name=='bios/dosbios.asm':
                    data = data.replace(old.encode(),new.encode())
            target = folder/name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(data)
        (folder/'bios/version.asm').write_text('ver0 equ 0x'+BIOS[:4]+'\nver1 equ 0x'+BIOS[4:8]+'\n')
        for src, name in [('bios/dosbios.asm','IO.SYS'), ('boot/boot.asm','BOOT.BIN')]:
            cmd([binutil('nasm'),'-o',OUT/name,src],wd)


def tools():
    subprocess.run([sys.executable, ROOT/'tools/build19.py'], check=True)
    if (OUT/'e18/TWC.BIN').stat().st_size >= 17*1024:
        raise ValueError('compiler exceeds the 17 KiB slot')
    (OUT/'TWC17.EXE').write_bytes(loader('C',4,small_code=True))
    (OUT/'MEM2.COM').write_bytes(probe(version=True))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--system-only',action='store_true')
    parser.add_argument('--tools-only',action='store_true')
    args = parser.parse_args()
    if args.system_only and args.tools_only:
        parser.error('select at most one build stage')
    OUT.mkdir(exist_ok=True)
    if not args.tools_only:
        system_files(OUT/'msdos21', OUT/'dosbios21')
    if not args.system_only:
        tools()
