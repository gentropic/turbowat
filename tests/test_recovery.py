"""Exercise both recovery routes from the exact release inputs."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from pack_recovery import pack


def test_archive(tmp_path):
    first, second = tmp_path/'a.tar', tmp_path/'b.tar'
    pack(first)
    pack(second)
    assert first.read_bytes() == second.read_bytes()
    with tarfile.open(first) as archive:
        files = archive.getmembers()
        assert all(m.isfile() and not m.name.startswith('/') and
                   '..' not in m.name.split('/') for m in files)
        assert [m.name for m in files if m.name.endswith('.wasm')] == ['bootstrap/module.wasm']


def recover(tmp, archive, reference=None):
    products = {}
    env = {'PATH':'/nonexistent'}
    with tarfile.open(archive) as tar:
        seed = tar.extractfile('bootstrap/module.wasm').read()
        for mode in ['frozen','source']:
            root = tmp/mode
            # Exclude each route's alternative bootstrap input completely.
            omit = {'bootstrap/module.wasm'} if mode=='source' else {'seed/front.c','seed/io.h'}
            for entry in tar:
                if entry.name in omit:
                    continue
                dest = root/entry.name
                if not entry.isfile() or root not in dest.resolve().parents:
                    raise ValueError(entry.name)
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(tar.extractfile(entry).read())
            out = root/'new kit'
            command = ['/bin/sh','tools/recover-linux.sh']
            if mode=='source':
                command.append('--source')
            command.append(out)
            subprocess.run(command,cwd=root,check=True,timeout=120)
            if mode=='source':
                assert (out/'module.wasm').read_bytes() == seed
            products[mode] = {}
            for tool in ['twc','twmake']:
                image = (out/tool).read_bytes()
                for gen in ['second','third']:
                    assert (out/gen/tool).read_bytes() == image
                products[mode][tool] = image
            # No overwrites in a pre-existing output directory.
            assert subprocess.run(command,cwd=root,capture_output=True,timeout=10).returncode
            app = root/'example'
            subprocess.run([out/'third/twmake','--make',app,'PARTS=examples/abi/parts.tw',
                            'MAIN=examples/abi/combine.tw'],cwd=root,check=True,env=env,timeout=10)
            assert subprocess.check_output([app,'40'],env=env,timeout=5) == b'42\n'
            if reference:
                assert products[mode]['twc'] == (reference/'twc').read_bytes()
                assert app.read_bytes() == (reference/'app').read_bytes()
            # Truncation and a valid but different seed source must both
            # fail before the interpreter emits any executable bytes.
            bad = root/'bad.wasm'
            bad.write_bytes(seed[:-1])
            for candidate in [bad,out/'module.wasm' if mode=='source' else root/'bootstrap/module.wasm']:
                if candidate!=bad:
                    source = root/'bootstrap/module.tw'
                    source.write_bytes(source.read_bytes().replace(b'c >= 48',b'c >= 49',1))
                p = subprocess.run([out/'recover',candidate],cwd=root,env=env,
                                   capture_output=True,timeout=10)
                assert p.returncode==1 and not p.stdout, p
                if candidate!=bad:
                    assert b'seed does not reproduce' in p.stderr
    assert products['frozen'] == products['source']
    print('Both seed routes reproduced the same native kit and ran the example')


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        recover(Path(tmp),Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
else:
    import pytest

    @pytest.mark.linux
    @pytest.mark.skipif(sys.platform!='linux' or platform.machine()!='x86_64' or
                        not shutil.which(os.environ.get('CC','cc')),reason='requires Linux x86-64 and C99')
    def test_seed_recovery(tmp_path):
        archive = tmp_path/'twseed.tar'
        pack(archive)
        recover(tmp_path,archive)
