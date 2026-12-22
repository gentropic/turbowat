"""TurboWAT E02.5 — link the private ABI to four fixed hosts, offline."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os, base64, json, shutil, struct, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
def binutil(name):
    return os.getenv(name.upper(),name)

AD=ROOT/'src/adapters'
def cmd(args,wd,data=None):
    p=subprocess.run(args,cwd=wd,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if p.returncode: raise RuntimeError(p.stderr.decode())
    return p.stdout

def mz(code):
    if len(code)%16 or len(code)>65536: raise ValueError('DOS text alignment or range')
    # 2 paragraphs of header. No relocations. Two guest pages + 16 KiB stack.
    n=len(code)+32
    return struct.pack('<14H4x',0x5a4d,n%512,(n+511)//512,0,2,0x2400,0x2400,
                       len(code)//16+0x2000,0x4000,0,0,0,28,0)+code

def pe(code):
    # Fixed base for the experiment. win.s uses these addresses.
    if len(code)>0x10000: raise ValueError('PE text limit')
    align=lambda n:(n+511)&~511
    text=code.ljust(align(len(code)),b'\0')
    imp=bytearray(512)
    for i,(dll,fn) in enumerate([(b'USER32.dll',b'MessageBoxW'),(b'KERNEL32.dll',b'ExitProcess')]):
        base=0x11000
        lookup=0x40+i*8
        slot=0x50+i*8
        dllname=0x70+i*16
        hint=0x98+i*24
        struct.pack_into('<5I',imp,i*20,base+lookup,0,0,base+dllname,base+slot)
        for j in [lookup,slot]:struct.pack_into('<I',imp,j,base+hint)
        imp[dllname:dllname+len(dll)]=dll
        imp[hint+2:hint+2+len(fn)]=fn
    caption='TurboWAT E02.5'.encode('utf-16le')
    imp[0xe0:0xe0+len(caption)]=caption
    h=bytearray(512)
    struct.pack_into('<14H',h,0,0x5a4d,128,1,0,4,0,0xffff,0,0x100,0,0,0,64,0)
    struct.pack_into('<I',h,60,128)
    h[64:69]=bytes.fromhex('b8014ccd21')
    struct.pack_into('<4sHHIIIHH',h,128,b'PE\0\0',0x14c,3,0,0,0,224,0x103)
    o=152
    struct.pack_into('<HBB9I',h,o,0x10b,1,0,len(text),512,0x20200,
                     0x1000,0x1000,0x11000,0x400000,4096,512)
    struct.pack_into('<6H4IHH6I',h,o+40,5,1,0,0,5,1,0,0x33000,512,0,
                     2,0x100,0x100000,0x1000,0x100000,0x1000,0,16)
    struct.pack_into('<II',h,o+96+8,0x11000,60)
    struct.pack_into('<II',h,o+96+8*12,0x11050,16)
    for i,(name,size,rva,raw,offset,flags) in enumerate([
        (b'.text',len(code),4096,len(text),512,0x60000020),
        (b'.idata',512,0x11000,512,512+len(text),0xc0000040),
        (b'.bss',0x20200,0x12000,0,0,0xc0000080)]):
        struct.pack_into('<8sIIII12xI',h,376+40*i,name,size,rva,raw,offset,flags)
    return bytes(h)+text+imp

def tools(wd):
    for t in ('front','back'):
        cmd(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror',ROOT/'seed'/(t+'.c'),'-o',t],wd)

def compile_tw(wd,source):
    cmd(['./front','input.wasm'],wd,source)
    return (wd/'input.wasm').read_bytes()

def link(wd,wasm,mode):
    inc=cmd(['./back',mode,'body.bin'],wd,wasm)
    (wd/'guest.inc').write_bytes(inc)
    if mode=='linux':
        cmd(['gcc','-Os','-no-pie','-s','-Wl,--build-id=none',AD/'linux.S',AD/'linux.c','-o','app'],wd)
        return (wd/'app').read_bytes()
    cmd([binutil('as'),'--32','--divide',AD/(mode+'.s'),'-o','code.o'],wd)
    # Resolve absolute buffer offsets in the 16-bit adapter at CS:0.
    cmd([binutil('ld'),'-m','elf_i386','--oformat','binary','-Ttext','0','-e','0',
         'code.o','-o','text.bin'],wd)
    code=(wd/'text.bin').read_bytes()
    return mz(code) if mode=='dos' else pe(code)

def build(dest,source):
    with TemporaryDirectory() as d:
        wd=Path(d)
        tools(wd)
        wasm=compile_tw(wd,source)
        (wd/'hello.wasm').write_bytes(wasm)
        for mode,name in [('linux','hello-linux'),('dos','HELLO.EXE'),('win','HELLO32.EXE')]:
            (wd/name).write_bytes(link(wd,wasm,mode))
        (wd/'hello-linux').chmod(0o755)
        html=(AD/'web.html').read_text(encoding='utf-8').replace('__WASM__',base64.b64encode(wasm).decode())
        html=html.replace('__SOURCE__',json.dumps(source.decode()).replace('<','\\u003c'))
        (wd/'TurboWAT-Hello.html').write_text(html,encoding='utf-8',newline='\n')
        dest.mkdir(exist_ok=True,parents=True)
        for name in ['hello.wasm','HELLO.EXE','HELLO32.EXE','hello-linux','TurboWAT-Hello.html']:
            shutil.copy2(wd/name,dest/name)
            print(name,(dest/name).stat().st_size)
if __name__=='__main__':
    build(ROOT/'build/hello',Path(sys.argv[1] if len(sys.argv)>1 else ROOT/'examples/hello.tw').read_bytes())
