from build import ROOT
from pathlib import Path
from dosbox import dosbox
from tempfile import TemporaryDirectory
import os,shutil,subprocess
if not __debug__: raise RuntimeError('assertions required')
with TemporaryDirectory() as tmp:
    d=Path(tmp)
    folder={'decode.tw':'src/backend', 'decoder.rpt':'tests/fixtures', 'frontend.rpt':'tests/fixtures'}
    for name in ('TWC.EXE','TWD.EXE','decode.tw','module.wasm','decoder.rpt','frontend.rpt'):
        shutil.copy(ROOT/folder.get(name,'bootstrap')/name,d/name.upper().replace('WASM','WAS'))
    (d/'BAD.WAS').write_bytes(b'\0asm\1\0\0')
    lines=['@echo off','twc < decode.tw > rebuilt.was','if errorlevel 1 goto end',
           'twd < rebuilt.was > self.txt','if errorlevel 1 goto end',
           'twd < module.was > module.txt','if errorlevel 1 goto end',
           'twd < bad.was > bad.txt','if errorlevel 3 goto end','if not errorlevel 2 goto end',
           'echo done>ok.txt',':end','exit']
    (d/'TEST.BAT').write_bytes(('\r\n'.join(lines)+'\r\n').encode())
    subprocess.run([*dosbox(),'-c',f'mount c "{tmp}"','-c','c:','-c','cycles max','-c','test.bat'],
                   env=dict(os.environ,HOME=tmp,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy'),
                   capture_output=True,timeout=90,check=True)
    for got,reference in [('REBUILT.WAS','decode.wasm'),('SELF.TXT','decoder.rpt'),('MODULE.TXT','frontend.rpt')]:
        data=(d/got).read_bytes()
        assert data==(ROOT/('bootstrap' if reference=='decode.wasm' else 'tests/fixtures')/reference).read_bytes(),(got,len(data))
        print('PASS DOSBox',got,len(data),'bytes')
    assert (d/'OK.TXT').exists() and not (d/'BAD.TXT').stat().st_size
    print('PASS truncated header status 2 and no output')
