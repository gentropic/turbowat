"""Fixed trusted tests only. Never load arbitrary native code here."""
from pathlib import Path
import struct, os, tempfile, subprocess as sp
import pefile
import unicorn as u
import unicorn.x86_const as x
from build import ROOT, tools, compile_tw, link, cmd, build

def word(mem,p):
    return struct.unpack('<I',mem.mem_read(p,4))[0]
def wide(mem,p):
    s=bytearray()
    while len(s)<512:
        pair=mem.mem_read(p+len(s),2)
        if pair==b'\0\0': return s.decode('utf-16le')
        s.extend(pair)
    raise AssertionError('unterminated string')

def win(blob,fail=False):
    pe=pefile.PE(data=blob)
    h=pe.OPTIONAL_HEADER
    assert pe.FILE_HEADER.Machine==0x14c and h.Magic==0x10b and h.Subsystem==2
    assert len(pe.sections)==3 and len(blob)==max(s.PointerToRawData+s.SizeOfRawData for s in pe.sections)
    # Aligned tiny sections have over 50% zero bytes. Check every structural warning.
    assert all(w.startswith("Byte 0x00 makes up ") for w in pe.get_warnings()),pe.get_warnings()
    # Load sections by RVA. Resolve the actual descriptors, not magic call sites.
    m=u.Uc(u.UC_ARCH_X86,u.UC_MODE_32)
    m.mem_map(h.ImageBase,h.SizeOfImage)
    m.mem_write(h.ImageBase,pe.get_memory_mapped_image())
    stub=0x700000
    m.mem_map(stub,4096)
    m.mem_write(stub,b'\xc2\x10\x00') # stdcall ret 16
    targets={(b'USER32.dll',b'MessageBoxW'):stub,(b'KERNEL32.dll',b'ExitProcess'):stub+16}
    for dll in pe.DIRECTORY_ENTRY_IMPORT:
        for fn in dll.imports:
            addr=targets.pop((dll.dll,fn.name))
            m.mem_write(fn.address,struct.pack('<I',addr))
    assert not targets
    m.mem_map(0x800000,65536)
    top=0x80fff0
    m.reg_write(x.UC_X86_REG_ESP,top)
    state={'out':b'','code':None}
    def api(m,addr,sz,_):
        sptr=m.reg_read(x.UC_X86_REG_ESP)
        if addr==stub:
            hwnd,text,title,flags=struct.unpack('<4I',m.mem_read(sptr+4,16))
            assert hwnd==flags==0 and wide(m,title)=='TurboWAT E02.5'
            assert not state['out']
            if not fail: state['out']=wide(m,text).encode('ascii')
            m.reg_write(x.UC_X86_REG_EAX,int(not fail))
            m.reg_write(x.UC_X86_REG_ECX,0xabcdef)
            m.reg_write(x.UC_X86_REG_EDX,0xfe1234)
        else:
            assert addr==stub+16
            state['code']=word(m,sptr+4)
            if state['code']!=2: assert sptr==top-8
            m.emu_stop()
    m.hook_add(u.UC_HOOK_CODE,api,begin=stub,end=stub+16)
    m.emu_start(h.ImageBase+h.AddressOfEntryPoint,0,count=250000)
    return state['code'],state['out']

def dos(blob,fail=False):
    magic,last,pages,relocs,hparas,extra,_,ss,sptr,_,ip,cs,_,_=struct.unpack_from('<14H',blob)
    assert magic==0x5a4d and not relocs and len(blob)==(pages-1)*512+(last or 512)
    image=blob[hparas*16:]; base=0x1400
    assert (ss*16+sptr)<=len(image)+extra*16
    m=u.Uc(u.UC_ARCH_X86,u.UC_MODE_16)
    m.mem_map(0,1<<20)
    m.mem_write(base*16,image)
    for reg,val in [(x.UC_X86_REG_SP,sptr),(x.UC_X86_REG_SS,ss+base),
                    (x.UC_X86_REG_DS,base-16),(x.UC_X86_REG_ES,base-16),(x.UC_X86_REG_CS,cs+base)]:
        m.reg_write(reg,val)
    state={'code':None,'out':b''}
    def service(m,num,_):
        assert num==0x21
        ah=m.reg_read(x.UC_X86_REG_AH)
        if ah==0x40:
            assert m.reg_read(x.UC_X86_REG_BX)==1
            n=m.reg_read(x.UC_X86_REG_CX)
            ptr=m.reg_read(x.UC_X86_REG_DS)*16+m.reg_read(x.UC_X86_REG_DX)
            if not fail: state['out']+=bytes(m.mem_read(ptr,n))
            m.reg_write(x.UC_X86_REG_AX,5 if fail else n)
            m.reg_write(x.UC_X86_REG_EFLAGS,(m.reg_read(x.UC_X86_REG_EFLAGS)&~1)|int(fail))
        else:
            assert ah==0x4c
            state['code']=m.reg_read(x.UC_X86_REG_AL)
            if state['code']!=2: assert m.reg_read(x.UC_X86_REG_SP)==sptr
            m.emu_stop()
    m.hook_add(u.UC_HOOK_INTR,service)
    m.emu_start((cs+base)*16+ip,0,count=500000)
    return state['code'],state['out']

