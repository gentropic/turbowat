"""Exercise the recovered DOS compiler, loaders and demo on a larger DOS host."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
from dosbox import dosbox


def verify(folder,guest):
    dos = folder/'dos'
    files = json.loads((dos/'files.json').read_text())
    with TemporaryDirectory() as wd:
        work = Path(wd)
        system,disk = work/'A',work/'B'
        system.mkdir()
        disk.mkdir()
        # No seed BINs or precompiled application tools on A.
        for name in ['MKWAT','AWS','AWL','AWP','AWC']:
            shutil.copy(dos/'A'/(name+'.EXE'),system)
        for name in files['B']:
            shutil.copy(dos/'B'/name,disk)
        if 'MOD.TW' in files['A']:
            shutil.copy(dos/'A/MOD.TW',disk)
        for name in files['ref']:
            data = (guest/name).read_bytes()
            if data!=(dos/'ref'/name).read_bytes():
                raise ValueError(f'guest mismatch for {name}')
            (disk/name).write_bytes(data)
        batch = ['B:']
        if 'SUM.EXE' in files['ref']:
            (disk/'INPUT.DAT').write_bytes(b'ABCD')
            batch += ['SUM <INPUT.DAT >SUM.OUT','if errorlevel 1 exit',
                      'BAD <INPUT.DAT >BAD.OUT','if errorlevel 254 exit',
                      'if not errorlevel 253 exit']
        batch += ['APP >COLD.TXT','if errorlevel 1 exit',
                 'MOD <MOD.TW >AGAIN.WAS','if errorlevel 1 exit',
                 'REN APP.EXE COLD.EXE','A:MKWAT <PROJECT.LST >WARM.BAT',
                 'if errorlevel 1 exit','COPY /B WARM.BAT+TAIL.BAT GO.BAT','GO.BAT','']
        (system/'RUN.BAT').write_bytes('\r\n'.join(batch).encode())
        (disk/'TAIL.BAT').write_bytes(b'APP >WARM.TXT\r\nexit\r\n')
        env = dict(os.environ,HOME=wd,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
        subprocess.run([*dosbox(),'-c',f'mount a "{system}"','-c',f'mount b "{disk}"',
                        '-c','cycles max','-c','ver set 2 00','-c','a:','-c','run.bat'],
                       cwd=wd,env=env,capture_output=True,check=True,timeout=120)
        if 'SUM.EXE' in files['ref']:
            assert (disk/'SUM.OUT').read_bytes()==sum(b'ABCD').to_bytes(4,'little')
            assert (disk/'BAD.OUT').read_bytes()==b''
            print('Checked sum returned 266 and invalidated index exited 253.')
        assert (disk/'AGAIN.WAS').read_bytes()==(guest/'MOD.WAS').read_bytes()
        assert (disk/'COLD.TXT').read_bytes()==(disk/'WARM.TXT').read_bytes()==b'A'
        assert b'A:AWC' not in (disk/'WARM.BAT').read_bytes()
        assert (disk/'APP.EXE').read_bytes()==(guest/'APP.EXE').read_bytes()
        print('Resident compiler reproduced its Wasm. Cold and warm programs printed A.')


if __name__=='__main__':
    guest = Path(sys.argv[1]).resolve()
    verify(guest.parent.parent,guest)
