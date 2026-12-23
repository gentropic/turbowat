"""E67. Flatten nested local structures in the streaming compiler."""
from build18 import ROOT
from build65 import build as structures, frontend as previous
from build66 import linker, prepare


def frontend():
    text = previous()

    def edit(old,new):
        nonlocal text
        if text.count(old)!=1:
            raise ValueError(old)
        text = text.replace(old,new)

    # Operator entries are two bytes wide. Pack their arities into
    # 1213..1243, leaving 24 layout bytes and 12 literal cursors.
    assert text.count('414+top')==2
    text = text.replace('414+top','812+(top>>1)')
    edit('    let i = t\n    let q = 0','''    let i = t
    let width = 0
    let kind = 0
    let q = 0''')
    edit('                if keyword(p,q)!=7 { z = fail(24) }','''                kind = 0
                store8(1241+i,width)
                if keyword(p,q)==7 { width = width+1 }
                else {
                    kind = member65(p,q,0)
                    if kind<0 { z = fail(24) }
                    else { width = width+load8(1241+kind) }
                }
                if width>24 { z = fail(11) }''')
    edit('                done = peek(p,end)!=44','''                done = peek(p,end)!=44
                store8(930+i,kind+128*done)''')
    edit('    store8(930,i)','    store8(1241+t,width)\n    store8(930,i)')
    edit('fn emitCall(',(ROOT/'src/frontend/path67.tw').read_text()+'\nfn emitCall(')
    edit('    let operand = 1','    let operand = delimiter>=0')
    start = text.index('fn parse(')
    pos = text.index('    while !done',start)
    text = text[:pos]+'    if delimiter<0 { delimiter = 0 }\n'+text[pos:]
    start = text.index('                        if peek(q,end)==46 {',pos)
    stop = text.index('                        ignore = put(32)',start)
    old = text[start:stop]
    view = old[old.index('                                if (load8(864+id)!=2)'):old.index('                            }\n                        } else')]
    edit(old,'''                        if load8(864+id)>2 {
                            q = path67(q,end,id)
                            if load8(958) { ignore = fail(24) }
                            id = load8(957)
                        } else {
                            if peek(q,end)==46 {
                                p = q+1
                                q = word(p,end)
'''+view+'''                            } else { if load8(864+id)==2 { ignore = fail(24) } }
                        }
''')
    edit(text[text.index('// Parse a literal or a copy'):text.index('fn value63(')],
         (ROOT/'src/frontend/value67.tw').read_text()+'\n')
    edit('record65(p,end,i,kind)','record67(p,end,i,kind,-1)')
    edit('    let width = 1+(fixed==2)','    let src = -1\n    let width = 1+(fixed==2)')
    edit(text[text.index('        // A dotted field'):text.index('            if i+width>24')],'''        // Consume a whole path once. A scalar leaf may start a longer expression.
        if !t & !fixed & (load8(930)>3) & letter(peek(p,end)) {
            stop = word(p,end)
            if stop-p>31 { z = fail(10) }
            t = lookup(p,stop)
            if t>=0 {
                if load8(864+t)>2 {
                    p = path67(stop,end,t)
                    src = load8(957)
                    fixed = load8(958)
                }
            } else {
                t = member65(p,stop,0)
                if t>2 { fixed = t }
            }
        }
        if fixed>2 {
            width = load8(1241+fixed)
''')
    edit('        if ok() { p = value63(p,end,i,fixed) }','''        if ok() {
            if src<0 { p = value63(p,end,i,fixed) }
            else {
                if fixed { p = record67(p,end,i,fixed,src) }
                else {
                    z = emitLocal(src)
                    p = parse(p,end,-1)
                }
            }
        }''')
    start = text.index('fn assign(')
    edit('    let j = 0\n    let ignore = 0\n    if i<0','    let ignore = 0\n    if i<0')
    edit(text[text.index('            if peek(p,end)==46',start):text.index('            if peek(p,end)==43',start)],'''            if peek(p,end)==46 {
                p = skip(path67(p,end,i),end)
                i = load8(957)
                kind = load8(958)
            }
''')
    return text


def build(folder):
    structures(folder,source=linker,prepare=prepare,language=frontend,fixture='rect67')


if __name__=='__main__':
    build(ROOT/'build/e67')
