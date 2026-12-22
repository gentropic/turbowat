"""Native E46 checks. Can also run from Linux against a cross-built folder."""
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory


def verify(folder):
    folder = folder.resolve()
    tools = folder/'linux'

    def run(name,data,status=0):
        p = subprocess.run([tools/name],cwd=folder,input=data,capture_output=True,timeout=20)
        assert p.returncode==status and not p.stderr, (name,p.returncode,p.stderr)
        if status:
            assert not p.stdout
        return p.stdout

    for name in ['awl64','awp64']:
        assert run('awc64',(tools/(name+'.tw')).read_bytes())==(tools/(name+'.wasm')).read_bytes()
    for name in ['LEFT','RIGHT','MAIN']:
        assert run('awc64',(folder/(name+'.TW')).read_bytes())==(folder/(name+'.WAS')).read_bytes()
    plan = (folder/'PROJECT.LST').read_bytes()
    raw = run('awl64',plan)
    assert len(raw)>131072 and 10+struct.unpack_from('<i',raw,6)[0]>131072
    run('awl64',plan+b'MISSING\n',255)
    run('awl64',b'LEFT\nRIGHT\n',25)
    run('awp64',b'',1)
    image = run('awp64',raw)
    assert image[552:]==raw
    assert struct.unpack_from('<QQ',image,96)==(len(image),len(image))
    ram = struct.unpack_from('<I',image,275)[0]
    assert ram==0x400000+((len(image)+4095)&-4096)
    assert struct.unpack_from('<QQQQ',image,136)==(ram,ram,0,131072)
    with TemporaryDirectory() as wd:
        app = Path(wd)/'demo'
        app.write_bytes(image)
        app.chmod(0o755)
        assert subprocess.check_output([app],timeout=10)==b'A'
        # Keep the same large layout and move the store one byte out of bounds.
        src = (folder/'MAIN.TW').read_bytes().replace(b'store8(131071',b'store8(131072')
        for name in ['LEFT.WAS','RIGHT.WAS']:
            (Path(wd)/name).write_bytes((folder/name).read_bytes())
        (Path(wd)/'MAIN.WAS').write_bytes(run('awc64',src))
        bad = subprocess.check_output([tools/'awl64'],input=plan,cwd=wd,timeout=10)
        app.write_bytes(run('awp64',bad))
        trapped = subprocess.run([app],capture_output=True,timeout=10)
        assert trapped.returncode==253 and not trapped.stdout
        # Compare a pipe with a seekable descriptor at a nonzero offset.
        path = Path(wd)/'code'
        path.write_bytes(b'skip'+raw)
        with path.open('rb') as f:
            f.seek(4)
            assert subprocess.check_output([tools/'awp64'],stdin=f,timeout=10)==image
        # Synthetic input lengths exercise the mapping transition exactly.
        for size in [65535,65536,65537,131071,131072,131073]:
            payload = bytes(size-552)
            data = run('awp64',payload)
            assert len(data)==size and data[552:]==payload
            assert struct.unpack_from('<I',data,275)[0]==(0x420000 if size<=131072 else 0x421000)
    return len(raw),len(image),hex(ram)


if __name__=='__main__':
    print(verify(Path(sys.argv[1])))
