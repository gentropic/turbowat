"""Exercise native Linux tools independently of the build host."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def verify(project):
    tools = project/'linux'
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/'linux').symlink_to(tools.resolve(),target_is_directory=True)
        plan = (project/'PROJECT.LST').read_bytes()
        (work/'PROJECT.LST').write_bytes(plan)
        for name in plan.decode().splitlines():
            shutil.copy(project/(name+'.TW'),work)

        def run(tool,data):
            return subprocess.check_output([tools/tool],cwd=work,input=data,timeout=15)

        def check(changed,selected,output):
            script = run('mkwat64',plan)
            calls = [line.split(b'<')[1].split(b'.')[0] for line in script.splitlines()
                     if line.startswith(b'linux/awc64 ')]
            assert calls==changed
            subprocess.run(['sh','-e'],input=script,cwd=work,check=True,timeout=15)
            assert (work/'LINK.LST').read_bytes().splitlines()==selected
            assert subprocess.check_output([work/'app'],timeout=10)==output
            # Independently compile every source and link an explicit list.
            for name in plan.decode().splitlines():
                src = (work/(name+'.TW')).read_bytes()
                assert (work/(name+'.WAS')).read_bytes()==run('awc64',src)
            raw = run('awl64',b'\n'.join(selected))
            assert (work/'app').read_bytes()==run('awp64',raw)

        assert run('awc64',(tools/'mkwat64.tw').read_bytes())==(tools/'mkwat64.wasm').read_bytes()
        names = plan.splitlines()
        check(names,names,b'A')
        check([],names,b'A')
        left = work/'LEFT.TW'
        left.write_bytes(left.read_bytes().replace(b'x*x',b'x*x+1'))
        check([b'LEFT'],names,b'B')
        main = work/'MAIN.TW'
        original = main.read_bytes()
        main.write_bytes(original.replace(b'"RIGHT" "add"',b'"LEFT" "square"'))
        check([b'MAIN'],[b'LEFT',b'MAIN'],b'A')
        main.write_bytes(original)
        check([b'MAIN'],names,b'B')
        (work/'LEFT.WAS').unlink()
        check([b'LEFT'],names,b'B')
        # An unsuccessful compilation must leave the last snapshot alone.
        old = (work/'MAIN.C49').read_bytes()
        main.write_bytes(b'invalid')
        failed = subprocess.run(['sh','-e'],cwd=work,input=run('mkwat64',plan),capture_output=True,timeout=15)
        assert failed.returncode and (work/'MAIN.C49').read_bytes()==old
        main.write_bytes(original)
        check([b'MAIN'],names,b'B')


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve())
    print('Linux incremental and clean builds agree')