JS="""
const fs=require('fs');
let out='', trace=[];
const guest=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync('input.wasm')),{
  platform:{
    visit(x){trace.push('visit');const r=guest.on_visit(x);trace.push('back');return r},
    write(p,n){trace.push('write');p>>>=0;n>>>=0;const b=new Uint8Array(guest.memory.buffer);
      if(!n||n>255||p>b.length-n)return -1;
      const v=b.slice(p,p+n);if(v.some(c=>c<32||c>126))return -1;
      out+=Buffer.from(v).toString('ascii');return n;}
  }
}).exports;
let status;
try {status=guest.run(0)&255} catch(e){
 if(!(e instanceof WebAssembly.RuntimeError)||!e.message.includes('out of bounds'))throw e;
 status=2;
}
console.log(JSON.stringify([status,out,trace]));
"""
def check():
    import json
    src=(ROOT/'examples/hello.tw').read_bytes()
    greeting=b'Hello, yesterday!'
    with tempfile.TemporaryDirectory() as d:
        wd=Path(d); tools(wd)
        def case(label,source,status,out=b''):
            wasm=compile_tw(wd,source)
            a,b,trace=json.loads(cmd(['node','-e',JS],wd))
            assert (a,b.encode())==(status,out),(label,'JS',a,b)
            if label=='hello': assert trace==['visit','write','back']
            for mode in ['linux','dos','win']:
                blob=link(wd,wasm,mode)
                if mode=='linux':
                    r=sp.run([wd/'app'],capture_output=True,timeout=3)
                    actual=r.returncode,r.stdout
                else:
                    emu=dos if mode=='dos' else win
                    actual=emu(blob)
                    if label=='hello':assert emu(blob,True)==(1,b'')
                assert actual==(status,out),(label,mode,actual,status,out)
            print('PASS',label,status,out)
        case('hello',src,0,greeting)
        case('reordered imports',b'\n'.join([src.splitlines()[3],src.splitlines()[2]]+src.splitlines()[4:]),0,greeting)
        case('changed guest data',src.replace(b'33 + seed',b'63 + seed'),0,b'Hello, yesterday?')
        imp=b'import "platform" "write" fn say(a:i32,b:i32)->i32 '
        def simple(s):return ('export fn run(n:i32)->i32 { '+s+' }').encode()
        case('no imports',simple('return 71'),71)
        case('page one last byte',imp+simple('store8(131071, 90) return say(131071,1)'),1,b'Z')
        case('empty range',imp+simple('return say(0,0)'),255)
        case('bad character',imp+simple('return say(0,1)'),255)
        case('address overflow',imp+simple('return say(0-1,2)'),255)
        case('range overrun',imp+simple('return say(131071,2)'),255)
        case('over length cap',imp+simple('return say(0,256)'),255)
        case('guest trap',simple('return load32(131070)'),2)
        case('nested guest trap',src.replace(b'return write(p, 17)',b'return load8(131072)'),2)
        for bad in [src.replace(b'"platform"',b'"unknown"'),
                    src.replace(b'"visit"',b'"other"'),
                    src.replace(b'export fn on_visit',b'fn on_visit'),
                    b'import "platform" "write" fn say(n:i32)->i32 '+simple('return say(n)')]:
            wasm=compile_tw(wd,bad)
            for mode in ['linux','dos','win']:
                p=sp.run(['./back',mode,'reject'],input=wasm,cwd=wd,capture_output=True)
                assert p.returncode==1,p
        for bad in [src.replace(b'"visit"',b'"write"'),src.replace(b'"platform"',b'""'),
                    src.replace(b'write(p, 17)',b'write(p)'),src.replace(b'"visit"',b'"visit')]:
            p=sp.run(['./front','reject'],input=bad,cwd=wd,capture_output=True)
            assert p.returncode==1,p
        print('PASS 12 programs x 4 hosts, 2 host failures, 16 compile/link rejections')
        build(wd/'a',src); build(wd/'b',src)
        for f in (wd/'a').iterdir(): assert f.read_bytes()==(wd/'b'/f.name).read_bytes()
        print('PASS identical builds in two fresh directories on this host')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable assertions')
    check()
