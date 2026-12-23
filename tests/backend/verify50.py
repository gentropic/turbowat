"""Run the recovered Linux tools only after checking every guest output."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify49 import verify as incremental


def verify(folder,guest):
    linux = folder/'linux'
    files = json.loads((linux/'files.json').read_text())
    with TemporaryDirectory() as wd:
        project = Path(wd)
        tools = project/'linux'
        tools.mkdir()
        for name in files['ref']:
            data = (guest/name).read_bytes()
            if data!=(linux/'ref'/name).read_bytes():
                raise ValueError(f'guest mismatch for {name}')
            if name.endswith('.ELF'):
                target = tools/name[:-4].lower()
                target.write_bytes(data)
                target.chmod(0o755)
        for name in files['B']:
            src = (linux/'B'/name).read_bytes()
            rebuilt = subprocess.check_output([tools/'awc64'],input=src,cwd=project,timeout=15)
            if rebuilt!=(guest/(name[:-3]+'.WAS')).read_bytes():
                raise ValueError(f'Wasm mismatch for {name}')
        print('Recovered compiler reproduced all eight Wasm modules')
        # Exercise the separate single-module emitter as well as the linker.
        data = (b'import "platform" "write" fn write(p:i32,n:i32) -> i32\n'
                b'export fn run(n:i32) -> i32 { store8(0,65) return write(0,1)!=1 }')
        for tool in ['awc64','awe64','awp64']:
            data = subprocess.check_output([tools/tool],input=data,cwd=project,timeout=15)
        app = project/'single'
        app.write_bytes(data)
        app.chmod(0o755)
        assert subprocess.check_output([app],timeout=10)==b'A'
        for name in ['PROJECT.LST','LEFT.TW','RIGHT.TW','MAIN.TW']:
            shutil.copyfile(folder/'dos/B'/name,project/name)
        shutil.copyfile(linux/'B/MKWAT64.TW',tools/'mkwat64.tw')
        shutil.copyfile(guest/'MKWAT64.WAS',tools/'mkwat64.wasm')
        incremental(project)
        print('Single-module execution and incremental Linux builds passed')


if __name__=='__main__':
    guest = Path(sys.argv[1]).resolve()
    verify(guest.parent.parent,guest)
