"""E64. Recover a typed compiler with two independently linked phases."""
from build18 import ROOT, loader, stage
from build42 import source
from build50 import boot
from build58 import build as recovery
from build60 import units, link, linker
from build62 import frontend


def phases(text=None):
    if text is None:
        text = frontend('types63')
    # Keep the prefix writer's input live across the return from parse.
    # In particular [24] still holds the output limit.
    patch = text[text.index('fn patch('):text.index('fn take(')]
    finish = text[text.index('fn index('):text.index('export fn run(')]
    parser = text[:text.index('fn index(')].replace(patch,'') + text[text.index('export fn run('):]
    for line in ['    if ok() { ignore = finish(out) }\n','    store32(24,p-start)\n']:
        if parser.count(line) != 1:
            raise ValueError('Unexpected E63 handoff')
        parser = parser.replace(line,'')
    modules = dict(units(parser, 'take'))
    # The second image has the same two ABI stubs. Only include helpers
    # used by the prefix writer, in dependency order.
    def body(name):
        start = text.index('fn '+name+'(')
        depth = 0
        for i in range(text.index('{',start),len(text)):
            depth += (text[i]=='{') - (text[i]=='}')
            if not depth:
                return text[start:i+1]
        raise ValueError('Incomplete helper '+name)
    helpers = '\n'.join(body(n) for n in ['refill','write','ok','fail','nameByte','after','alias'])
    tail = helpers+'\n'+patch+finish+'''export fn run(n:i32) -> i32 {
    let z = finish(load32(4))
    z = load32(20)-load32(4)
    if load32(16) { z = -load32(16) }
    return z
}
'''
    return modules, {'PREFIX':tail.encode()}


def compiler(paged, *, phase_bytes=16896):
    exe = loader('C',3,application_tools=True,named=True,packed=True,wide=True,
                 phases64=True,paged64=paged,phase_bytes=phase_bytes)
    return exe.replace(b'AWC.BIN',b'GEN.BIN')


