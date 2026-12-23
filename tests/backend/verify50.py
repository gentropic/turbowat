"""Run the recovered Linux tools only after checking every guest output."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify49 import verify as incremental


def checked_filters(dos, tools, work):
    for name in ('SUM','BAD'):
        src = (dos/'B'/f'{name}.TW').read_bytes()
        wasm = subprocess.check_output([tools/'awc64'],input=src,cwd=work,timeout=15)
        assert wasm == (dos/'ref'/f'{name}.WAS').read_bytes()
        # DOS filter loaders pass the length and collect the returned bytes.
        # Linux applications read explicitly. The console only writes
        # printable ASCII, so compare the full sum before returning status.
        data = (b'import "platform" "read" fn read(p:i32,n:i32) -> i32\n' +
                src.replace(b'view s = n',b'view s = read(4096,4)')
                   .replace(b'view s = [65534,n]',b'view s = [65534,read(4096,4)]')
                   .replace(b'return 4',b'return load32(65536)!=266'))
        for tool in ('awc64','awe64','awp64'):
            data = subprocess.check_output([tools/tool],input=data,cwd=work,timeout=15)
        exe = work/name
        exe.write_bytes(data)
        exe.chmod(0o755)
        result = subprocess.run([exe],input=b'ABCD',capture_output=True,cwd=work,timeout=10)
        expected = (0,b'') if name=='SUM' else (253,b'')
        assert (result.returncode,result.stdout)==expected, name
    print('Both DOS Wasm modules reproduced. Linux sum and bounds trap passed.')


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
        if 'DENSE.EXE' in json.loads((folder/'dos/files.json').read_text())['A']:
            checked_filters(folder/'dos',tools,project)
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
