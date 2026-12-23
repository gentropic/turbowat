"""E65. Local structures in the two-phase DOS compiler."""
from textwrap import indent

from build18 import ROOT, loader, stage
from build50 import Trial
from build52 import source as guards
from build58 import emitter
from build60 import link, linker
from build62 import frontend as typed
from build64 import compiler, phases

CAPACITY = 19456


def frontend():
    text = typed('types63')

    def edit(old,new):
        nonlocal text
        if text.count(old)!=1:
            raise ValueError('Unexpected E64 source: '+old)
        text = text.replace(old,new)

    edit('if i<load32(1280) { slot = alias(slot) }',
         'if (base==1312) & (i<load32(1280)) { slot = alias(slot) }')
    edit('if (lo==0x736e6f63)', '''if (lo==0x75727473) & (hi==0x7463) { k = 18 } // struct
            if (lo==0x736e6f63)''')
    for name,anchor in [('struct65','fn emitCall('),('value65','fn value63(')]:
        edit(anchor,(ROOT/'src/frontend'/(name+'.tw')).read_text()+'\n'+anchor)
    edit('    ignore = streamLayout(n)\n    if ok() { p = skip(start,end) }',
         '''    store8(930,3)
    ignore = streamLayout(n)
    if ok() { p = skip(start,end) }
    while ok() & (keyword(p,word(p,probeEnd(p,end)))==18) {
        p = skip(declare65(p+6,end),end)
    }''')
    edit('(lookup(p,q)>=0) | (functionIndex(p,q)>=0)',
         '(lookup(p,q)>=0) | (functionIndex(p,q)>=0) | (member65(p,q,0)>=0)')
    field = text.index('                            if (load8(864+id)!=2)')
    old = text[field:text.index('                        } else { if load8(864+id)==2',field)]
    edit(old,'''                            if load8(864+id)>2 {
                                k = member65(p,q,load8(864+id))
                                if k<0 { ignore = fail(24) }
                                id = id+k
                            } else {
''' + indent(old,'    ') + '                            }\n')
    edit('if load8(864+id)==2 { ignore = fail(24) }',
         'if load8(864+id)>=2 { ignore = fail(24) }')
    edit('if (load8(864+i)==2) | (load8(864+s)!=2)',
         'if (load8(864+i)>=2) | (load8(864+s)!=2)')
    value = text.index('    if (peek(p,end)==91)!=(kind==2)')
    old = text[value:text.index('    return p\n}',value)]
    edit(old,'    if kind>2 { p = record65(p,end,i,kind) }\n    else {\n'
         + indent(old,'    ') + '    }\n')
    edit(text[text.index('fn binding('):text.index('fn assign(')],
         (ROOT/'src/frontend/binding65.tw').read_text()+'\n')
    edit('    const i = lookup(p,stop)\n    let ignore = 0',
         '''    let i = lookup(p,stop)
    let kind = load8(864+i)
    let j = 0
    let ignore = 0''')
    edit('            if peek(p,end)==46 { ignore = fail(24) }',
         '''            if peek(p,end)==46 {
                if kind<3 { ignore = fail(24) }
                else {
                    stop = word(p+1,end)
                    j = member65(p+1,stop,kind)
                    if j<0 { ignore = fail(24) }
                    i = i+j
                    kind = 0
                    p = skip(stop,end)
                }
            }''')
    edit('if load8(864+i)==2 { ignore = fail(24) }','if kind>=2 { ignore = fail(24) }')
    edit('value63(p,end,i,load8(864+i))','value63(p,end,i,kind)')
    edit('if load8(864+i)==2 { ignore = checkView(i) }','if kind==2 { ignore = checkView(i) }')
    return text


