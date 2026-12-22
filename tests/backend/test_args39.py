"""E39. Compare trusted command-line programs across Wasm, DOS and Linux."""
import os
import shutil
import subprocess
from itertools import permutations

import pytest

from adapter39 import fragment
from build18 import ROOT, stage
from build34 import workstation
from build36 import native, menu
from build39 import build
from dosbox import dosbox
from test_pack64 import linux, execute, build as rebuild
from test_app37 import translate
from test_write35 import require_tools, assemble

pytestmark = pytest.mark.backend
USAGE = b'Usage: GREET --name NAME'
TAGS = [f'TAG{i}' for i in range(6)]
CASES = [
    ('GREET', ['--name','Arthur'], b'Hello, Arthur!',0),
    ('GREET', ['--name','Ada Lovelace'], b'Hello, Ada Lovelace!',0),
    ('GREET', ['--name','/home/ada'], b'Hello, /home/ada!',0),
    ('GREET', ['--help'], USAGE,0),
    ('GREET', [], USAGE,2),
    ('GREET', ['--nam'], USAGE,2),
    ('GREET', ['--help','extra'], USAGE,2),
    ('GREET', ['--name'], USAGE,2),
    ('GREET', ['--name',''], USAGE,2),
    ('PROBE', ['ABC','','Z'], b'',0),
    ('MENU', [], b'0 | 1:+1  2:x2  Q:quit > ',0),
    *((name, ['Build log'], b'Build log> q',0) for name in TAGS),
    ('TAG0', [], b'',2),
    ('TAG0', ['one','two'], b'',2),
]
PROBE = b"""import "platform" "arg" fn arg(p:i32,n:i32) -> i32
export fn run(seed:i32) -> i32 {
    let bad = 0
    store8(65535,42)
    bad = arg(131071,2)!=-3
    bad = bad | (arg(0,0)!=-3)
    bad = bad | (arg(0,256)!=-3)
    bad = bad | (arg(65535,2)!=-2)
    bad = bad | (load8(65535)!=42)
    bad = bad | (arg(65535,3)!=3)
    bad = bad | (load32(65535)!=0x434241)
    bad = bad | (arg(0,1)!=0)
    bad = bad | (arg(131071,1)!=1)
    bad = bad | (load8(131071)!=90)
    bad = bad | (arg(0,1)!=-1)
    bad = bad | (arg(0,1)!=-1)
    return bad
}"""


@pytest.fixture(scope='module')
def app39(tmp_path_factory):
    require_tools()
    out = tmp_path_factory.mktemp('args39')
    build(out)
    menu(out)
    (out/'PROBE.WAS').write_bytes(stage('twc.js',PROBE))
    native(out,'PROBE')
    # E40. Every order must bind to the same services on both targets.
    lines = (ROOT/'examples/tag.tw').read_bytes().splitlines(keepends=True)
    imports = [line for line in lines if line.startswith(b'import ')]
    body = b''.join(line for line in lines if line not in imports)
    for name,order in zip(TAGS,permutations(imports),strict=True):
        source = b''.join(order)+b'\n'+body
        (out/(name+'.TW')).write_bytes(source)
        (out/(name+'.WAS')).write_bytes(stage('twc.js',source))
        native(out,name)
    return out


@pytest.mark.binutils
def test_fragments():
    require_tools()
    for flag,name in [(False,'adapter39.tw'),(True,'adapter39linux.tw')]:
        assert fragment(flag)==(ROOT/'src/backend'/name).read_text()


@pytest.mark.wabt
@pytest.mark.parametrize('decl', ['(param i32)', '(param i32 i32) (result i32)', '(param i32 i32)'])
def test_invalid_imports(app39,decl):
    from build import binutil
    if not shutil.which(binutil('wat2wasm')):
        pytest.skip('needs WABT')
    imports = f'(import "platform" "arg" (func {decl}))'
    if 'result' in decl:
        imports += imports.replace('"arg"','"read"')+imports
    data = assemble('i32.const 0', imports)
    for tool,host in [('emit86.js',app39/'AWE.wasm'),('emit64.js',app39/'linux/awe64.wasm')]:
        p = subprocess.run(['node',ROOT/'tools'/tool,host],input=data,capture_output=True)
        assert p.returncode in (3,5,7) and not p.stdout


