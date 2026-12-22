"""E01. Run only the fixed test corpus, which we generate locally."""
import os, platform, random, subprocess as sp, tempfile, json, hashlib
from pathlib import Path
import unicorn as u
from unicorn import x86_const as xr

root = Path(__file__).resolve().parent
def call(args, data=b'', ok=True):
    p=sp.run(args,input=data,capture_output=True,timeout=30)
    if (p.returncode==0)!=ok:
        raise RuntimeError((args,p.stderr[:500],p.returncode))
    return p.stdout.decode(),p.stderr.decode().strip()

def xt(blob,n):
    # Real-mode 16-bit execution, 8086 instruction subset. Near return to 0xf000.
    m=u.Uc(u.UC_ARCH_X86,u.UC_MODE_16)
    m.mem_map(0,0x30000)
    m.mem_write(0x100,blob)
    m.reg_write(xr.UC_X86_REG_SS,0x2000)
    m.reg_write(xr.UC_X86_REG_SP,0xfffc)
    m.mem_write(0x2fffc,b'\0\xf0')
    m.reg_write(xr.UC_X86_REG_AX,n&65535)
    m.reg_write(xr.UC_X86_REG_DX,(n>>16)&65535)
    m.emu_start(0x100,0xf000,count=2000000)
    assert m.reg_read(xr.UC_X86_REG_IP)==0xf000
    assert m.reg_read(xr.UC_X86_REG_SP)==0xfffe
    return m.reg_read(xr.UC_X86_REG_AX)+(m.reg_read(xr.UC_X86_REG_DX)<<16)

def trial(label,src,args,ref):
    print(label)
    for cmd,data,file in [(['./front','m.wasm'],src,'m.wasm'),
                          (['./back','64','amd.bin'],None,'amd.bin'),
                          (['./back','86','xt.bin'],None,'xt.bin'),
                          (['./back','86c','xtc.bin'],None,'xtc.bin')]:
        data=data if data is not None else Path('m.wasm').read_bytes()
        print(' ',file,call(cmd,data)[1])
        b=Path(file).read_bytes()
        call(cmd,data)
        assert b==Path(file).read_bytes()
    raw=Path('xt.bin').read_bytes()
    assert len(raw)<0xef00
    expected=[ref(n)&0xffffffff for n in args]
    wasm=json.loads(call(['node','-e',"""
    const f=new WebAssembly.Instance(new WebAssembly.Module(
       require('fs').readFileSync('m.wasm'))).exports.run;
    console.log(JSON.stringify(JSON.parse(process.argv[1]).map(n=>f(n)>>>0)));
    """,json.dumps(args)])[0])
    call(['gcc','driver.c','wrap.S','-o','native'])
    native=list(map(int,call(['./native',*map(str,args)])[0].split()))
    emu=[xt(raw,n) for n in args]
    compact=[xt(Path('xtc.bin').read_bytes(),n) for n in args]
    for i,n in enumerate(args):
        assert expected[i]==wasm[i]==native[i]==emu[i]==compact[i],(label,n,expected[i],wasm[i],native[i],emu[i])
    print(' ',len(args),'agreement checks, wasm sha256',hashlib.sha256(Path('m.wasm').read_bytes()).hexdigest())
    return len(args)

def program(body):
    return ('export fn run(n: i32) -> i32 { '+body+' }').encode()

def tests():
    print(platform.machine(),platform.system(),call(['gcc','-dumpfullversion'])[0].strip(),
          'Node',call(['node','-v'])[0].strip(),'Unicorn',u.__version__)
    for name in ('front','back'):
        call(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror','-fstack-usage',str(root/(name+'.c')),'-o',name])
        print(call(['size',name])[0].strip())
        print('stack report (compiler functions only)')
        for line in Path(name+'.su').read_text().splitlines():
            if name+'.c:' in line: print(' ',line.split(':')[-1])
    Path('wrap.S').write_text('.text\n.globl tw_run\ntw_run:\n.incbin "amd.bin"\n.section .note.GNU-stack,"",@progbits\n')
    Path('driver.c').write_text(r"""#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
extern uint32_t tw_run(uint32_t);
int main(int argc,char **argv) {
  for(int i=1;i<argc;i++) printf("%u\n",(unsigned)tw_run((uint32_t)strtoll(argv[i],0,10)));
}
""")
    rng=random.Random(2350)
    edges=[-2147483648,-2147483647,-65536,-1,0,1,63,64,65535,65536,2147483646,2147483647]
    full=edges+[rng.randrange(-2**31,2**31) for _ in range(100)]
    count=trial('sum of odds',(root/'sum.tw').read_bytes(),list(range(-2,41))+[255,256,1024],lambda n:max(0,n)**2)
    count+=trial('carry, borrow, wrap',program('return n + 2147483647 - (65536 - n)'),full,lambda n:2*n+2147483647-65536)
    count+=trial('signed comparison',program('return n < (0 - 1 - n)'),full,lambda n:n < -1-n)
    count+=trial('overflow in signed compare',program('return n < 2147483647'),full,lambda n:n<2147483647)
    count+=trial('nested loops',program('let i=0 let j=0 let s=0 while i<n { j=0 while j<i { s=s+1 j=j+1 } i=i+1 } return s'),list(range(32)),lambda n:n*(n-1)//2)
    count+=trial('long forward branch',program('let s=0 while n<1 { '+'s=s+1 '*500+'n=1 } return s'),edges,lambda n:500 if n<1 else 0)
    count+=trial('increment, carry and wrap',program('n=n+1 return n'),full,lambda n:n+1)
    count+=trial('different destination, pending add and live value',program('let x=0 x=n+1 return n+(x+1)'),full,lambda n:2*n+2)
    count+=trial('constant in wrong order',program('n=1+n return n'),edges,lambda n:n+1)
    print('total cases',count)
    print('scaling one straight-line function')
    for k in [1,1000,2048,200000]:
        src=program('n=n+1 '*k+'return n')
        print(' ',k,call(['./front','big.wasm'],src)[1])
        b=Path('big.wasm').read_bytes()
        print('  x64',call(['./back','64','big.bin'],b)[1])
        print('  8086',call(['./back','86','big86.bin'],b,k<2048)[1])
        print('  8086c',call(['./back','86c','small86.bin'],b,k<200000)[1])
        if k<200000:
            compact=Path('small86.bin').read_bytes()
            assert len(compact)==28+8*k
            for n in edges: assert xt(compact,n)==(n+k)&0xffffffff
            print('  compact executed on',len(edges),'boundary inputs')
        assert call(['node','-e',"console.log(WebAssembly.validate(require('fs').readFileSync('big.wasm')))"])[0].strip()=='true'
    for bad in ['return unknown','let n=1 return n','return 2147483648',
                'return '+'('*40+'1'+')'*40,'let x=x return x']:
        call(['./front','bad'],program(bad),False)
    b=Path('m.wasm').read_bytes()
    for bad in [b[:-1],b+b'!',b[:1]+b'x'+b[2:],b[:-1]+b'\x6a\x0b',b.replace(b'\x20\x00',b'\x20\x7f',1)]:
        for arch in ['64','86','86c']:call(['./back',arch,'bad'],bad,False)
    print('5 source rejection cases, 5 binary rejection cases per backend. PASS')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable Python assertions')
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        tests()
