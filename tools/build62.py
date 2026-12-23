"""E62. Use the same overlay compiler with either name store."""
from build import ROOT
from build60 import frontend as split_source
from build61 import build as overlay


def frontend(profile='view59'):
    text = split_source(profile)

    def edit(old, new, count=1):
        nonlocal text
        if text.count(old) != count:
            raise ValueError('unexpected E60 source: '+old)
        text = text.replace(old, new)

    # The logical name range no longer depends on the input window.
    edit('base<2896', 'base<1472')
    edit('store32(1288,start-32)', 'store32(1288,2864)')
    edit('fn after(', '''fn nameByte(p:i32) -> i32 { return write(-p,-1) }

fn nameWord(p:i32) -> i32 {
    return nameByte(p)+nameByte(p+1)*256+nameByte(p+2)*65536+nameByte(p+3)*16777216
}

fn after(''')
    edit('p+1+(load8(p)&127)', 'p+1+(nameByte(p)&127)')
    for arg,count in [('slot',4), ('slot+1+j',1), ('slot+j',1),
                      ('c+i-1',1), ('base+i-1',1)]:
        edit(f'load8({arg})', f'nameByte({arg})', count)
    edit('store8(p,load8(q))', 'store8(p,nameByte(q))')
    edit('store8(q,c)', 'ignore = write(-q,c)')
    for addr in ['slot', 'slot+1+j', 's']:
        edit(f'store8({addr},', f'ignore = write(-({addr}),', 2 if addr == 'slot' else 1)
    edit('if (load32(slot)==0x6d656d06) & ((load32(slot+4)&0xffffff)==0x79726f) { ignore = fail(18) }',
         '''if nameByte(slot)==6 {
                if (nameWord(slot)==0x6d656d06) & (nameWord(slot+3)==0x79726f6d) { ignore = fail(18) }
            }''')
    # At export time all arities and local names have expired. Keep space
    # for one more 31-byte name, its framing and the final code header.
    edit('let prefix = 0', 'let prefix = 0\n    let sent = 0')
    edit('            j = nameByte(slot)-128', '''            if p>1240 {
                ignore = write(-1,p-out)
                sent = sent+p-out
                p = out
            }
            j = nameByte(slot)-128''')
    edit('store32(20,p+bodies)', 'store32(20,sent+p+bodies)')
    return text


def build(folder, profile='view59'):
    source = frontend(profile)
    return {mode: overlay(folder/mode, source=source, records=mode)
            for mode in ('resident','disk')}


if __name__ == '__main__':
    for name,(raw,bounds,capacity) in build(ROOT/'build/e62').items():
        print(name, len(raw), bounds, capacity)