def check(command, args, output, status):
    p = subprocess.run([*command,*args], input=b'q\n',capture_output=True,timeout=10)
    assert (p.stdout,p.returncode,p.stderr)==(output,status,b''), (command,args)


def test_reference(app39):
    for name,args,output,status in CASES:
        check(['node',ROOT/'tools/write35.js',app39/(name+'.WAS')],args,output,status)


@linux
@pytest.mark.linux
def test_linux(app39):
    folder = app39/'linux'
    for tool in ('awc64','awe64','awp64'):
        assert rebuild(folder/'filters',(folder/(tool+'.tw')).read_bytes())==(folder/tool).read_bytes()
    wasm = execute(folder/'awc64',(app39/'GREET.TW').read_bytes())
    assert wasm==(app39/'GREET.WAS').read_bytes()
    assert translate(folder,wasm)==(folder/'greet').read_bytes()
    for name in ['PROBE','MENU',*TAGS]:
        path = folder/name.lower()
        wasm = (app39/(name+'.WAS')).read_bytes()
        if name in TAGS:
            assert execute(folder/'awc64',(app39/(name+'.TW')).read_bytes())==wasm
        path.write_bytes(translate(folder,wasm))
        path.chmod(0o755)
    for name,args,output,status in CASES:
        check([folder/name.lower()],args,output,status)
    for n in (247,248,256):
        check([folder/'greet'],['--name','X'*n],
              b'Hello, '+b'X'*n+b'!' if n==247 else USAGE,0 if n==247 else 2)


@pytest.mark.dos
def test_dos(app39,tmp_path):
    prefix = dosbox()
    if not shutil.which(prefix[0]):
        pytest.skip('set DOSBOX')
    workstation(tmp_path)
    system, disk = tmp_path/'A', tmp_path/'B'
    for name in ['PROBE','MENU',*TAGS]:
        shutil.copy(app39/(name+'.EXE'),disk)
    shutil.copy(app39/'GREET.TW',disk)
    batch = ['@echo off','B:']
    for tool in ('AWC','AWE','AWP'):
        for ext in ('.EXE','.BIN'):
            shutil.copy(app39/(tool+ext),system)
        if tool!='AWC':
            shutil.copy(app39/(tool+'.TW'),disk)
            batch.extend([f'A:AWC <{tool}.TW >{tool}.WAS','if errorlevel 1 goto fail',
                          f'A:TWE <{tool}.WAS >{tool}.BIN','if errorlevel 1 goto fail'])
    for tool,src,dst in [('AWC','TW','WAS'),('AWE','WAS','BIN'),('AWP','BIN','EXE')]:
        batch.extend([f'A:{tool} <GREET.{src} >GREET.{dst}','if errorlevel 1 goto fail'])
    (disk/'IN.TXT').write_bytes(b'q\r\n')
    for i,(name,args,output,status) in enumerate(CASES):
        tail = ' '.join('"'+a+'"' if not a or ' ' in a else a for a in args)
        batch.extend([f'{name} {tail} <IN.TXT >OUT{i}.TXT',f'if errorlevel {status+1} goto fail'])
        if status:
            batch.append(f'if not errorlevel {status} goto fail')
    batch += ['GREET --name "unclosed','if not errorlevel 2 goto fail',
              'if errorlevel 3 goto fail','echo OK>PASS.TXT',':fail','exit','']
    (system/'RUN.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    env = dict(os.environ, HOME=str(tmp_path), SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    if '-time-limit' in prefix:
        prefix[prefix.index('-time-limit')+1] = '240'
    subprocess.run([*prefix,'-c',f'mount a "{system}"','-c',f'mount b "{disk}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:','-c','run.bat'],
                   cwd=tmp_path, env=env, capture_output=True, check=True, timeout=255)
    for name in ['AWE.WAS','AWE.BIN','AWP.WAS','AWP.BIN','GREET.WAS','GREET.BIN','GREET.EXE']:
        assert (disk/name).read_bytes()==(app39/name).read_bytes()
    for i,(_,_,expected,_) in enumerate(CASES):
        assert (disk/f'OUT{i}.TXT').read_bytes()==expected
    assert (disk/'PASS.TXT').exists()
