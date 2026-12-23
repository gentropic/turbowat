"""E68. Fixed arrays of scalar and structure locals."""
from build18 import ROOT
from build61 import build as overlays
from build65 import build as structures
from build66 import linker
from build67 import frontend as previous

CAPACITY = 22016


def frontend():
    text = previous()

    def edit(old,new):
        nonlocal text
        if text.count(old)!=1:
            raise ValueError(old)
        text = text.replace(old,new)

    def part(name):
        return (ROOT/f'src/frontend/{name}68.tw').read_text()+'\n'

    edit('            if lo==0x77656976', '''            if lo==0x726f66 { k = 19 } // for
            if lo==0x6e69 { k = 20 } // in
            if lo==0x77656976''')
    helpers = text[text.index('fn emitLocal('):text.index('// A view')]
    edit(helpers,'')
    edit(text[text.index('// Resolve one field'):text.index('fn emitCall(')],helpers+part('index'))
    text = text.replace('path67(','path68(')
    edit('                    if id>=0 {\n                        if load8(864+id)>2', '''                    if id>=0 {
                        store8(959,0)
                        if load8(864+id)>2''')
    edit('                        ignore = put(32)\n                        ignore = put(id)',
         '                        ignore = select68(id)')
    # The outermost destination commits a complete flattened value.
    start = text.index('    j = width\n    while (j>1)')
    edit(text[start:text.index('fn value63(',start)],'''    if i>=0 { z = stores68(i,width) }
    return p
}

''')
    edit('fn record67(','''fn stores68(i:i32,j:i32) -> i32 {
    let z = 0
    while (j>1) & ok() {
        j = j-1
        z = set68(i+j)
        store8(32+32*(i+j),32)
    }
    return 0
}

fn record67(''')
    edit('                    z = emitLocal(src+j)','                    z = select68(src+j)')
    edit('fn value63(',part('array')+'fn value63(')
    edit(text[text.index('// A struct occupies'):text.index('// 3 = then')],
         part('binding')+part('assign')+part('for'))
    edit('    store8(928,255)\n    while !done','    store8(862,0)\n    store8(928,255)\n    while !done')
    edit('            else { if k>6 { ignore = fail(13) } }','''            else {
                if k==19 {
                    p = for68(stop,end,top)
                    top = top+1
                } else { if k>6 { ignore = fail(13) } }
            }''')
    edit('                    if load8(top)==4 {','''                    if load8(top)>=32 {
                        ignore = advance68(load8(top)-32)
                        store8(top,4)
                    }
                    if load8(top)==4 {''')
    return text


def build(folder):
    overlay = folder/'overlay'
    _,bounds,slot = overlays(overlay,paired=True,source=frontend(),records='disk',near=linker)
    structures(folder,source=linker,capacity=CAPACITY,language=frontend,
               fixture='array68',overlay=overlay)
    return bounds,slot


if __name__=='__main__':
    build(ROOT/'build/e68')