def dos(t,base,app,*,checked,split):
    boot(t,base)
    for name,exe in [
        ('NEWE',loader('E',4)), ('DENSE',loader('E',4,compact58=True)),
        ('NEWP',loader('P',4)),
        ('AWC',loader('C',3,application_tools=True,named=True,packed=True,wide=True)),
        ('AWN',loader('L',4,application_tools=True,objects=True,named=True).replace(b'AWL.BIN',b'AWN.BIN')),
        ('GEN',compiler(False)), ('PAGE',compiler(True)),
    ]:
        t.put('A',name+'.EXE',exe)
    for name,folder,emit in [('TWE',checked,'TWE'),('TWP',base,'NEWE'),('AWC',app,'DENSE')]:
        t.put('A',name+'.TW',(folder/(name+'.TW')).read_bytes())
        for ext in ['WAS','BIN']:
            t.put('ref',name+'.'+ext,(folder/(name+'.'+ext)).read_bytes())
        t.step(f'A:TWC <A:{name}.TW >{name}.WAS')
        t.step(f'A:{emit} <{name}.WAS >{name}.BIN')
        t.lines.append('rem tick '+name)

    src = linker()
    wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
    t.put('A','AWN.TW',src)
    t.put('ref','AWN.WAS',wasm)
    t.put('ref','AWN.BIN',stage('emit86.js',wasm,'-Oz'))
    t.step('A:TWC <A:AWN.TW >AWN.WAS')
    t.step('A:NEWE <AWN.WAS >AWN.BIN')
    t.lines.append('rem tick AWN')
    ref = t.folder/'ref'
    parser,prefix = phases()
    groups = [(parser,'GEN','AGAIN'),(prefix,'FIN','FINAL')]
    for modules,name,again in groups:
        plan = ('\r\n'.join(modules)+'\r\n').encode()
        t.put('A',name+'.LST',plan)
        for unit,src in modules.items():
            t.put('A',unit+'.TW',src)
            wasm = stage('twc.js',src)
            t.put('ref',unit+'.WAS',wasm)
            t.put('ref',unit+'.OLD',wasm)
            t.step(f'A:AWC <A:{unit}.TW >{unit}.WAS')
        raw = link(ref,plan,ref/'AWN.WAS')
        if len(raw)>=16896:
            raise ValueError('phase exceeds shared code slot')
        t.put('ref',name+'.BIN',raw)
        t.put('ref',again+'.BIN',raw)
        t.step(f'A:AWN <A:{name}.LST >{name}.BIN')
    t.lines.append('rem tick FIRST')
    for modules,name,again in groups:
        for unit in modules:
            t.step(f'REN {unit}.WAS {unit}.OLD')
            t.step(f'A:GEN <A:{unit}.TW >{unit}.WAS')
        t.step(f'A:AWN <A:{name}.LST >{again}.BIN')
    t.lines.append('rem tick SECOND')
    # Use the paged adapter for an actual compiler unit as well as examples.
    t.step('A:PAGE <A:LEX.TW >PAGED.WAS')
    t.put('ref','PAGED.WAS',(ref/'LEX.WAS').read_bytes())
    t.lines.append('rem tick PAGED')
    t.put('B','REJECT.TW',b'export fn run(n:i32) -> i32 { view s = [0,n] return s }')
    t.lines.extend(['A:GEN <REJECT.TW','if errorlevel 25 goto fail','if not errorlevel 24 goto fail'])

    # Register entry with n=4. Only these two trusted programs use the COM
    # memory layout. They touch a single byte at DS:1000h.
    stub = bytes.fromhex('b80400 31d2 e80400 b44c cd21')
    t.put('A','RUN.STB',stub)
    for name,status in [('LEN',42),('TRAP',253)]:
        src = b'''export fn run(n:i32) -> i32 {
    let i = 0
    view s = [4096,n]
    let total = s.len
    store8(4096,38)
    total += s[i]
    return total
}
'''
        if name=='TRAP':
            src = src.replace(b'i = 0',b'i = n')
        t.put('B',name+'.TW',src)
        wasm = stage('types63.js',src)
        raw = stage('emit86.js',wasm,'-Oz',checked/'emit56.wasm')
        for ext,data in [('WAS',wasm),('BIN',raw),('COM',stub+raw)]:
            t.put('ref',name+'.'+ext,data)
        t.step(f'A:PAGE <{name}.TW >{name}.WAS')
        t.step(f'A:NEWE <{name}.WAS >{name}.BIN')
        t.step(f'COPY /B A:RUN.STB+{name}.BIN {name}.COM')
        t.lines.extend([name,f'if errorlevel {status+1} goto fail',f'if not errorlevel {status} goto fail'])
    t.lines.append('rem tick RAN')
    for name in ('SUM','BAD'):
        src = (checked/'B'/(name+'.TW')).read_bytes()
        src = src.replace(b'view s = n',b'view s = [65534,n]').replace(b'i = s\n',b'i = s.len\n')
        t.put('B',name+'.TW',src)
        wasm = stage('types63.js',src)
        raw = stage('emit86.js',wasm,'-Oz',checked/'emit56.wasm')
        for tool,inp,ext,data in [('GEN','TW','WAS',wasm),('NEWE','WAS','BIN',raw),
                                  ('NEWP','BIN','EXE',stage('pack86.js',raw))]:
            t.put('ref',name+'.'+ext,data)
            t.step(f'A:{tool} <{name}.{inp} >{name}.{ext}')
    for name in ('LEFT.TW','RIGHT.TW','MAIN.TW','PROJECT.LST'):
        t.put('B',name,(app/name).read_bytes())
    t.finish()


def build(folder):
    recovery(folder, linux_frontend=source('frontend(false)','types63'), dos_builder=dos)


if __name__=='__main__':
    build(ROOT/'build/e64')
