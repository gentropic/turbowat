"""E50. Stage clean work disks and keep byte references off both drives."""
import json
import struct
from tempfile import TemporaryDirectory
from pathlib import Path

from build18 import ROOT, loader, seed, stage
from build42 import linux_adapter, source
from build49 import build as project


class Trial:
    def __init__(self,folder):
        self.folder = folder
        self.files = {'A':[], 'B':[], 'ref':[]}
        self.lines = ['B:']

    def put(self,drive,name,data):
        if drive=='B' and not name.endswith(('.TW','.LST')):
            raise ValueError('source-only work disk')
        if name in self.files[drive]:
            raise ValueError(name)
        path = self.folder/drive/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        self.files[drive].append(name)

    def step(self,line):
        self.lines.extend([line,'if errorlevel 1 goto fail'])

    def finish(self):
        lines = self.lines+['echo Recovery complete','goto finished',':fail',
                            'echo Recovery failed',':finished','']
        self.put('A','RECOVER.BAT','\r\n'.join(lines).encode())
        (self.folder/'files.json').write_text(json.dumps(self.files,indent=2)+'\n')


def boot(t,base):
    for key in 'CE':
        stem = 'TW'+key
        t.put('A',stem+'.EXE',loader(key,4,small_code=True,system_drive=True))
        t.put('A',stem+'.BIN',(base/(stem+'.BIN')).read_bytes())


def dos(t,base,app,*,checked=None,split=None):
    boot(t,base)
    if checked:
        t.put('A','DENSE.EXE',loader('E',4,compact58=True))
    for key in 'CEP':
        t.put('A','NEW'+key+'.EXE',loader(key,4,small_code=True))
    for name,key in [('AWC','C'),('AWS','S'),('AWL','L'),('AWP','P'),('MKWAT','M')]:
        exe = loader(key,3 if key=='C' else 4,application_tools=True,named=True,
                     packed=key=='C',wide=key=='C',objects=key in 'SLM',
                     segmented=key in 'LP',incremental=key=='M')
        t.put('A',name+'.EXE',exe)
    for name in ['TWC','TWE','TWP','AWC','AWS','AWL','AWP','MKWAT']:
        src = base if name.startswith('TW') else app
        if checked and name=='TWE':
            src = checked
        t.put('A' if split else 'B',name+'.TW',(src/(name+'.TW')).read_bytes())
        for ext in ['WAS','BIN']:
            t.put('ref',name+'.'+ext,(src/(name+'.'+ext)).read_bytes())
        compiler = 'TWC' if name in ('TWC','TWE') else 'NEWC' if name in ('TWP','AWC') else 'AWC'
        emitter = 'TWE' if name in ('TWC','TWE') else 'NEWE'
        if checked and name=='AWC':
            emitter = 'DENSE'
        prefix = 'A:' if split else ''
        t.step(f'A:{compiler} <{prefix}{name}.TW >{name}.WAS')
        t.step(f'A:{emitter} <{name}.WAS >{name}.BIN')
        t.lines.append('rem tick '+name)
    # The streaming BIN needs loader hooks. Package the resident compiler
    # instead, using the frozen Wasm and 8086 fixtures as independent checks.
    t.put('A' if checked else 'B','MOD.TW',(base/'MOD.TW').read_bytes())
    raw = (ROOT/'tests/fixtures/module86d.bin').read_bytes()
    t.put('ref','MOD.WAS',(ROOT/'bootstrap/module.wasm').read_bytes())
    t.put('ref','MOD.BIN',raw)
    t.put('ref','MOD.EXE',stage('pack86.js',raw))
    t.step('A:NEWC <A:MOD.TW >MOD.WAS' if checked else 'A:NEWC <MOD.TW >MOD.WAS')
    t.step('A:NEWE <MOD.WAS >MOD.BIN')
    t.step('A:NEWP <MOD.BIN >MOD.EXE')
    t.lines.append('rem tick MOD')
    if checked:
        for name in ('SUM','BAD'):
            t.put('B',name+'.TW',(checked/'B'/(name+'.TW')).read_bytes())
            for tool,src,dst in [('AWC','TW','WAS'),('NEWE','WAS','BIN'),('NEWP','BIN','EXE')]:
                out = name+'.'+dst
                t.put('ref',out,(checked/'ref'/out).read_bytes())
                t.step(f'A:{tool} <{name}.{src} >{out}')
            t.lines.append('rem tick '+name)
    if split:
        split(t)
    for name in ['LEFT.TW','RIGHT.TW','MAIN.TW','PROJECT.LST']:
        t.put('B',name,(app/name).read_bytes())
    for name in ['LEFT.WAS','RIGHT.WAS','MAIN.WAS','LINK.LST','APP.BIN','APP.EXE']:
        t.put('ref',name,(app/name).read_bytes())
    for name in ['BUILD.BAT','LEFT.C49','RIGHT.C49','MAIN.C49']:
        t.put('ref',name,(app/'reference'/name).read_bytes())
    t.step('A:MKWAT <PROJECT.LST >BUILD.BAT')
    t.lines.append('BUILD.BAT')
    t.finish()


