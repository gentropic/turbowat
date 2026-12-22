"""Create a cross-segment test that fits in the DOS frontend input buffer."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os,shutil,struct,subprocess
from test06 import big_source
from segments import link
from check import ROOT,call,ZERO

def main():
    src=big_source().replace('x=x+1 '*4800,'x=x+3 '*1800).encode()
    with TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/'CROSS.TW').write_bytes(src)
        shutil.copy(ROOT/'TWC.EXE',d/'TWC.EXE')
        shutil.copy(ROOT/'TWM.EXE',d/'TWM.EXE')
        wasm=call(['node',str(ROOT/'twc.js')],src)[0]
        (d/'CROSS.WAS').write_bytes(wasm)
        with (d/'CROSS.WAS').open('rb') as inp:
            report=link(inp,d/'CROSS.EXE',ROOT/'back')
        print('source',len(src),'Wasm',len(wasm),report)
        assert len(report['segments'])==3
        output=struct.pack('<I',0x12340000+3*1800*3+7)
        data=call(['node',str(ROOT/'runner.js'),str(d/'CROSS.WAS'),'0'],ZERO)[0]
        assert data[:4]==output
        (d/'CHECK.BAT').write_bytes(b'@echo off\r\ntwc < cross.tw > one.was\r\nif errorlevel 1 goto end\r\ntwm < cross.tw > two.was\r\nif errorlevel 1 goto end\r\ncross > result.bin\r\nif errorlevel 1 goto end\r\necho pass>ok.txt\r\n:end\r\nexit\r\n')
        subprocess.run([os.environ.get('DOSBOX','dosbox'),'-c','mount c '+tmp,'-c','c:','-c','cycles max','-c','check.bat'],
            capture_output=True,check=True,timeout=90,env=dict(os.environ,HOME=tmp,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy'))
        assert (d/'OK.TXT').exists()
        assert (d/'ONE.WAS').read_bytes()==wasm==(d/'TWO.WAS').read_bytes()
        assert (d/'RESULT.BIN').read_bytes()==output
        print('PASS both DOS frontends match Node, DOS executable matches V8',output.hex(' '))
        for name in ['CROSS.TW','CROSS.WAS','CROSS.EXE','RESULT.BIN']:
            shutil.copy(d/name,ROOT/name)
if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    main()
