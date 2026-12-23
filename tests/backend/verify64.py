"""Check the DOS recovery files and run the two full-memory filters."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
from dosbox import dosbox


def verify(folder, guest):
    dos = folder/'dos'
    names = json.loads((dos/'files.json').read_text())['ref']
    for name in names:
        if (guest/name).read_bytes() != (dos/'ref'/name).read_bytes():
            raise ValueError('guest mismatch for '+name)
    for first,second in [('GEN','AGAIN'),('FIN','FINAL')]:
        assert (guest/(first+'.BIN')).read_bytes() == (guest/(second+'.BIN')).read_bytes()
    print(len(names),'files verified including both generations')
    with TemporaryDirectory() as tmp:
        disk = Path(tmp)
        # Relink a size-changing edit in a fresh directory. No address map,
        # workstation linker or replacement loader participates in this test.
        for name in ('AWN.EXE','GEN.EXE','PAGE.EXE','GEN.LST'):
            shutil.copyfile(dos/'A'/name,disk/name)
        for name in ('AWN.BIN','GEN.BIN','FIN.BIN','STREAM.WAS','EXPR.WAS','STMT.WAS','MODULE.WAS'):
            shutil.copyfile(guest/name,disk/name)
        lex = (dos/'A/LEX.TW').read_bytes()
        lex = lex.replace(b'export fn keyword(',
                          b'fn loopToken(x:i32) -> i32 { return x==0x70657473 }\nexport fn keyword(')
        (disk/'LEX.TW').write_bytes(lex.replace(b'lo==0x6e616373',b'loopToken(lo)'))
        src = (dos/'B/SUM.TW').read_bytes()
        (disk/'STEP.TW').write_bytes(src.replace(b'scan i,s',b'step i,s'))
        for name in ('SUM.EXE','BAD.EXE'):
            shutil.copyfile(guest/name,disk/name)
        (disk/'INPUT.DAT').write_bytes(b'ABCD')
        (disk/'RUN.BAT').write_bytes(
            b'@echo off\r\nGEN <LEX.TW >LEX.WAS\r\nif errorlevel 1 exit\r\n'
            b'AWN <GEN.LST >EDIT.BIN\r\nif errorlevel 1 exit\r\n'
            b'REN GEN.BIN ORIG.BIN\r\nREN EDIT.BIN GEN.BIN\r\n'
            b'PAGE <STEP.TW >STEP.WAS\r\nif errorlevel 1 exit\r\n'
            b'SUM <INPUT.DAT >SUM.OUT\r\nif errorlevel 1 exit\r\n'
            b'BAD <INPUT.DAT >BAD.OUT\r\nif errorlevel 254 exit\r\n'
            b'if not errorlevel 253 exit\r\necho PASS >DONE.TXT\r\nexit\r\n')
        env = dict(os.environ,HOME=tmp,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
        subprocess.run([*dosbox(),'-c',f'mount c "{disk}"','-c','c:','-c','cycles 100000','-c','run.bat'],
                       cwd=tmp,env=env,capture_output=True,check=True,timeout=110)
        assert (disk/'DONE.TXT').read_bytes().strip()==b'PASS'
        size = (disk/'GEN.BIN').stat().st_size
        assert size != (guest/'GEN.BIN').stat().st_size
        assert (disk/'STEP.WAS').read_bytes()==(guest/'SUM.WAS').read_bytes()
        print('Edited parser',size,'bytes. STEP reproduced SUM.WAS.')
        assert (disk/'SUM.OUT').read_bytes()==sum(b'ABCD').to_bytes(4,'little')
        assert (disk/'BAD.OUT').read_bytes()==b''
        print('Checked sum returned 266 and invalidated index exited 253.')


if __name__=='__main__':
    guest = Path(sys.argv[1]).resolve()
    verify(guest.parent.parent,guest)
