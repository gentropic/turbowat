"""E60. Stage independently compilable units of the streaming frontend."""
import re
import subprocess

from build18 import ROOT, loader, stage
from build42 import source
from build55 import share_loads
from build58 import build as recovery


def frontend(profile='view59'):
    text = source('frontend()',profile).decode()
    # Give the repeated local.get encoding its own function. This brings
    # the program past the bootstrap's 48-definition limit.
    start = text.index('fn guard54(')
    helper = '''fn emitLocal(i:i32) -> i32 {
    let z = put(32)
    return put(i)
}

'''
    views,count = re.subn(r'put\(32\)\n +z = put\((\w+(?:\+1)?)\)',r'emitLocal(\1)',text[start:])
    if count!=8:
        raise ValueError('Unexpected E59 local.get sites')
    return text[:start]+helper+views


def units(text, module_start='patch'):
    # Only for this generated source, which has top-level definitions in
    # dependency order. Imports are derived once on the staging host.
    starts = {'refill':'STREAM', 'digit':'LEX', 'emitCall':'EXPR',
              'symbol':'STMT', module_start:'MODULE'}
    matches = list(re.finditer(r'^(?:export )?fn (\w+)\([^\n]*?-> i32',text,re.M))
    names = [m[1] for m in matches]
    if names[:2]!=['refill','write'] or names[-1]!='run' or len(set(names))!=len(names):
        raise ValueError('Expected unique definitions with loader hooks first and run last')
    if [n for n in names if n in starts]!=list(starts):
        raise ValueError('Unexpected E60 unit boundaries')
    owner, signature, bodies, imports = {}, {}, {}, {}
    public = set()
    for i,m in enumerate(matches):
        name = m[1]
        if name in starts:
            unit = starts[name]
            bodies[unit],imports[unit] = {},{}
        body = text[m.start():matches[i+1].start() if i+1<len(matches) else len(text)]
        for call in re.findall(r'\b(\w+)\s*\(',re.sub(r'//[^\n]*','',body)):
            if call in owner and owner[call]!=unit:
                imports[unit][call] = f'import "{owner[call]}" "{call}" {signature[call]}\n'
                public.add(call)
        owner[name],signature[name],bodies[unit][name] = unit,m[0],body
    for unit in bodies:
        src = ''.join(imports[unit].values())+'\n'
        for name,body in bodies[unit].items():
            src += ('export ' if name in public else '')+body
        yield unit,src.encode()


def linker():
    # Use the near linker. The E47 far ABI cannot service the E18 hooks.
    return share_loads(source('linker()','indices45').decode(),inline=True).encode()


def link(folder,plan,wasm,width=256):
    return subprocess.check_output(['node',ROOT/'tests/backend/files42.js',wasm,str(width)],
                                   input=plan,cwd=folder)


def split(t):
    # Keep the E58 segmented application linker and compiler available.
    # These two loaders select the new files in the same working directory.
    for name,original,exe in [
        ('AWN','AWL',loader('L',4,application_tools=True,objects=True,named=True)),
        ('GEN','AWC',loader('C',3,application_tools=True,named=True,packed=True,wide=True)),
    ]:
        old = (original+'.BIN').encode()
        if exe.count(old)!=1:
            raise ValueError(f'Unexpected loader for {name}')
        t.put('A',name+'.EXE',exe.replace(old,(name+'.BIN').encode()))

    src = linker()
    wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
    raw = stage('emit86.js',wasm,'-Oz')
    if len(raw)>=18240:
        raise ValueError('Near linker exceeds its code slot')
    t.put('A','AWN.TW',src)
    t.put('ref','AWN.WAS',wasm)
    t.put('ref','AWN.BIN',raw)
    t.step('A:NEWC <A:AWN.TW >AWN.WAS')
    t.step('A:NEWE <AWN.WAS >AWN.BIN')
    t.lines.append('rem tick AWN')

    modules = dict(units(frontend()))
    plan = ('\r\n'.join(modules)+'\r\n').encode()
    t.put('A','UNITS.LST',plan)
    for name,src in modules.items():
        t.put('A',name+'.TW',src)
        wasm = stage('twc.js',src)
        t.put('ref',name+'.OLD',wasm)
        t.put('ref',name+'.WAS',wasm)
        t.step(f'A:AWC <A:{name}.TW >{name}.WAS')
    raw = link(t.folder/'ref',plan,t.folder/'ref/AWN.WAS')
    if len(raw)>=18432:
        raise ValueError('Split compiler exceeds its code slot')
    t.put('ref','GEN.BIN',raw)
    t.step('A:AWN <A:UNITS.LST >GEN.BIN')
    t.lines.append('rem tick GEN')
    for name in modules:
        t.step(f'REN {name}.WAS {name}.OLD')
        t.step(f'A:GEN <A:{name}.TW >{name}.WAS')
    t.put('ref','AGAIN.BIN',raw)
    t.step('A:AWN <A:UNITS.LST >AGAIN.BIN')
    t.lines.append('rem tick AGAIN')
    example = (ROOT/'tests/fixtures/views59.tw').read_bytes()
    t.put('B','VIEWS.TW',example)
    t.put('ref','VIEWS.WAS',stage('view59.js',example))
    t.step('A:GEN <VIEWS.TW >VIEWS.WAS')


def build(folder):
    recovery(folder,split=split)


if __name__=='__main__':
    build(ROOT/'build/e60')
