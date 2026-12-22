"""Stage the two-drive DOS workstation without distributing system files."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from build import ROOT
from build18 import loader, seed


def workstation(folder):
    system, work = folder/'A', folder/'B'
    for drive in (system, work):
        drive.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as wd:
        source = Path(wd)
        seed(source)
        for key in 'CEP':
            tool = 'TW'+key
            if key == 'C' and (source/'TWC.BIN').stat().st_size >= 17*1024:
                raise ValueError('compiler exceeds the 17 KiB slot')
            shutil.copyfile(source/(tool+'.BIN'), system/(tool+'.BIN'))
            shutil.copyfile(source/(tool+'.TW'), work/(tool+'.TW'))
            # TW opens the seed on A. NEW opens the rebuilt BIN on B.
            for prefix in ('TW', 'NEW'):
                exe = loader(key, 4, small_code=True, system_drive=prefix=='TW')
                (system/(prefix+key+'.EXE')).write_bytes(exe)
        shutil.copyfile(source/'MOD.TW', work/'MOD.TW')
    batch = ['B:']
    for key in 'CEP':
        tool = 'TW'+key
        batch += [f'A:TWC <{tool}.TW >{tool}.WAS', 'if errorlevel 1 goto fail',
                  f'A:TWE <{tool}.WAS >{tool}.BIN', 'if errorlevel 1 goto fail',
                  'rem NEW'+key]
    batch += ['A:NEWC <MOD.TW >MOD.WAS', 'if errorlevel 1 goto fail',
              'A:NEWE <MOD.WAS >MOD.BIN', 'if errorlevel 1 goto fail',
              'A:NEWP <MOD.BIN >MOD.EXE', 'if errorlevel 1 goto fail',
              'echo Rebuild complete', 'goto finished', ':fail',
              'echo Rebuild failed', ':finished', '']
    (system/'REBUILD.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))


if __name__ == '__main__':
    workstation(ROOT/'build/e34')
