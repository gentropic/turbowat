"""Native filesystem cases that need real handles, mounts and directory entries."""
import os
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(tool):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def build(name):
            out = root/(name+'.exe')
            sp.run([tool, '--make', out, ROOT/'src'/(name+'.tw')], check=True, timeout=60)
            return out
        apps = {name:build(name) for name in ['ls','find','tee','cp','sort','uniq','cat','grep']}
        def run(name,*args,**kwargs):
            return sp.run([apps[name],*args], cwd=root, input=b'q\n', capture_output=True,
                          timeout=10, **kwargs)
        shutil.copytree(ROOT/'src/libwat',root/'libwat')
        shutil.copyfile(ROOT/'tests/filesystem.tw',root/'filesystem.tw')
        apps['probe']=root/'probe.exe'
        sp.run([tool,'--make',apps['probe'],root/'filesystem.tw'],check=True,timeout=60)
        for prefix in 'ab':
            directory=root/prefix
            directory.mkdir()
            for i in range(300):
                (directory/(prefix+str(i).zfill(3))).touch()
        r=run('probe','D','a','b')
        assert r.returncode==0,r
        # A non-appending descriptor at offset zero bounds the test even
        # if a future regression mistakenly copies the file onto itself.
        same=root/'same'
        same.write_bytes(b'q\n')
        os.link(same,root/'alias')
        for name,args,status in [('cat',['alias'],1),('grep',['q','alias'],2)]:
            with same.open('r+b') as output:
                r=sp.run([apps[name],*args],cwd=root,stdout=output,stderr=sp.PIPE,timeout=5)
                assert r.returncode==status and r.stderr and output.tell()==0,r
        if os.name=='nt':
            import ctypes
            tree=root/'tree'
            tree.mkdir()
            for name in ['a','b\ud800','c','d']:
                (tree/name).touch()
            for name in ['ls','find']:
                r=run(name,'tree')
                print(name,r.returncode,r.stdout,r.stderr)
                assert r.returncode==1 and r.stderr and b'c\n' in r.stdout and b'd\n' in r.stdout
            tree=root/'extended'
            tree.mkdir()
            (tree/'leaf').touch()
            path='\\\\?\\'+str(tree)
            r=run('find',path)
            assert r.returncode==0 and (path+'\\leaf').encode() in r.stdout, r
            # Extended paths keep exact spelling, even for a trailing dot.
            unusual=path+'\\leaf.'
            with open(unusual,'wb') as f:
                f.write(b'test')
            try:
                assert run('cp',unusual,'exact').returncode==0
                assert (root/'exact').read_bytes()==b'test'
                ordinary=run('find',tree)
                assert ordinary.returncode==1 and ordinary.stderr,ordinary
                long_path=path+'\\'+('L'*130)+'\\'+('M'*130)
                os.makedirs(long_path)
                with open(long_path+'\\nested','wb') as f:
                    f.write(b'x')
                r=run('find',long_path)
                assert not r.returncode and (long_path+'\\nested').encode() in r.stdout,r
                os.unlink(long_path+'\\nested')
                os.rmdir(long_path)
                os.rmdir(os.path.dirname(long_path))
            finally:
                os.unlink(unusual)
            target=root/'hidden'
            target.write_bytes(b'old content')
            assert ctypes.windll.kernel32.SetFileAttributesW(str(target),2)
            r=run('tee','hidden')
            assert r.returncode==0 and target.read_bytes()==b'q\n', r
            assert target.stat().st_file_attributes & 2
            for name,args in [('cp',['hidden','NUL']),('cp',['NUL','empty']),
                              ('sort',['-o','NUL','hidden']),('uniq',['hidden','NUL'])]:
                r=run(name,*args)
                assert r.returncode==0,r
            assert (root/'empty').read_bytes()==b''
        else:
            for base in [None,ROOT/'build']:
                with tempfile.TemporaryDirectory(dir=base) as td:
                    tree=Path(td)
                    for i in range(600):
                        (tree/str(i).rjust(4,'0').ljust((4,40,200)[i%3],'x')).touch()
                    wanted=sorted(os.listdir(tree))
                    for name in ['ls','find']:
                        r=run(name,tree)
                        got=r.stdout.decode().splitlines()
                        if name=='find':
                            assert got[0]==str(tree)
                            got=[Path(x).name for x in got[1:]]
                        print(name,base,len(got),r.returncode,flush=True)
                        assert not r.returncode and sorted(got)==wanted,(len(got),r.stderr)
            import resource
            def restrict_vm():
                resource.setrlimit(resource.RLIMIT_AS,(256*1024*1024,)*2)
            r=run('grep','q',preexec_fn=restrict_vm)
            assert r.returncode==71,r
            for fd in [1,2,0]:
                args=['sink']
                if fd==2:
                    args.append('/dev/full')
                r=run('tee',*args,preexec_fn=lambda:os.close(fd))
                assert r.returncode==1 and (root/'sink').read_bytes()==(b'' if fd==0 else b'q\n'),r
            def close_outputs():
                os.close(1)
                os.close(2)
            r=run('tee','combined','/dev/full',preexec_fn=close_outputs)
            assert r.returncode==1 and (root/'combined').read_bytes()==b'q\n',r
    print('Native filesystem checks passed',sys.platform)


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
