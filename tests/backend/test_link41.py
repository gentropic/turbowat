"""E41. Link only objects compiled from trusted local sources."""
import os
import shutil
import subprocess

import pytest

from build18 import ROOT, stage
from build34 import workstation
from build41 import build, chain
from dosbox import dosbox
from test_pack64 import linux, execute, build as rebuild
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('link41')
    build(folder)
    return folder


def test_units(project):
    # Independent instantiation of all three ordinary Wasm objects.
    script = """
    const fs = require('fs');
    const unit = {};
    let output = '', current;
    const platform = {write(p,n) {
        output += Buffer.from(current.memory.buffer,p,n).toString('ascii');
        return n;
    }};
    for (const name of ['LEFT','RIGHT','MAIN']) {
        const wasm = new WebAssembly.Module(fs.readFileSync(name+'.WAS'));
        current = new WebAssembly.Instance(wasm,{unit,platform}).exports;
        unit[name] = current.run;
    }
    if (current.run(0)!==0 || output!=='A') throw Error('wrong result');
    """
    subprocess.run(['node','-e',script],cwd=project,check=True)
    assert sum((project/(name+'.TW')).read_bytes().count(b'fn ') for name in
               ['LEFT','RIGHT','MAIN'])-3==65
    # One unit is equivalent to the unmodified E40 application emitter.
    wasm = stage('twc.js',(ROOT/'examples/tag.tw').read_bytes())
    for tool,link,emit in [('emit86.js','AWL.wasm','AWE.wasm'),
                           ('emit64.js','linux/awl64.wasm','linux/awe64.wasm')]:
        assert stage(tool,b'TAG\n'+wasm,project/link)==stage(tool,wasm,project/emit)


def test_bad_links(project):
    one = stage('twc.js',chain(1,1))
    main = (project/'MAIN.WAS').read_bytes()
    wrong = stage('twc.js',b'import "unit" "LEFT" fn left() -> i32\n'
                  b'export fn run(x:i32) -> i32 { return left() }')
    left = b'LEFT\r\n'+one
    for data in [b'', b'\n'+one, b'X'*32+b'\n'+one, left+left, left+b'MAIN\n'+main,
                 left+b'X\n'+wrong, b'MAIN\n'+main+left, left[:-1], left+b'X\n',left+b'trailing']:
        for tool,link in [('emit86.js','AWL.wasm'),('emit64.js','linux/awl64.wasm')]:
            p = subprocess.run(['node',ROOT/'tools'/tool,project/link],input=data,
                               capture_output=True,timeout=5)
            assert p.returncode and not p.stdout and b'error' in p.stderr.lower()


def test_symbol_budget(project):
    one = stage('twc.js',chain(1,1))
    # 55 * (31+5) + (27+5) exactly fills the exported name table.
    before = b''.join(f'{i:031d}\n'.encode()+one for i in range(55))
    for tool,link in [('emit86.js','AWL.wasm'),('emit64.js','linux/awl64.wasm')]:
        assert stage(tool,before+b'A'*27+b'\n'+one,project/link)
        p = subprocess.run(['node',ROOT/'tools'/tool,project/link],
                           input=before+b'A'*28+b'\n'+one,capture_output=True)
        assert p.returncode==17 and not p.stdout


def test_batch(project):
    script = ROOT/'tools/mkwat.js'
    for bad in [b'',b'\n',b'A&DEL\n',b'LONGERTHAN8',b'FOO\rBAR',b'=',b'ON',b'OFF',b'CON',b'LPT1']:
        p = subprocess.run(['node',script,project/'MKWAT.WAS'],input=bad,capture_output=True)
        assert p.returncode==1 and not p.stdout
    batch = stage('mkwat.js',b'=LEFT\n=RIGHT\nMAIN',project/'MKWAT.WAS')
    assert b'LEFT.TW' not in batch and b'RIGHT.TW' not in batch
    assert b'LEFT.WAS' in batch and batch.count(b'A:AWC')==1