# Profile 0 uses the ordinary E24 adapter. The other filters use
# directory reads, large streams, or paired incremental reads.
PROFILES = [
    ('AWC64',dict(objects=False)),
    ('AWS64',dict(objects=True)),
    ('AWL64',dict(objects=True,large=True)),
    ('AWP64',dict(objects=False,large=True)),
    ('MKWAT64',dict(objects=True,incremental=True)),
]


def packager():
    base = source("source('pack64')",'output17').decode()
    preamble = base[:base.index('// E24.')]
    header = base[base.index('fn header('):base.index('export fn run(')]
    header = header.replace('return adapter(out+232)','return out+232')
    chunks = source('packager()','segments47').decode()
    chunks = chunks[chunks.index('fn chunk('):chunks.index('// E47.')]
    lines = ['fn adapter(p:i32) -> i32 {','    let end = p']
    for i,(name,options) in enumerate(PROFILES):
        data = linux_adapter(**options)
        lines.append(f'    if load32(24)=={i} {{ // {name}')
        if options['objects']:
            data,delta = data[:-4],data[-4:]
            lines.append(f'        store32(20,{int.from_bytes(delta,"little",signed=True)})')
        if len(data)+232+24>3366-548:
            raise ValueError('adapter exceeds DOS staging space')
        for j in range(0,len(data),24):
            words = struct.unpack('<6I',data[j:j+24].ljust(24,bytes(1)))
            lines.append('        end = chunk(end,'+','.join(f'0x{x:08x}' for x in words)+')')
        lines.extend([f'        end = p+{len(data)}','    }'])
    lines.extend(['    return end','}',''])
    return (preamble+chunks+'\n'.join(lines)+header+
            (ROOT/'src/backend/cross50.tw').read_text()).encode()


def linux(t,base,app):
    boot(t,base)
    tools = app/'linux'
    t.put('A','EMIT.EXE',loader('E',4))
    for name,src in [('TWE',source("source('emit64')",'output17')),('TWP',packager())]:
        t.put('B',name+'.TW',src)
        wasm = stage('twc.js',src)
        raw = stage('emit86.js',wasm,'-Oz')
        if len(raw)>=(16384 if name=='TWE' else 8192):
            raise ValueError(f'{name} exceeds code slot at {len(raw)} bytes')
        t.put('ref',name+'.WAS',wasm)
        t.put('ref',name+'.BIN',raw)
        t.step(f'A:TWC <{name}.TW >{name}.WAS')
        t.step(f'A:TWE <{name}.WAS >{name}.BIN')
        t.lines.append('rem tick '+name)
    for i in range(len(PROFILES)):
        t.put('A',f'PACK{i}.EXE',loader('P',4,elf_profile=i))
    targets = [(i,name) for i,(name,_) in enumerate(PROFILES)]
    for i,name in targets+[(0,'AWE64')]:
        stem = name.lower()
        src = (tools/(stem+'.tw')).read_bytes()
        wasm = (tools/(stem+'.wasm')).read_bytes()
        raw = stage('emit64.js',wasm,tools/'filters/emit64.wasm')
        t.put('B',name+'.TW',src)
        t.put('ref',name+'.WAS',wasm)
        t.put('ref',name+'.RAW',raw)
        t.put('ref',name+'.ELF',(tools/stem).read_bytes())
        t.step(f'A:TWC <{name}.TW >{name}.WAS')
        t.step(f'A:EMIT <{name}.WAS >{name}.RAW')
        t.step(f'A:PACK{i} <{name}.RAW >{name}.ELF')
        t.lines.append('rem tick '+name)
    t.finish()


def build(folder):
    with TemporaryDirectory() as wd:
        base,app = Path(wd)/'seed',Path(wd)/'project'
        seed(base)
        project(app)
        dos(Trial(folder/'dos'),base,app)
        linux(Trial(folder/'linux'),base,app)


if __name__=='__main__':
    build(ROOT/'build/e50')
