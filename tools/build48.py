"""Stage the same library members for DOS and Linux."""
import subprocess

from build18 import ROOT, stage
from build42 import source, linux_image
from build46 import toolset as linux_tools
from build47 import toolset as dos_tools


def toolset(folder,incremental=False):
    dos_tools(folder,libraries=True,incremental=incremental)
    linux_tools(folder)
    linux = folder/'linux'
    src = source('selector(true)','library48')
    wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
    raw = stage('emit64.js',wasm,linux/'filters/emit64.wasm')
    (linux/'aws64.tw').write_bytes(src)
    (linux/'aws64.wasm').write_bytes(wasm)
    (linux/'aws64').write_bytes(linux_image(linux,raw))
    (linux/'aws64').chmod(0o755)


def example(folder):
    examples = ROOT/'examples/exports'
    sources = {name:(examples/(name.lower()+'.tw')).read_bytes() for name in ('LEFT','RIGHT')}
    sources['UNUSED'] = b'export fn twice(x:i32) -> i32 { return x+x }\n'
    sources['MAIN'] = (b'import "RIGHT" "add" fn nextSquare(x:i32) -> i32\n'
                       b'import "platform" "write" fn write(p:i32,n:i32) -> i32\n'
                       b'export fn run(x:i32) -> i32 { store8(0,nextSquare(8)) return write(0,1)!=1 }\n')
    for name,src in sources.items():
        (folder/(name+'.TW')).write_bytes(src)
        (folder/(name+'.WAS')).write_bytes(stage('twc.js',src))
    return sources


def application(folder,plan):
    def run(name,data):
        return subprocess.check_output(['node',ROOT/'tests/backend/files42.js',folder/(name+'.WAS'),
                                        '256','655360'],input=data,cwd=folder)

    selected = run('AWS',plan)
    if selected!=b'LEFT\r\nRIGHT\r\nMAIN\r\n':
        raise ValueError('unexpected library selection')
    (folder/'LINK.LST').write_bytes(selected)
    raw = run('AWL',selected)
    (folder/'APP.BIN').write_bytes(raw)
    (folder/'APP.EXE').write_bytes(stage('pack47.js',raw,folder/'AWP.WAS'))
    (folder/'APP.TXT').write_bytes(b'A')


def build(folder):
    toolset(folder)
    example(folder)
    plan = b'MAIN\r\n'
    (folder/'PROJECT.LST').write_bytes(plan)
    (folder/'BUILD.BAT').write_bytes(stage('mkwat.js',plan,folder/'MKWAT.WAS'))
    application(folder,plan)


if __name__=='__main__':
    build(ROOT/'build/e48')
