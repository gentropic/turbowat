"""TurboWAT E02. No user-supplied binaries. Test only trusted local fixtures."""
from pathlib import Path
import os, platform, random, subprocess as sp, tempfile, hashlib, struct
import unicorn as uc
from unicorn import x86_const as reg

ROOT=Path(__file__).resolve().parents[2]
PAGE=65536
BASE=98304
TRAP=1<<32
ZERO=bytes(2*PAGE)
MASK=TRAP-1
nchecks=0

def call(args,data=b'',ok=True):
    p=sp.run(args,input=data,capture_output=True,timeout=30)
    if (p.returncode==0)!=ok or p.returncode<0:
        raise RuntimeError((args,p.stderr[:500],p.returncode))
    return p.stdout,p.stderr.decode().strip()

def xt(blob,n,mem,measure=None,*,trace=None,linear_limit=2*PAGE,stack_trace=None):
    # Nonadjacent page mappings. The gap has no valid physical memory.
    m=uc.Uc(uc.UC_ARCH_X86,uc.UC_MODE_16)
    code,stack,a,b=0x10000,0x20000,0x40000,0x70000
    assert linear_limit in (PAGE//2, PAGE, 2*PAGE)
    for page in (code,stack): m.mem_map(page,PAGE)
    low_size=min(PAGE,linear_limit)
    m.mem_map(a,low_size)
    if linear_limit>PAGE: m.mem_map(b,PAGE)
    assert len(blob)<=PAGE
    # For full segments, stop at the harness RET instead of reserving an IP.
    stop=5 if len(blob)>=0xf000 else 0xf000
    m.mem_write(code,blob)
    m.mem_write(a,mem[:low_size])
    if linear_limit>PAGE: m.mem_write(b,mem[PAGE:])
    m.mem_write(stack+0xfffc,b'\x00\xf0')
    for r,v in [(reg.UC_X86_REG_CS,code>>4),(reg.UC_X86_REG_SS,stack>>4),
                (reg.UC_X86_REG_SP,0xfffc),(reg.UC_X86_REG_DS,a>>4),
                (reg.UC_X86_REG_ES,b>>4),(reg.UC_X86_REG_AX,n&65535),
                (reg.UC_X86_REG_DX,n>>16)]:
        m.reg_write(r,v)
    low=[stack+0xfffc]
    if trace is not None:
        # Only guest linear memory. Keep instruction fetches and SS separate.
        def observe_page(m,access,address,size,value,bias):
            trace(address+bias,size,access==uc.UC_MEM_WRITE,value)
        for page,base in ((a,0),(b,PAGE)):
            m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,observe_page,
                       user_data=base-page,begin=page,end=page+PAGE-1)
    if stack_trace is not None:
        def observe_stack(m,access,address,size,value,user):
            stack_trace(address-stack,size,access==uc.UC_MEM_WRITE,value)
        m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,observe_stack,
                   begin=stack,end=stack+PAGE-1)
    if measure:
        def observe(m,access,address,size,value,user):
            low[0]=min(low[0],address)
        m.hook_add(uc.UC_HOOK_MEM_WRITE,observe,begin=stack,end=stack+65535)
    interrupts=[]
    def on_int(em,num,unused):
        interrupts.append(num)
        em.emu_stop()
    m.hook_add(uc.UC_HOOK_INTR,on_int)
    m.emu_start(code,code+stop,count=80000000)
    if interrupts:
        assert interrupts==[3]
        r=TRAP
    else:
        assert m.reg_read(reg.UC_X86_REG_IP)==stop
        assert m.reg_read(reg.UC_X86_REG_SP)==(0xfffc if stop==5 else 0xfffe)
        assert m.reg_read(reg.UC_X86_REG_DS)==a>>4
        assert m.reg_read(reg.UC_X86_REG_ES)==b>>4
        r=m.reg_read(reg.UC_X86_REG_AX)+(m.reg_read(reg.UC_X86_REG_DX)<<16)
    if measure:
        print(' ',measure,'stack bytes below entry SP',stack+0xfffc-low[0])
    data=m.mem_read(a,low_size)
    if linear_limit>PAGE: data+=m.mem_read(b,PAGE)
    return r,bytes(data)

