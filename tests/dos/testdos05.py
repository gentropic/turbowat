"""Run the DOS-hosted frontend on the compiler and sample sources."""
from dos05 import image,ROOT
from tempfile import TemporaryDirectory
from pathlib import Path
from dosbox import dosbox
from time import monotonic
import os,subprocess
if not __debug__: raise RuntimeError('assertions required')
with TemporaryDirectory() as tmp:
    d=Path(tmp)
    exe=image((ROOT/'tests/fixtures/module86c.bin').read_bytes())
    assert exe==(ROOT/'tests/fixtures/TWC05.EXE').read_bytes()
    (d/'TWC.EXE').write_bytes(exe)
    fixtures=['module','lexer','expr','body']
    lines=['@echo off']
    for name in fixtures:
        (d/(name.upper()+'.TW')).write_bytes((ROOT/'src/frontend'/(name+'.tw')).read_bytes())
        lines.extend([f'twc < {name}.tw > {name}.was','if errorlevel 1 goto bad'])
    (d/'BAD.TW').write_bytes(b'export fn run(n:i32)->i32{return missing}')
    (d/'BIG.TW').write_bytes(b' '*61440)
    lines+=['twc < bad.tw > bad.was','if errorlevel 4 goto bad','if not errorlevel 3 goto bad',
            'twc < big.tw > big.was','if errorlevel 255 goto bad','if not errorlevel 254 goto bad',
            'echo pass>done.txt',':bad','exit']
    (d/'TEST.BAT').write_bytes(('\r\n'.join(lines)+'\r\n').encode())
    env=dict(os.environ,HOME=tmp,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    t=monotonic()
    subprocess.run([*dosbox(),'-c',f'mount c "{tmp}"','-c','c:',
                    '-c','cycles max','-c','test.bat'],env=env,check=True,timeout=70,capture_output=True)
    print('DOSBox elapsed for batch including startup',round(monotonic()-t,3),'s')
    for name in fixtures:
        data=(d/(name.upper()+'.WAS')).read_bytes()
        folder='bootstrap' if name=='module' else 'tests/fixtures'
        assert data==(ROOT/folder/(name+'.wasm')).read_bytes(),(name,len(data))
        print('PASS',name,len(data))
    assert (d/'DONE.TXT').exists() and not (d/'BAD.WAS').stat().st_size and not (d/'BIG.WAS').stat().st_size
    print('PASS unknown name and oversize input')
