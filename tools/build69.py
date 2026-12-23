"""E69. Checked static array frames for closed, nonrecursive modules."""
from build18 import ROOT, stage
from build52 import build as backends
from build61 import build as overlays
from build65 import build as structures
from build66 import linker
from build68 import frontend as previous

CAPACITY = 24576


def frontend():
    text = previous()

    def edit(old,new):
        nonlocal text
        if text.count(old)!=1:
            raise ValueError(old)
        text = text.replace(old,new)

    def part(name):
        return (ROOT/f'src/frontend/{name}69.tw').read_text()+'\n'

    edit(text[text.index('// Array kinds'):text.index('fn emitCall(')],part('frame'))
    edit(text[text.index('// Leave the first leaf'):text.index('fn value63(')],part('array'))
    edit(text[text.index('// Save the right side'):text.index('fn assign(')],'')
    text = text.replace('array68(','array69(').replace('update68(','update69(')
    edit('n = load8(959)','n = position69()')
    edit('fixed = fixed+32+32*(n==1)','fixed = fixed+32')
    edit('''                width = width*n
            }
            if i+width>24 { z = fail(11) }
            else { if n>1 { store8(865+i,n) } }''','''                if i+2>24 { z = fail(11) }
                if ok() {
                    store8(64+32*i,32)
                    store32(68+32*i,n)
                    store32(72+32*i,reserve69(4*n*width))
                }
                width = 2
            }
            if i+width>24 { z = fail(11) }''')
    edit('''            z = put(33)
            z = put(i)
            if fixed==2''','''            if fixed<32 { z = set68(i) }
            if fixed==2''')
    edit('''                ignore = put(33)
                ignore = put(i)
                if kind==2''','''                if kind<32 { ignore = set68(i) }
                if kind==2''')
    # Frames cannot coexist with unpartitioned access or reentrant imports.
    edit('store32(920,888)','store32(920,0)')
    edit('if pub==2 { p = external','if pub==2 { ignore = reserve69(-1) p = external')
    edit('if (k==10) | (k==11) { id =','if (k==10) | (k==11) { ignore = reserve69(-1) id =')
    edit('if (k==12) | (k==13) { p =','if (k==12) | (k==13) { ignore = reserve69(-1) p =')
    edit('    if i+width>24 { z = fail(11) }\n    if ok() { stop',
         '    if fixed==2 { z = reserve69(-1) }\n    if i+width>24 { z = fail(11) }\n    if ok() { stop')
    # The visibility bit already protects iteration bindings. Apply it
    # to const names so mutability is independent of the value kind.
    edit('    let width = 1+(fixed==2)','''    const immutable = fixed==1
    let width = 1+(fixed==2)
    if immutable { fixed = 0 }''')
    edit('            store32(12,i+width)','''            if immutable { store8(32+32*i,128+load8(32+32*i)) }
            store32(12,i+width)''')
    # Pack the live count with each statement marker. Byte 862 records
    # peak usage even after block-local names have left scope.
    edit('        if top+1>load32(920) { store32(920,top+1) }\n','')
    edit('                    if top>load32(920) { store32(920,top) }\n','')
    edit('''        store8(959,i+1)
        store8(931,w)
        store8(932,count68(a))''','''        store8(959,a+1)
        z = index69(32768+i)''')
    edit('z = select68(a+j)','z = select68(j)')
    edit('    store8(64+32*i,32)\n    return set68(i)','    return set68(i)')
    edit('store8(top,i+32)','store8(top,8*i+6)')
    edit('store8(top,k)','store8(top,8*load32(12)+k)')
    start = text.index('                    pending = load8(top)==3')
    edit(text[start:text.index('                        ignore = put(12)',start)],'''                    k = load8(top)&7
                    if load32(12)>load8(862) { store8(862,load32(12)) }
                    store32(12,load8(top)>>3)
                    pending = k==3
                    if k==6 {
                        ignore = advance68(load32(12))
                        k = 4
                    }
                    if k==4 {
''')
    edit('            ignore = patchBody(body+6,load32(12)-args)',
         '''            if load8(862)>load32(12) { store32(12,load8(862)) }
            ignore = patchBody(body+6,load32(12)-args)''')
    edit('    let leading = 1\n','')
    edit('''            if !leading { ignore = fail(13) }
            else { p = binding(stop,end,(k==2)+2*(k==16)) }''',
         '            p = binding(stop,end,(k==2)+2*(k==16))')
    edit('            leading = 0\n','')
    # Permit magnitude 2^31 only immediately under unary minus.
    edit('fn literal(p:i32,end:i32)','fn literal(p:i32,end:i32,negative:i32)')
    edit('p = literal(p,end)','p = literal(p,end,(top>800) & (load8(top-2)==107) & (load8(top-1)==8))')
    edit('(d>7))','(d>7+negative))')
    edit('if (p-start>=31)', 'if (x<0) | (p-start>=31)')
    return text


def wide_source(count):
    definitions = ''.join(f'fn f{i}() -> i32 {{ return {i} }}\n' for i in range(count-1))
    return (definitions+f'export fn run(n:i32) -> i32 {{ return f{count-2}()+n }}').encode()


def wide_trial(t,folder,twe):
    # Stage the Wasm object to isolate the streaming emitter's new limit.
    wasm = stage('struct65.js',wide_source(253),'1',folder)
    raw = stage('emit86.js',wasm,'-Oz',twe)
    stub = bytes.fromhex('b80100 31d2 e80400 b44c cd21')
    t.put('A','WIDE.WAS',wasm)
    t.put('A','WIDE.STB',stub)
    t.put('ref','WIDE.BIN',raw)
    t.put('ref','WIDE.COM',stub+raw)
    t.lines.append('rem tick TRAP')
    t.step('A:TWE <A:WIDE.WAS >WIDE.BIN')
    t.step('COPY /B A:WIDE.STB+WIDE.BIN WIDE.COM')
    t.lines.extend(['WIDE','if errorlevel 253 goto fail','if not errorlevel 252 goto fail'])


def build(folder):
    overlay = folder/'overlay'
    _,bounds,slot = overlays(overlay,paired=False,source=frontend(),records='disk',near=linker)
    structures(folder,source=linker,capacity=CAPACITY,language=frontend,
               fixture='array68',overlay=overlay,frames=True,extra=wide_trial)
    backends(folder,live=True,wide=True)
    return bounds,slot


if __name__=='__main__':
    print(build(ROOT/'build/e69'))