def build(label,source=None,wasm=None,report=False):
    if source is not None:
        msg=call(['./front','m.wasm'],source)[1]
        wasm=Path('m.wasm').read_bytes()
        call(['./front','r.wasm'],source)
        assert Path('r.wasm').read_bytes()==wasm
        if report: print(label,msg)
    else:
        Path('m.wasm').write_bytes(wasm)
    if label=='lexer': assert wasm==(ROOT/'tests/fixtures/lexer.wasm').read_bytes()
    if report: print(' wasm sha256',hashlib.sha256(wasm).hexdigest())
    images={}
    for mode in ['64','86','86c','86d']:
        file=mode+'.bin'
        log=call(['./back',mode,file],wasm)[1]
        images[mode]=Path(file).read_bytes()
        call(['./back',mode,file],wasm)
        assert images[mode]==Path(file).read_bytes()
        if report: print(' ',mode,log)
    Path('wrap.S').write_text('.text\n.globl tw_run\ntw_run:\n.incbin "64.bin"\n.section .note.GNU-stack,"",@progbits\n')
    call(['gcc',str(ROOT/'tests/native/driver.c'),'wrap.S','-o','native'])
    def run(n,result,mem=ZERO,after=None):
        global nchecks
        n&=MASK
        if after is None: after=mem
        assert len(mem)==len(after)==2*PAGE
        for mode in ['V8','64','86','86c','86d']:
            if mode in images and mode!='64':
                got,buf=xt(images[mode],n,mem,mode if label=='lexer' and nchecks==0 else None)
            else:
                args=['./native'] if mode=='64' else ['node',str(ROOT/'tools/runner.js'),'m.wasm']
                packet=call(args+[str(n)],mem)[0]
                got=struct.unpack_from('<Q',packet)[0]
                buf=packet[8:]
            if got!=result or buf!=after:
                at=next((i for i,(x,y) in enumerate(zip(buf,after)) if x!=y),None)
                raise AssertionError((mode,label,n,got,result,'first memory difference',at))
        nchecks+=1
    return run

def lex_tests():
    src=(ROOT/'src/frontend/lexer.tw').read_bytes()
    run=build('lexer',src,report=True)
    def check(name,data):
        seq=call(['./front','--e02-tokens'],data)[0].splitlines()
        records=[tuple(map(int,line.split())) for line in seq]
        status=int(len(records)>2729)*2
        records=records[:2729]
        mem=data.ljust(2*PAGE,b'\0')
        expected=bytearray(mem)
        counts=[sum(k==i for k,_,_ in records) for i in [1,2]]
        struct.pack_into('<4I',expected,BASE,*counts,len(records),status)
        for i,record in enumerate(records):
            struct.pack_into('<3I',expected,BASE+16+12*i,*record)
        run(len(data),(-status if status else len(records))&MASK,mem,bytes(expected))
        if name: print(' ',name,len(data),'bytes',len(records),'tokens',*counts,'status',status)
        return records
    check('self',src)
    check('sum',(ROOT/'examples/sum.tw').read_bytes())
    check('empty',b'')
    assert check('edges',b'// skip\r\na_1 42->')==[(1,9,3),(2,13,2),(3,15,2)]
    check('operators',b'<= >= != == = ! -> / + -\n//eof')
    check('every byte',bytes(range(256)))
    # The C trace runs with fixed 512-byte input buffering.
    for i in [512,65536]:
        got=check('boundary '+str(i),b' '*(i-3)+b'ore_grade123 77')
        assert got==[(1,i-3,12),(2,i+10,2)]
    check('max input',b'//'+b'x'*(BASE-3)+b'\n')
    check('full table',b'+'*2729)
    check('overflow',b'+'*2730)
    for n in [BASE+1,MASK]:
        bad=bytearray(ZERO); bad[BASE+12]=1
        run(n,MASK,ZERO,bytes(bad))
    rng=random.Random(2040)
    for _ in range(14):
        alphabet=b'AZ_es12 730-=>!/\r\t\n<=(){}:|&+'
        check('',bytes(rng.choices(alphabet,k=rng.randrange(1,350))))
    print(' lexer cases',nchecks)

