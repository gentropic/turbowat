"""E06 streaming Wasm-to-MZ driver. Feed trusted, import-free modules."""
import argparse,struct,subprocess,sys,tempfile,shutil
from pathlib import Path
from build import binutil,ROOT,cmd

def adapter(wd,tool,pages):
    options=['--defsym','segmented=1','--defsym','pages='+str(pages)]
    if not tool: options+=['--defsym','result_mode=1']
    cmd([binutil('as'),'--32','--divide',*options,ROOT/'src/adapters/twc.s','-o','boot.o'],wd)
    cmd([binutil('ld'),'-m','elf_i386','--oformat','binary','-Ttext','0','-e','0','boot.o','-o','boot'],wd)
    syms=cmd([binutil('nm'),'boot.o'],wd).decode().splitlines()
    ptr=next(int(line.split()[0],16) for line in syms if line.endswith(' entry_pointer'))
    return bytearray((wd/'boot').read_bytes()),ptr

def records(path):
    with path.open() as file:
        for line in file:
            tag,*fields=line.split()
            yield tag,tuple(map(int,fields))

def link(wasm,target,backend,tool=False,limit=65536):
    if not 1<=limit<=65536: raise ValueError('invalid segment capacity')
    with tempfile.TemporaryDirectory() as tmp:
        wd=Path(tmp)
        obj,meta=wd/'obj',wd/'map'
        with meta.open('wb') as sink:
            subprocess.run([str(Path(backend).resolve()),'86m',obj],stdin=wasm,stdout=sink,check=True)
        offsets=[v[1] for tag,v in records(meta) if tag=='F']
        offsets.append(obj.stat().st_size)
        boot,ptr=adapter(wd,tool,0)
        base=len(boot)
        loc=[]
        used=0
        segments=[]
        for a,b in zip(offsets,offsets[1:]):
            size=b-a
            if size>limit: raise ValueError('function larger than segment')
            if used+size>limit:
                segments.append(used)
                base+=(used+15)&~15
                used=0
            loc.append((base//16,used))
            used+=size
        segments.append(used)
        pages=(base+used+15)//16
        if pages>0x8000: raise ValueError('load image exceeds 512 KiB experimental ceiling')
        boot2,ptr2=adapter(wd,tool,pages)
        if len(boot)!=len(boot2) or ptr!=ptr2: raise ValueError('startup changed size')
        seg,off=loc[-1]
        struct.pack_into('<HH',boot2,ptr,off,seg)
        # Linked code lives in a scratch file. Only placements and counters
        # stay resident. Stream segment relocation records to a second spool.
        nrel=1
        near=0
        with (wd/'image').open('w+b') as image, (wd/'rel').open('w+b') as rel:
            image.write(boot2)
            rel.write(struct.pack('<HH',ptr+2,0))
            with obj.open('rb') as raw:
                for (seg,off),a,b in zip(loc,offsets,offsets[1:]):
                    image.seek(seg*16+off)
                    left=b-a
                    while left:
                        chunk=raw.read(min(4096,left))
                        if not chunk: raise ValueError('short object')
                        image.write(chunk)
                        left-=len(chunk)
            image.truncate(pages*16)
            for kind,args in records(meta):
                if kind!='C': continue
                f,site,g=args
                s,o=loc[f]
                t,d=loc[g]
                at=o+site
                image.seek(s*16+at)
                if s==t:
                    # PUSH CS / CALL near / NOP. RETF consumes the saved CS.
                    image.write(struct.pack('<BBHB',14,232,(d-at-4)&65535,144))
                    near+=1
                else:
                    image.write(struct.pack('<BHH',154,d,t))
                    if nrel>=65535: raise ValueError('MZ relocation count overflow')
                    rel.write(struct.pack('<HH',at+3,s))
                    nrel+=1
            header=(28+4*nrel+15)&~15
            total=header+16*pages
            rel.seek(0); image.seek(0)
            with Path(target).open('wb') as dest:
                dest.write(struct.pack('<14H',0x5a4d,total%512,(total+511)//512,nrel,
                    header//16,0x2400,0x2400,pages+0x2000,0x4000,0,0,0,28,0))
                shutil.copyfileobj(rel,dest,4096)
                dest.write(bytes(header-dest.tell()))
                shutil.copyfileobj(image,dest,4096)
        return dict(segments=segments,near=near,far=nrel-1,relocations=nrel,exe=total)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('target',type=Path)
    ap.add_argument('--tool',action='store_true',help='compiler stdin/stdout ABI instead of run(0)')
    ap.add_argument('--limit',type=int,default=65536)
    ap.add_argument('--back',default=ROOT/'build/back')
    args=ap.parse_args()
    print(link(sys.stdin.buffer,args.target,args.back,args.tool,args.limit))
