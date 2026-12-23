"""E49. Generate DOS and Linux incremental build planners."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from build18 import ROOT, stage
from build42 import source, linux_image
from build48 import toolset, example, application


def batch(folder,work,plan,width=256):
    return subprocess.run(['node',ROOT/'tests/backend/files42.js',folder/'MKWAT.WAS',
                           str(width),'65535','incremental'],input=plan,cwd=work,
                          capture_output=True,timeout=15)


def build(folder):
    toolset(folder,incremental=True)
    linux = folder/'linux'
    src = source('mkwat(true)','incremental49')
    wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
    raw = stage('emit64.js',wasm,linux/'filters/emit64.wasm')
    (linux/'mkwat64.tw').write_bytes(src)
    (linux/'mkwat64.wasm').write_bytes(wasm)
    (linux/'mkwat64').write_bytes(linux_image(linux,raw,incremental=True))
    (linux/'mkwat64').chmod(0o755)
    sources = example(folder)
    plan = b'LEFT\r\nRIGHT\r\nMAIN\r\n'
    (folder/'PROJECT.LST').write_bytes(plan)
    application(folder,plan)
    # Keep reference snapshots out of the live project.
    ref = folder/'reference'
    ref.mkdir(exist_ok=True)
    with TemporaryDirectory() as wd:
        work = Path(wd)
        for name in plan.decode().splitlines():
            (work/(name+'.TW')).write_bytes(sources[name])
        for state in ['BUILD','WARM','EDIT']:
            result = batch(folder,work,plan)
            result.check_returncode()
            (ref/(state+'.BAT')).write_bytes(result.stdout)
            if state=='BUILD':
                for name in plan.decode().splitlines():
                    obj = (folder/(name+'.WAS')).read_bytes()
                    (work/(name+'.WAS')).write_bytes(obj)
                    for dest in [work,ref]:
                        (dest/(name+'.C49')).write_bytes(sources[name]+obj)
            if state=='WARM':
                (work/'LEFT.TW').write_bytes(sources['LEFT'].replace(b'x*x',b'x*x+1'))


if __name__=='__main__':
    build(ROOT/'build/e49')