@linux
@pytest.mark.linux
def test_native_linux(project):
    folder = project/'linux'
    assert rebuild(folder/'filters',(folder/'awl64.tw').read_bytes())==(folder/'awl64').read_bytes()
    blob = b''
    for name in ['LEFT','RIGHT','MAIN']:
        wasm = execute(folder/'awc64',(project/(name+'.TW')).read_bytes())
        blob += name.encode()+b'\r\n'+wasm
    assert blob==(project/'MK1.LNK').read_bytes()
    raw = execute(folder/'awl64',blob)
    assert execute(folder/'awp64',raw)==(folder/'app').read_bytes()
    assert execute(folder/'app',b'')==b'A'
    # Recompile only RIGHT. Its new body doubles the input, so binding
    # even one call to the wrong unit changes the result (33 * 2).
    changed = execute(folder/'awc64',b'export fn run(x:i32) -> i32 { return x+x }')
    old = (project/'RIGHT.WAS').read_bytes()
    assert blob.count(old)==1
    raw = execute(folder/'awl64',blob.replace(old,changed))
    edited = folder/'edited'
    edited.write_bytes(execute(folder/'awp64',raw))
    edited.chmod(0o755)
    assert execute(edited,b'')==b'B'
    big = folder/'big'
    raw = execute(folder/'awl64',(project/'BIG.LNK').read_bytes())
    big.write_bytes(execute(folder/'awp64',raw))
    big.chmod(0o755)
    assert execute(big,b'')==b'A'


@pytest.mark.dos
def test_batch_dos(project,tmp_path):
    prefix = dosbox()
    if not shutil.which(prefix[0]):
        pytest.skip('set DOSBOX')
    workstation(tmp_path)
    system, disk = tmp_path/'A',tmp_path/'B'
    for tool in ('AWC','AWL','AWP','MKWAT'):
        for ext in ('.EXE','.BIN'):
            shutil.copy(project/(tool+ext),system)
    for name in ['LEFT.TW','RIGHT.TW','MAIN.TW','DEMO.LST','AWL.TW','MKWAT.TW','BIG.LNK']:
        shutil.copy(project/name,disk)
    batch = ['B:']
    for name in ['AWL','MKWAT']:
        batch.extend([f'A:AWC <{name}.TW >{name}.WAS','if errorlevel 1 goto fail',
                      f'A:TWE <{name}.WAS >{name}.BIN','if errorlevel 1 goto fail'])
    (disk/'TAIL.BAT').write_bytes(b'APP >APP.TXT\r\nA:AWL <BIG.LNK >BIG.BIN\r\n'
                                  b'A:AWP <BIG.BIN >BIG.EXE\r\nBIG >BIG.TXT\r\nexit\r\n')
    batch.extend(['A:MKWAT <DEMO.LST >BUILD.BAT','if errorlevel 1 goto fail',
                  'COPY /B BUILD.BAT+TAIL.BAT GO.BAT','GO.BAT',':fail','exit',''])
    (system/'RUN.BAT').write_bytes('\r\n'.join(batch).encode('ascii'))
    if '-time-limit' in prefix:
        prefix[prefix.index('-time-limit')+1] = '240'
    env = dict(os.environ,HOME=str(tmp_path),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    subprocess.run([*prefix,'-c',f'mount a "{system}"','-c',f'mount b "{disk}"',
                    '-c','cycles max','-c','ver set 2 00','-c','a:','-c','run.bat'],
                   cwd=tmp_path,env=env,capture_output=True,check=True,timeout=255)
    for name in ['AWL.WAS','AWL.BIN','MKWAT.WAS','MKWAT.BIN','BUILD.BAT','MK1.LNK',
                 'APP.BIN','APP.EXE','APP.TXT']:
        assert (disk/name).read_bytes()==(project/name).read_bytes()
    assert (disk/'BIG.TXT').read_bytes()==b'A'
    for name in ['BIG.BIN','BIG.EXE']:
        assert (disk/name).read_bytes()==(project/name).read_bytes()
