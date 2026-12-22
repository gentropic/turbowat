"""E41. Separate compilation, streaming native link and DOS batch generation."""
import subprocess

from build18 import ROOT, loader, stage
from build35 import application
from build38 import compiler


def linker(linux=False,stream=False):
    flags = str(linux).lower()+','+str(stream).lower()
    return subprocess.check_output(['node','-e',
        f"process.stdout.write(require('./tools/link41').linker({flags}))"],cwd=ROOT)


def chain(count,step):
    lines = []
    for i in range(count):
        name = 'export fn run' if i==count-1 else f'fn add{i}'
        x = 'x' if not i else f'add{i-1}(x)'
        lines.append(f'{name}(x:i32) -> i32 {{ return {x}+{step} }}')
    return ('\n'.join(lines)+'\n').encode()


def large_units():
    # 32 instances of a 32-function library, four reducers and one main.
    # Invoke every function. Each unit still fits the DOS symbol budget.
    def reduce_units(names,main=False):
        text = ''.join(f'import "unit" "{s}" fn {s}(v:i32) -> i32\n' for s in names)
        if main:
            text += 'import "platform" "write" fn write(p:i32,n:i32) -> i32\n'
        text += 'export fn run(x:i32) -> i32 { let n = x\n'
        text += ''.join(f'n = {s}(n)\n' for s in names)
        if main:
            text += 'store8(0,65+(n!=1024)) return write(0,1)!=1 }'
        else:
            text += 'return n }'
        return stage('twc.js',text.encode())
    leaf = stage('twc.js',chain(32,1))
    groups = []
    for group in range(4):
        names = [f'U{group}{i}' for i in range(8)]
        for name in names:
            yield name,leaf
        groups.append(f'G{group}')
        yield groups[-1],reduce_units(names)
    yield 'MAIN',reduce_units(groups,True)


def demo_units():
    examples = ROOT/'examples/units'
    plan = (examples/'demo.lst').read_text().replace('\n','\r\n').encode()
    units = [chain(32,1),chain(32,1).replace(b'x+1',b'1+x'),(examples/'main.tw').read_bytes()]
    return plan,dict(zip(plan.decode().splitlines(),units,strict=True))


def build(folder):
    compiler(folder)
    application(folder,io='args')
    seed = ROOT/'bootstrap/module.wasm'
    for name,key,capacity,src in [
        ('AWL','L',17,linker(stream=True)),
        ('MKWAT','M',4,(ROOT/'src/tools/mkwat.tw').read_bytes()),
    ]:
        wasm = stage('twc.js',src,seed)
        raw = stage('emit86.js',wasm,'-Oz')
        if len(raw)>=capacity*1024:
            raise ValueError(name+' exceeds code allocation')
        for ext,data in [('TW',src),('WAS',wasm),('BIN',raw),
                         ('EXE',loader(key,4,system_drive=True,application_tools=True))]:
            (folder/(name+'.'+ext)).write_bytes(data)
    awl = folder/'AWL.wasm'
    awl.write_bytes(stage('twc.js',linker(),seed))
    plan,units = demo_units()
    (folder/'DEMO.LST').write_bytes(plan)
    (folder/'BUILD.BAT').write_bytes(stage('mkwat.js',plan,folder/'MKWAT.WAS'))
    # Two different objects with identical private names and equal net increments.
    linked = bytearray()
    for i,(name,src) in enumerate(units.items()):
        wasm = stage('twc.js',src)
        (folder/(name+'.TW')).write_bytes(src)
        (folder/(name+'.WAS')).write_bytes(wasm)
        linked.extend(name.encode()+b'\r\n'+wasm)
        (folder/f'MK{1+i%2}.LNK').write_bytes(linked)
    raw = stage('emit86.js',linked,awl)
    (folder/'APP.BIN').write_bytes(raw)
    (folder/'APP.EXE').write_bytes(stage('pack86.js',raw,folder/'AWP.wasm'))
    (folder/'APP.TXT').write_bytes(b'A')
    big = b''.join(name.encode()+b'\n'+data for name,data in large_units())
    (folder/'BIG.LNK').write_bytes(big)
    big_raw = stage('emit86.js',big,awl)
    (folder/'BIG.BIN').write_bytes(big_raw)
    (folder/'BIG.EXE').write_bytes(stage('pack86.js',big_raw,folder/'AWP.wasm'))
    linux = folder/'linux'
    subprocess.run(['node',ROOT/'tools/build37.js',linux,folder,'--args','--tools'],check=True)
    src = linker(linux=True)
    (linux/'awl64.tw').write_bytes(src)
    wasm = stage('twc.js',src,seed)
    (linux/'awl64.wasm').write_bytes(wasm)
    raw = stage('emit64.js',wasm,linux/'filters/emit64.wasm')
    tool = stage('pack64.js',raw,linux/'filters/pack64.wasm')
    raw = stage('emit64.js',linked,linux/'awl64.wasm')
    for name,data in [('awl64',tool),('app',stage('pack64.js',raw,linux/'awp64.wasm'))]:
        (linux/name).write_bytes(data)
        (linux/name).chmod(0o755)


if __name__=='__main__':
    build(ROOT/'build/e41')