def memory_tests():
    before=nchecks
    mem=bytes((i*19+3)&255 for i in range(2*PAGE))
    addresses=[0,1,65532,65533,65534,65535,65536,65537,131067,131068,131069,131070,131071,131072,0x80000000,0xfffffffe,MASK]
    for width in (1,4):
        suffix=width*8
        for write in (False,True):
            body=f'store{suffix}(p, 305419896) ' if write else ''
            src=f'export fn run(p:i32) -> i32 {{ {body}return load{suffix}(p) }}'
            run=build('access '+str((width,write)),src.encode())
            for p in addresses:
                if p+width>2*PAGE:
                    run(p,TRAP,mem)
                else:
                    out=bytearray(mem)
                    if write: out[p:p+width]=bytes.fromhex('78563412')[:width]
                    run(p,int.from_bytes(out[p:p+width],'little'),mem,bytes(out))
    run=build('WABT fixture',wasm=(ROOT/'tests/fixtures/boundary.wasm').read_bytes(),report=True)
    for n in addresses:
        p=n+1
        if p+4>2*PAGE:
            run(n,TRAP,mem)
        else:
            out=bytearray(mem)
            struct.pack_into('<I',out,p,0x89abcdef)
            run(n,0x89abcdef,mem,bytes(out))
    print(' memory cases',nchecks-before)
def regressions():
    before=nchecks
    edges=[-2147483648,-2147483647,-65536,-1,0,1,63,64,65535,65536,2147483646,2147483647]
    run=build('sum',(ROOT/'examples/sum.tw').read_bytes())
    for n in range(-2,20): run(n,max(n,0)**2)
    run=build('calls',b'''fn add(a:i32,b:i32)->i32 {return a+b}
        fn answer()->i32 {return 42}
        fn combine(x:i32,y:i32,z:i32)->i32 {return x-y+z}
        export fn run(n:i32)->i32 {const cap:i32=answer() let x=n
            x=x+1 return n+combine(x,add(n,cap),cap)}''')
    for n in edges: run(n,(n+1)&MASK)
    run=build('compare',b'''export fn run(n:i32)->i32 {
        let v=0 const b=0-1-n
        if n==b {v=v+1} if n!=b {v=v+2}
        if n<=b {v=v+4} if n>=b {v=v+8}
        if n<b {v=v+16} if n>b {v=v+32}
        return v}''')
    for n in edges: run(n,22 if n<0 else 42)
    run=build('nested',b'''export fn run(n:i32)->i32 { let i=0 let j=0 let x=0
       while i<n {j=0 while j<i {x=x+1 j=j+1} i=i+1} return x}''')
    for n in range(10): run(n,n*(n-1)//2)
    print(' arithmetic and control cases',nchecks-before)
def negative():
    cases=['const x=0 x=3 return x','return unknown','return n < n < n',
           'return 12xyz','return 2147483648','return run(n)','return load32()',
           'return '+'('*40+'1'+')'*40,'let x=x return x','return 1 return 2']
    for body in cases:
        call(['./front','bad'],('export fn run(n:i32)->i32 {'+body+'}').encode(),False)
    b=(ROOT/'tests/fixtures/boundary.wasm').read_bytes()
    failures=[b[:k] for k in range(len(b))]+[b+b'x',b.replace(b'\x20\0',b'\x20\x09',1),
              b.replace(b'\x36\x00\x01',b'\x36\x03\x01'),
              b.replace(b'\x10\x00',b'\x10\x01',1)]
    for arch in ('64','86','86c','86d'):
        for bad in failures: call(['./back',arch,'bad'],bad,False)
    print(' rejected',len(cases),'source cases and',len(failures),'binary cases per target mode')

def main():
    print(platform.machine(),platform.system(),'GCC',call(['gcc','-dumpfullversion'])[0].decode().strip(),
          'Node',call(['node','-v'])[0].decode().strip(),'Unicorn',uc.__version__)
    for name in ('front','back'):
        call(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror','-fstack-usage',str(ROOT/'seed'/(name+'.c')),'-o',name])
        print(call(['size',name])[0].decode().strip())
        print('GCC stack frames (bytes, not cumulative)')
        for line in Path(name+'.su').read_text().splitlines():
            if name+'.c:' in line: print(' ',line.split(':')[-1])
    lex_tests()
    memory_tests()
    regressions()
    negative()
    print('PASS',nchecks,'cases checked against V8, x86-64, baseline 8086, compact 8086 and dense 8086')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        main()
