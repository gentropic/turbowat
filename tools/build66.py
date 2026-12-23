"""E66. Compact the native near-linked phases of the E65 compiler."""
from textwrap import dedent, indent

from build18 import ROOT, loader, stage
from build60 import linker as previous
from build65 import build as structures


CAPACITY = 16896


def linker():
    text = previous().decode()

    def edit(old,new):
        nonlocal text
        if text.count(old)!=1:
            raise ValueError(old)
        text = text.replace(old,new)

    # AWN only runs in dense mode. Drop the unused frame layout.
    start = text.index('    if dense {',text.index('fn frame('))
    end = text.index('    return z',start)
    dense = text[text.index('\n',start)+1:text.index('    } else {',start)]
    edit(text[start:end],indent(dedent(dense),'    '))
    edit('        if !fast { z = pair(0x5250) }\n','')
    edit('hot = fast','hot = 1')
    edit('        pending = -1\n        if (op&-2)==32', '''        pending = -1
        // A call leaves DX:AX live until a store, return or spill.
        if hot & (op!=33) & ((op!=11) | (level!=0)) {
            z = pair(0x5250)
            hot = 0
        }
        if (op&-2)==32''')
    edit('z = setslot(d,dense,hot)', '''if (d>=-32) & (d<=16) {
                            z = operation(152+(d>>2)+33*hot,1)
                        } else { z = setslot(d,!hot,hot) }''')
    edit('const slot = 1051+2*(op-40)', '''// Private helper IDs. Two banks of 33 BP slots, then literals 0..32.
    const slot = 1051+2*(op-40)+1973*(op>=128)''')
    edit('dense = dense & !offset','''// Preserve both host hook stubs at their original offsets.
    dense = dense & !offset & ((op<194) | (load32(20)-base>=69))''')
    edit('else { z = binary(op) }','''else {
                if op>=194 { z = literal(op-194,1) }
                else {
                    if op>=128 { z = setslot(4*(op-152-33*(op>=161)),op<161,op>=161) }
                    else { z = binary(op) }
                }
            }''')
    edit('        store32(1228,1264)','''        i = 3200
        while i<3400 {
            store32(i,0)
            i = i+4
        }
        store32(1228,1264)''')
    edit('z = literal(1,dense)','z = operation(195,1)')
    edit('z = literal(0,dense)','z = operation(194,1)')
    edit('z = literal(value,dense)','''if (value>=0) & (value<=32) { z = operation(194+value,1) }
                            else { z = literal(value,dense) }''')
    return text.encode()


def prepare(t,folder):
    exe = loader('L',4,application_tools=True,objects=True,named=True,compact66=True)
    t.put('A','AWN.EXE',exe.replace(b'AWL.BIN',b'AWN.BIN'))
    raw = stage('emit86.js',(folder/'AWN.WAS').read_bytes(),'-Oz')
    if len(raw)>=18032:
        raise ValueError('Linker exceeds E66 slot')
    t.put('A','AWN.BIN',raw)
    t.step('COPY /B A:AWN.BIN AWN.BIN')
    for phase in ('GEN','FIN'):
        plan = (folder/(phase+'.LST')).read_bytes()
        t.put('A',phase+'.LST',plan)
        for unit in plan.decode().splitlines():
            name = unit+'.WAS'
            t.put('A',name,(folder/name).read_bytes())
            t.step(f'COPY /B A:{name} {name}')
        t.put('ref',phase+'.BIN',(folder/(phase+'.BIN')).read_bytes())
        t.step(f'A:AWN <A:{phase}.LST >{phase}.BIN')
        t.lines.append('rem tick '+phase)


def build(folder):
    structures(folder,source=linker,capacity=CAPACITY,prepare=prepare)


if __name__=='__main__':
    build(ROOT/'build/e66')
