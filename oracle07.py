"""Construct the complete report independently from WABT's disassembly."""
from collections import Counter
from pathlib import Path
import re,os
from check import call,MASK
def row(tag,*fields):
    return tag+''.join(' %X'%v for v in fields)+'\n'

def oracle(module):
    Path('fixture.wasm').write_bytes(module)
    text=call([os.getenv('OBJDUMP_WASM','wasm-objdump'),'-dx','fixture.wasm'])[0].decode()
    types=[args.count('i32') for args in re.findall(r'type\[\d+\] \((.*?)\) -> i32',text)]
    sig=list(map(int,re.findall(r'func\[\d+\] sig=(\d+)',text)))
    hist=Counter()
    output=[]
    edges=[]
    maxdepth=maxsp=memory=0
    blocks=re.split(r'^[0-9a-f]+ func\[\d+\].*?:$',text,flags=re.M)[1:]
    assert len(blocks)==len(sig)>0
    for f,listing in enumerate(blocks):
        args=slots=types[sig[f]]
        sp=peak=high=count=const=0
        frames=[]
        for line in listing.splitlines():
            match=re.match(r'\s*([a-f0-9]+): ([a-f0-9]{2}) .*?\|\s*(\S+)(.*)',line)
            if not match: continue
            adr,op,name,tail=match.groups()
            if name.startswith('local['):
                indices=re.findall(r'\d+',name)
                if indices: slots=int(indices[-1])+1
                continue
            hist[int(op,16)]+=1
            count+=1
            if name=='call':
                g=int(tail.split()[0])
                output.append(row('C',f,g,int(adr,16)))
                edges.append((f,g))
                sp+=1-types[sig[g]]
            elif name=='i32.const':
                sp+=1
                const+=int(tail)
            elif name=='local.get': sp+=1
            elif name=='local.set': sp-=1
            elif name.startswith('i32.store'): sp-=2; memory+=1
            elif name.startswith('i32.load'): memory+=1
            elif name=='i32.eqz': pass
            elif name.startswith('i32.'): sp-=1
            elif name in ('if','block','loop'):
                if name=='if': sp-=1
                frames.append(name)
                high=max(high,sum(v!='block' for v in frames))
            elif name=='end':
                if frames: frames.pop()
            elif name=='br_if': sp-=1
            else: assert name in ('br','else'),line
            assert sp>=0
            peak=max(peak,sp)
        assert sp==1 and not frames
        maxsp=max(maxsp,peak)
        maxdepth=max(maxdepth,high)
        output.append(row('F',f,sig[f],args,slots,count,peak,high,const&MASK))
    for op,n in sorted(hist.items()): output.append(row('O',op,n))
    output.append(row('M',len(types),len(sig),sum(hist.values()),len(edges),memory,maxsp,maxdepth))
    return ''.join(output).encode(),edges,(maxsp,maxdepth,len(edges),memory)