def build(folder,*,source=linker,capacity=CAPACITY,prepare=None,language=frontend,
          fixture='point65',overlay=None,frames=False,extra=None):
    folder = folder.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    awn = folder/'AWN.WAS'
    awn.write_bytes(stage('twc.js',source(),ROOT/'bootstrap/module.wasm'))
    for name,modules in zip(('GEN','FIN'),phases(language())):
        plan = ('\r\n'.join(modules)+'\r\n').encode()
        (folder/(name+'.LST')).write_bytes(plan)
        for unit,src in modules.items():
            (folder/(unit+'.TW')).write_bytes(src)
            (folder/(unit+'.WAS')).write_bytes(stage('twc.js',src))
        raw = link(folder,plan,awn)
        if len(raw)>=capacity:
            raise ValueError('Phase exceeds compiler slot')
        (folder/(name+'.BIN')).write_bytes(raw)
    (folder/'PAGE.EXE').write_bytes(compiler(True,phase_bytes=capacity))
    smoke(folder,prepare,fixture,overlay=overlay,frames=frames,extra=extra)


def smoke(folder,prepare,fixture,*,overlay=None,frames=False,extra=None):
    # A staged application trial. Full recovery remains a separate test.
    t = Trial(folder/'dos')
    if overlay:
        t.put('A','PAGE.EXE',(overlay/'AWC.EXE').read_bytes())
    else:
        for name in (('PAGE.EXE',) if prepare else ('PAGE.EXE','GEN.BIN','FIN.BIN')):
            t.put('A',name,(folder/name).read_bytes())
    live = overlay is not None
    twe_raw = stage('emit86.js',stage('twc.js',emitter(live=live,wide=frames)),'-Oz')
    if not frames and len(twe_raw)>=16384:
        raise ValueError('Emitter exceeds DOS slot')
    t.put('A','TWE.EXE',loader('E',4,system_drive=True,emitter69=len(twe_raw) if frames else None))
    t.put('A','TWE.BIN',twe_raw)
    # COM entry supplies n=1, calls the fixture and exits.
    stub = bytes.fromhex('b80100 31d2 e80400 b44c cd21')
    if frames:
        # Private low page for this 64-byte fixture at CS:1000h.
        # Preserve the input in AX while setting DS via BX.
        stub = stub[:3]+bytes.fromhex('8ccb 81c30001 8edb')+stub[3:]
    t.put('A','RUN.STB',stub)
    src = (ROOT/f'tests/fixtures/{fixture}.tw').read_bytes()
    t.put('B','POINT.TW',src)
    t.put('B','BAD.TW',src.replace(b'.x =',b'.z =',1))
    wasm = stage('struct65.js',src,'1',folder)
    twe = folder/'emit-dos.wasm'
    twe.write_bytes(stage('twc.js',guards('emit86',dos=True,live=live,wide=frames)))
    raw = stage('emit86.js',wasm,'-Oz',twe)
    if frames and len(stub)+len(raw)>0xf00:
        raise ValueError('COM code would overlap fixture data')
    for ext,data in [('WAS',wasm),('BIN',raw),('COM',stub+raw)]:
        t.put('ref','POINT.'+ext,data)
    if overlay:
        t.put('A','AWC.BIN',(overlay/'AWC.BIN').read_bytes())
        t.step('COPY /B A:AWC.BIN AWC.BIN')
    elif prepare:
        prepare(t,folder)
    else:
        for image in ('GEN.BIN','FIN.BIN'):
            t.step('COPY /B A:'+image+' '+image)
    t.lines.extend(['A:PAGE <BAD.TW','if errorlevel 25 goto fail','if not errorlevel 24 goto fail'])
    t.step('A:PAGE <POINT.TW >POINT.WAS')
    t.lines.append('rem tick POINT')
    t.step('A:TWE <POINT.WAS >POINT.BIN')
    t.step('COPY /B A:RUN.STB+POINT.BIN POINT.COM')
    if overlay:
        # Finish both COPY commands before POINT leaves ERRORLEVEL 127.
        trap = bytes.fromhex('b80400')+stub[3:]
        t.put('A','PAST.STB',trap)
        t.put('ref','PAST.COM',trap+raw)
        t.step('COPY /B A:PAST.STB+POINT.BIN PAST.COM')
    t.lines.extend(['POINT','if errorlevel 128 goto fail','if not errorlevel 127 goto fail'])
    if overlay:
        t.lines.append('rem tick NORMAL')
        t.lines.extend(['PAST','if errorlevel 254 goto fail','if not errorlevel 253 goto fail'])
    if extra:
        extra(t,folder,twe)
    t.finish()


if __name__=='__main__':
    build(ROOT/'build/e65')
