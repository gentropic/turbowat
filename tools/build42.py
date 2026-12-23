"""E42. Stage project files and link references without aggregate files."""
import struct
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

from build import binutil, cmd
from build18 import ROOT, loader, stage
from build35 import application
from build38 import compiler
from build41 import demo_units, large_units, linker


def source(tool,profile='files42'):
    return subprocess.check_output(['node','-e',
        "process.stdout.write(require('./tools/"+profile+"')."+tool+")"],cwd=ROOT)


def linux_adapter(*,large=False,objects=True,incremental=False):
    with TemporaryDirectory() as wd:
        flags = ['--defsym','objects=1'] if objects else []
        if incremental:
            if large or not objects:
                raise ValueError('E49 needs the small object adapter')
            flags.extend(['--defsym','incremental=1'])
        if large:
            flags.extend(['--defsym','large=1','-I',ROOT/'src/adapters'])
        cmd([binutil('as'),'--64',*flags,ROOT/'src/adapters/filter64.s','-o','host.o'],wd)
        cmd([binutil('ld'),'-m','elf_x86_64','--oformat','binary','-Ttext','0','host.o','-o','host.bin'],wd)
        return (Path(wd)/'host.bin').read_bytes()


def linux_image(folder,raw,*,large=False,objects=True,incremental=False):
    # Bind only the first private function. Keep the E24 ELF layout.
    if objects and raw[12:17]!=bytes.fromhex('554889e548'):
        raise ValueError('unexpected Linux refill entry')
    host = linux_adapter(large=large,objects=objects,incremental=incremental)
    if objects:
        adapter, displacement = host[:-4],host[-4:]
        image = adapter+raw[:12]+b'\xe9'+displacement+raw[17:]
    else:
        image = host+raw
    # Ask the standard packager for ELF headers for this total size.
    header = stage('pack64.js',image[172:],folder/'filters/pack64.wasm')[:232]
    assert struct.unpack_from('<Q',header,96)[0]==len(image)+232
    return header+image


def toolset(folder,profile='files42'):
    named = profile!='files42'
    compiler(folder,profile=profile if named else 'import38')
    application(folder,io='args')
    seed = ROOT/'bootstrap/module.wasm'
    fn = 'linker' if named else 'files'
    for name,key,src in [('AWL','L',source(fn+'()',profile)),('MKWAT','M',source('mkwat()'))]:
        wasm = stage('twc.js',src,seed)
        raw = stage('emit86.js',wasm,'-Oz')
        exe = loader(key,4,system_drive=True,application_tools=True,objects=key=='L',
                     named=named and key=='L')
        if len(raw)>=(18240 if key=='L' else 4096):
            raise ValueError(name+' exceeds code allocation')
        for ext,data in [('TW',src),('WAS',wasm),('BIN',raw),('EXE',exe)]:
            (folder/(name+'.'+ext)).write_bytes(data)
    linux_tools(folder,source(fn+'(true)',profile),profile)


def build(folder):
    toolset(folder)
    plan,units = demo_units()
    (folder/'PROJECT.LST').write_bytes(plan)
    (folder/'BUILD.BAT').write_bytes(stage('mkwat.js',plan,folder/'MKWAT.WAS'))
    for name,src in units.items():
        (folder/(name+'.TW')).write_bytes(src)
    # Compare both workloads against the E41 in-memory link stream.
    ref = folder/'reference.wasm'
    ref.write_bytes(stage('twc.js',linker(),ROOT/'bootstrap/module.wasm'))
    for dest,stem,objects in [(folder,'APP',[(k,stage('twc.js',v)) for k,v in units.items()]),
                              (folder/'big','BIG',list(large_units()))]:
        dest.mkdir(exist_ok=True)
        stream = bytearray()
        for name,data in objects:
            (dest/(name+'.WAS')).write_bytes(data)
            stream.extend(name.encode()+b'\n'+data)
        if stem=='BIG':
            (dest/'PROJECT.LST').write_bytes(b''.join(b'='+k.encode()+b'\r\n' for k,_ in objects))
        raw = stage('emit86.js',stream,ref)
        (dest/(stem+'.BIN')).write_bytes(raw)
        (dest/(stem+'.EXE')).write_bytes(stage('pack86.js',raw,folder/'AWP.wasm'))
        (dest/(stem+'.TXT')).write_bytes(b'A')


def linux_tools(folder,src,profile):
    seed = ROOT/'bootstrap/module.wasm'
    linux = folder/'linux'
    flags = {'files42':[], 'exports43':['--exports'], 'packed44':['--packed'],
             'indices45':['--indices']}[profile]
    subprocess.run(['node',ROOT/'tools/build37.js',linux,folder,'--args','--tools',*flags],check=True)
    (linux/'awl64.tw').write_bytes(src)
    wasm = stage('twc.js',src,seed)
    (linux/'awl64.wasm').write_bytes(wasm)
    raw = stage('emit64.js',wasm,linux/'filters/emit64.wasm')
    (linux/'awl64').write_bytes(linux_image(linux,raw))
    (linux/'awl64').chmod(0o755)


if __name__=='__main__':
    build(ROOT/'build/e42')
