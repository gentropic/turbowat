"""Compare the same program across Wasm and both native targets."""
from collections import Counter
from hashlib import sha256
import json
import os
import struct
import subprocess
import pytest
import unicorn as uc
from unicorn import x86_const as reg

from dos import build
from machine import MASK, TRAP, ZERO, ROOT, xt, run64, host, js
from realmode import invoke

pytestmark = [pytest.mark.backend, pytest.mark.binutils]
ARRAY = (ROOT/'examples/points.tw').read_bytes()


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('toolchain')
    bounds,slot = build(folder)
    return folder,bounds,slot


@pytest.mark.parametrize('src,status', [
    (b'struct A{x:i32} struct B{x:i32}\r\nconst C:A=B{x:0}',24),
    (b'const Bad:[2]u8=[0,256]',24),
    (b'export fn run(n:i32)->i32{return missing}',3),
    (b'export fn run(n:i32)->i32{return n',9),
])
def test_frontend_diagnostic_status(tools,tmp_path,src,status):
    compile_all(tools,tmp_path,src,status)


def test_linux_driver_reference(tmp_path):
    obj, binary = tmp_path/'driver.o',tmp_path/'driver.bin'
    subprocess.run([os.getenv('AS','as'),'--64','-o',obj,ROOT/'runtime/compiler64.s'],check=True)
    subprocess.run([os.getenv('LD','ld'),'-m','elf_x86_64','--oformat','binary',
                    '-Ttext','0x4000e8','-Tbss','0x300000','-o',binary,obj],check=True)
    emitted = subprocess.check_output(['node','-e', '''
        const c = require('./compiler');
        const wasm = c.backend('driver64',c.build());
        const {memory,run} = new WebAssembly.Instance(new WebAssembly.Module(wasm)).exports;
        const length = run(0);
        if (length<=0 || run(4096)!==length) throw Error('Driver size mismatch');
        process.stdout.write(Buffer.from(memory.buffer,4096,length));
    '''], cwd=ROOT)
    assert emitted == binary.read_bytes()


def compile_all(tools,tmp_path,src,status=0):
    folder,bounds,slot = tools
    source = tmp_path/'INPUT.TW'
    source.write_bytes(src)
    dest = tmp_path/'OUT.WAS'
    proc = subprocess.run(['node', ROOT/'tw.js','compile',source,'-o',dest],stderr=subprocess.PIPE)
    assert proc.returncode == status, proc.stderr
    wasm = b'' if status else dest.read_bytes()
    d = folder
    out = tmp_path/'overlay.wasm'
    r = invoke('C',(d/'AWC.EXE').read_bytes(),d,tmp_path/'INPUT.TW',out,
               application=True,overlay=bounds,code_bytes=slot,dos=2,record_io=Counter(),
               short=len(src)<512)
    assert r['total']<=23504 and r['status']==status
    if status:
        prefix = f"Compiler error {status} at byte {r['offset']}".encode()
        assert proc.stderr.strip()==prefix+r['detail']
    assert out.read_bytes()==wasm
    return wasm



def images(folder,wasm,mode='-O2'):
    def emit(target):
        return subprocess.check_output(['node','-e',"""
            const fs = require('fs'), c = require('./compiler');
            const tool = fs.readFileSync(process.argv[1]);
            fs.writeFileSync(1,c.filter(tool,fs.readFileSync(0),process.argv[2]));
        """,folder/(target+'.wasm'),*([mode] if target=='i8086' else [])],cwd=ROOT,input=wasm)
    return emit('i8086'),emit('x86_64')


def program(body):
    return b'export fn run(n:i32) -> i32 { '+body+b' }'


def test_x64_masked_shifts_and_rotates(tools):
    # Include a different local, wrong multiplier and an unmasked sign bit.
    for shift in (1,7,16,31):
        scale = 1 << (32-shift)
        mask = scale-1
        for other,factor,keep in [('n',scale,mask),('m',scale,mask),
                                  ('n',scale-1,mask),('n',scale,mask|0x80000000)]:
            src = program(f'let m=19 return ((n>>{shift})&0x{keep:x}) | ({other}*0x{factor:x})'.encode())
            code = subprocess.check_output(['node','-e', '''
                const c=require('./compiler'), fs=require('fs');
                process.stdout.write(c.filter(fs.readFileSync(process.argv[1]),c.compile(fs.readFileSync(0),c.build())));
            ''',tools[0]/'x86_64.wasm'],cwd=ROOT,input=src)
            rotate = other=='n' and factor==scale and keep==mask
            if rotate:
                assert bytes([0xc1,0xc8,shift]) in code
            for n in [0,1,0x81234567,0xffffffff]:
                signed = n if n<2**31 else n-2**32
                value = ((signed>>shift)&keep)|((n if other=='n' else 19)*factor)
                assert run64(code,n,ZERO,limit=10000)[0]==value & MASK


def execute(tools,tmp_path,src,cases,*,bounds_trap=False):
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    for n,result in cases:
        expected = host(js(tmp_path/'OUT.WAS')+([] if bounds_trap else ['--unreachable']),n,ZERO)
        assert expected[0]==result
        assert xt(dos,n,ZERO)==expected
        assert run64(linux,n,ZERO,limit=100000)==expected
    return dos


@pytest.mark.parametrize('mode',[b'frames', b'frames auto', b'frames area32'])
def test_borrowed_suffix(tools,tmp_path,mode):
    src = (ROOT/'examples/borrow.tw').read_bytes().replace(b'frames auto',mode)
    execute(tools,tmp_path,src,[(0,142),(1,42),(2,32),(4,0),(6,0)])


@pytest.mark.parametrize('mode',[b'frames', b'frames area32'])
def test_borrowed_bytes(tools,tmp_path,mode):
    functions = (ROOT/'src/libwat/bytes.tw').read_bytes()
    src = mode+b'\n'+functions+b'''
        export fn run(n:i32)->i32 {
            let text="name:abc"
            let prefix:[]u8=text[:text.indexByte(':')]
            let other="name"
            return 40+prefix.equalBytes(other)+text.startsWith(prefix)
        }'''
    execute(tools,tmp_path,src,[(0,42)])


def test_borrowed_boundary(tools,tmp_path):
    src = b'''frames 16 area32
        fn first(data:[]u8)->i32{return data[0]}
        export fn run(n:i32)->i32{
            let bytes="*xyz"
            let part:[]u8=bytes[n:]
            return first(part)
        }'''
    execute(tools,tmp_path,src,[(0,42),(4,TRAP),(5,TRAP)])


def test_twbox_dos_compile(tools,tmp_path):
    src = subprocess.check_output(
        ['node', '-e', "process.stdout.write(require('./tools/twbox').source())"], cwd=ROOT)
    compile_all(tools,tmp_path,src)
    kit = tools[0]
    plan = tmp_path/'box.lst'
    plan.write_bytes(b'BOX\r\n')
    (tmp_path/'BOX.WAS').write_bytes((tmp_path/'overlay.wasm').read_bytes())
    app = tmp_path/'BOX.EXE'
    aws = (kit/'AWS.EXE').read_bytes()
    report = invoke('AWS',aws,tmp_path,plan,app,dos=2,short=True)
    print(report)
    assert not report['status'] and not (tmp_path/'TW18').exists()
    reference = tmp_path/'expected'
    subprocess.run(['node', ROOT/'tools/twbox.js',reference,'--target','dos'],check=True)
    assert app.read_bytes()==(reference/'twbox.exe').read_bytes()
    for i,(before,after) in enumerate([(b'platform',b'external'),(b'readFile',b'badEntry')]):
        (tmp_path/'BOX.WAS').write_bytes((tmp_path/'overlay.wasm').read_bytes().replace(before,after))
        bad = tmp_path/f'bad{i}.exe'
        assert invoke('AWS',aws,tmp_path,plan,bad,dos=2)['status']
        assert not bad.stat().st_size and not (tmp_path/'TW18').exists()


def test_byte_string_fields(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/fields.tw').read_bytes(),
            [(0,12),(1,42),(2,105),(3,MASK)])


def test_slice_iteration(tools,tmp_path):
    src = b'''frames auto
        struct Pair { code:u8, value:i32 }
        export fn run(n:i32)->i32 {
            let a:[3]Pair=[]
            let s:[]Pair=a[1:n]
            a[1]=Pair{code:2,value:39}
            let x=0
            for i,p in s { x=x+i+p.code+p.value }
            return x
        }'''
    execute(tools,tmp_path,src,[(0,TRAP),(1,0),(2,41),(3,42),(4,TRAP)])


def test_slice_bounds(tools,tmp_path):
    src = b'''export fn run(n:i32)->i32 {
        let a="AZ!" let s:[]u8=a[:2] return s[n]
    }'''
    execute(tools,tmp_path,src,[(0,65),(1,90),(2,TRAP),(MASK,TRAP)])


def test_view_iteration(tools,tmp_path):
    src = b'''export fn run(n:i32)->i32 {
        store8(65535,41)
        view v=[65535,2]
        let x=0
        for i,b in v { v=[0,0] x=x+i+b }
        return x
    }'''
    execute(tools,tmp_path,src,[(0,42)])


def test_index_rollback_and_collisions(tools,tmp_path):
    # Ab and BA collide under hash*33. Reuse their slots in reverse order.
    src = b"""frames auto
        struct Pair { Ab:i32, BA:i32 }
        fn split(n:i32)->(i32,i32) { return n,2 }
        export fn run(n:i32)->i32 {
            if n { let Ab,BA=split(n) n=Ab+BA }
            let BA,Ab=split(n)
            let p=Pair { Ab:BA, BA:Ab }
            return p.Ab+p.BA
        }"""
    execute(tools,tmp_path,src,[(0,2),(38,42)])
    (tmp_path/'overlay.wasm').unlink()
    compile_all(tools,tmp_path,src.replace(b'BA,Ab',b'BA,BA'),10)
    (tmp_path/'overlay.wasm').unlink()
    compile_all(tools,tmp_path,src.replace(b'BA:i32',b'Ab:i32'),10)


@pytest.mark.parametrize('pages',[1,2,3])
def test_declared_memory(tools,tmp_path,pages):
    src = f'memory {pages} 5 '.encode()+program(
        b'store32(n,42) let old=memgrow(0) return load32(n)+old+memsize()+memgrow(1)')
    dos,linux = images(tools[0],compile_all(tools,tmp_path,src))
    size = pages*65536
    for addr in (size-4,size-3,0xffffffff):
        valid = addr==size-4
        assert xt(dos,addr,bytes(size),linear_limit=size)[0]==(41+2*pages if valid else TRAP)
        assert run64(linux,addr,bytes(5*65536),growth=0)[0]==(42+3*pages if valid else TRAP)


def test_growth(tools,tmp_path):
    src = b'memory 1 4 '+program(
        b'let old=memgrow(n) store32(131072,old) return load32(131072)+memsize()')
    dos,linux = images(tools[0],compile_all(tools,tmp_path,src))
    assert xt(dos,2,bytes(65536),linear_limit=65536)[0]==TRAP
    for n,result in [(2,4),(3,5),(4,TRAP),(0xffffffff,TRAP)]:
        assert run64(linux,n,bytes(4*65536),growth=0)[0]==result
    assert run64(linux,2,bytes(4*65536),growth=2)[0]==2


def test_dos_large_spool(tools,tmp_path):
    body = b'let a:[1]i32=[] '+b'a[n]=n '*3100+b'return a[n]'
    wasm = compile_all(tools,tmp_path,b'fn first(n:i32)->i32 { '+body+b' } '+program(b'return first(n)'))
    assert len(wasm)>65536


@pytest.mark.parametrize('decl',[b'memory 65536 ',b'memory64 1 65537 ',b'memory64 1 2147483647 '])
def test_dos_large_target(tools,tmp_path,decl):
    compile_all(tools,tmp_path,decl+program(b'return memsize()'))


def test_dos_filter_extended_memory(tmp_path):
    src = tmp_path/'more.tw'
    src.write_bytes(b'memory 4 8 '+program(
        b'store8(65536,load8(262143)+memsize()) store8(131072,38) '
        b'store8(65537,load8(131072)+load8(65536)) return 2'))
    dest = tmp_path/'more.exe'
    subprocess.run(['node',ROOT/'tw.js','filter','dos',src,'-o',dest],check=True)
    exe = dest.read_bytes()
    reserve,_,ss,sp = struct.unpack_from('<4H',exe,10)
    cpu = uc.Uc(uc.UC_ARCH_X86,uc.UC_MODE_16)
    base = 0x10000
    size = len(exe)-32+16*reserve
    cpu.mem_map(base-4096,(size+8191)&~4095)
    cpu.mem_write(base,exe[32:]+bytes([0xaa])*(reserve*16))
    for r,v in [(reg.UC_X86_REG_CS,base>>4),(reg.UC_X86_REG_DS,(base>>4)-16),
                (reg.UC_X86_REG_SS,(base>>4)+ss),(reg.UC_X86_REG_SP,sp)]:
        cpu.reg_write(r,v)
    output = bytearray()
    def interrupt(m,num,_):
        assert num==0x21
        ax = m.reg_read(reg.UC_X86_REG_AX)
        if ax==0x4c00:
            m.emu_stop()
            return
        assert ax>>8 in (0x3f,0x40)
        n = 0
        if ax>>8==0x40:
            n = m.reg_read(reg.UC_X86_REG_CX)
            output.extend(m.mem_read((m.reg_read(reg.UC_X86_REG_DS)<<4)+m.reg_read(reg.UC_X86_REG_DX),n))
        m.reg_write(reg.UC_X86_REG_AX,n)
        m.reg_write(reg.UC_X86_REG_EFLAGS,m.reg_read(reg.UC_X86_REG_EFLAGS)&~1)
    cpu.hook_add(uc.UC_HOOK_INTR,interrupt)
    cpu.emu_start(base,base+size,count=300000)
    assert output==bytes([4,42])


def test_large_array(tools,tmp_path):
    src = b'memory 3 '+program(b'let a:[40000]i32=[] a[39999]=42 return a[n]')
    dos,linux = images(tools[0],compile_all(tools,tmp_path,src))
    mem = bytes(3*65536)
    assert xt(dos,39999,mem,linear_limit=len(mem))[0]==42
    assert run64(linux,39999,mem,limit=2000000)[0]==42


def test_arena_native(tools,tmp_path):
    src = b'memory 1 3 frames 1024\n'+(ROOT/'src/libwat/arena.tw').read_bytes()+program(
        b'let ok=arenaInit(0,190000,1024) let e=arenaEpoch(0) let m=arenaMark(0) '
        b'let p=arenaAlloc(0,4,4) ok=ok & arenaRewind(0,m,e) '
        b'let q=arenaAlloc(0,4,4) ok=ok & (p==q) & !arenaLive(0,p,4,e) '
        b'let big=arenaAlloc(0,n,64) return ok+big')
    dos,linux = images(tools[0],compile_all(tools,tmp_path,src))
    for n,result in [(20,65),(70000,0)]:
        assert xt(dos,n,bytes(65536),linear_limit=65536)[0]==result
        assert run64(linux,n,bytes(3*65536),growth=0,limit=100000)[0]==65


def test_large_native_calls(tools,tmp_path):
    src = tmp_path/'big.tw'
    src.write_bytes(b'fn big(n:i32)->i32 {'+b'n=n+1 '*12000+b'return n} '+
                    b'fn plus(n:i32)->i32 { return n+1 } '+program(b'return plus(n)'))
    dest = tmp_path/'big.elf'
    subprocess.run(['node',ROOT/'tw.js','filter','linux',src,'-o',dest],check=True)
    image = dest.read_bytes()
    data = struct.unpack_from('<Q',image,136)[0]
    assert data>=0x400000+len(image)>0x420000
    assert run64(image[404:],41,ZERO)[0]==42


def test_recursive_frames(tools,tmp_path):
    src = (ROOT/'examples/frames.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,14),(5,29)])
    _,mem = host(js(tmp_path/'OUT.WAS'),5,ZERO)
    assert struct.unpack_from('<5I',mem)==(7,5,6,4,5)
    assert mem[65536]==7


def test_frame_reuse(tools,tmp_path):
    # Released arrays and assignment scratch must not displace the next
    # allocation. Hidden record leaves reuse slots that held array tags.
    src = b'frames struct P { x:i32,y:i32 } '+program(b'''
        let a:[2]i32=[11,22]
        a=[a[1],a[0]]
        if n { let temp:[2]i32=[3,4] }
        if n { let p = P { x:5,y:6 } }
        for x in a { let temp:[1]i32=[x] }
        let b:[1]i32=[55]
        return a[0]+b[0]''')
    execute(tools,tmp_path,src,[(0,77),(1,77)])
    _,mem = host(js(tmp_path/'OUT.WAS'),1,ZERO)
    assert struct.unpack_from('<3I',mem)==(22,11,55)


def test_frame_calls_during_initialization(tools,tmp_path):
    src = b'''frames
        fn item() -> i32 { let a:[1]i32=[9] return a[0] }
        fn pair(x:i32,y:i32) -> i32 {
            let p:[2]i32=[x,item()]
            let q=p
            p=[y,item()]
            return q[0]*100+p[0]*10+p[1]
        }
    '''+program(b'let a:[1]i32=[3] return pair(a[0],n)+a[0]')
    execute(tools,tmp_path,src,[(2,332)])


def test_frame_exhaustion(tools,tmp_path):
    # 32 private frames of 2048 bytes fit. The 33rd must trap before
    # the recursive initializer can write into the raw page.
    src = (b'frames fn f(n:i32) -> i32 { let r=0 if n { let a:[512]i32=[f(n-1)'+
           b',1'*511+b'] r=a[0]+1 } return r } '+program(b'return f(n)'))
    execute(tools,tmp_path,src,[(1,1),(33,TRAP)])


@pytest.mark.parametrize('width,end',[(8,65535),(32,65532)])
def test_frame_raw_bounds(tools,tmp_path,width,end):
    src = b'frames '+program(f'''let a:[1]i32=[7]
        store{width}(n,42) return a[0]+load{width}(n)'''.encode())
    execute(tools,tmp_path,src,[(0,49),(end,49),(end+1,TRAP),(MASK,TRAP)],bounds_trap=True)


def test_frame_view_bounds(tools,tmp_path):
    src = b'frames '+program(b'''let a:[1]i32=[7] store8(65535,42)
        view v=[n,1] let i=0 let x=a[0] x += v[i] return x''')
    execute(tools,tmp_path,src,[(65535,49),(65536,TRAP),(MASK,TRAP)])


@pytest.mark.parametrize('src,status',[
    (program(b'let a:[16385]i32=[1] return n'),27),
    (b'import "M" "f" fn f() -> i32 '+program(b'return n'),28),
    (program(b'return n')+b' fn f() -> i32 { return 1 }',28),
])
def test_frame_reject(tools,tmp_path,src,status):
    compile_all(tools,tmp_path,b'frames '+src,status)


@pytest.mark.parametrize('prefix',[b'', b'frames '])
def test_record_arguments(tools,tmp_path,prefix):
    src = prefix+(ROOT/'examples/arguments.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,22),(1,24),(2,TRAP)])


def test_recursive_record_argument(tools,tmp_path):
    src = b'''frames struct P { x:i32, y:i32 }
        fn descend(p:P, depth:i32) -> i32 {
            let values:[2]P = [p,p]
            let result = p.x+p.y
            if depth {
                p.x = p.x+1
                result = descend(p,depth-1)+values[1].x
            }
            return result
        }
        export fn run(n:i32) -> i32 {
            let p = P { x:1,y:2 }
            return descend(p,n)+p.x
        }'''
    execute(tools,tmp_path,src,[(0,4),(3,13)])


def test_nominal_record_argument(tools,tmp_path):
    src = b'''struct A { x:i32 } struct B { x:i32 }
        fn f(a:A) -> i32 { return a.x }
        export fn run(n:i32) -> i32 { let b = B { x:n } return f(b) }'''
    compile_all(tools,tmp_path,src,24)


@pytest.mark.recovery48
@pytest.mark.parametrize('backend',['near','loader86','disk86'])
def test_rebuild_link_tools_under_dos2(tools,tmp_path,backend):
    folder,bounds,slot = tools
    out = tmp_path/'TOOL.WAS'
    r = invoke('C',(folder/'AWC.EXE').read_bytes(),folder,
               ROOT/'compiler/backend'/(backend+'.tw'),out,application=True,
               overlay=bounds,code_bytes=slot,dos=2,record_io=Counter(),timeout_us=180_000_000)
    assert r['total']<=23504 and r['status']==0
    assert out.read_bytes()==(folder/(backend+'.wasm')).read_bytes()


@pytest.mark.recovery48
def test_rebuild_overlay_units(tools,tmp_path):
    folder,bounds,slot = tools
    d = folder
    for unit in (d/'units.lst').read_text().splitlines():
        out = tmp_path/(unit+'.WAS')
        r = invoke('C',(d/'AWC.EXE').read_bytes(),d,d/(unit+'.TW'),out,
                   application=True,overlay=bounds,code_bytes=slot,dos=2,record_io=Counter())
        assert r['total']<=23504 and r['status']==0
        assert out.read_bytes()==(d/out.name).read_bytes()


def test_computed_paths(tools,tmp_path):
    src = (ROOT/'examples/paths.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,40),(1,42),(2,44),(MASK,38)])


def test_checked_read(tools,tmp_path):
    src = program(b'let a:[3]i32 = [9,0,-5] return a.len*10+a[n]+a[n]')
    execute(tools,tmp_path,src,[(0,48),(1,30),(2,20),(3,TRAP),(MASK,TRAP),(65536,TRAP)])


def test_replace(tools,tmp_path):
    src = program(b'''let a:[3]i32 = [1,2,3]
        let b:[3]i32 = a
        a = [a[2],a[1],a[0]]
        b = a
        a[n] = a[0]*5
        return 100*b[0]+10*b[2]+a[n]''')
    execute(tools,tmp_path,src,[(0,325),(2,325),(3,TRAP)])


def test_record(tools,tmp_path):
    src = b'struct P { x:i32,y:i32 } struct Box { p:P } '+program(b'''
        let a:[2]Box = [Box { p:P { x:1,y:2 } },Box { p:P { x:3,y:4 } }]
        let p = a[n].p
        let q:P = a[1].p
        a[n].p = P { x:q.y, y:p.x }
        return p.y*10+a[n].p.y''')
    execute(tools,tmp_path,src,[(0,21),(1,43),(2,TRAP)])


@pytest.mark.parametrize('name',['geometry','client'])
def test_generated_area32_units(tools,tmp_path,name):
    # Both compiler hosts emit the same core modules. The host linker
    # supplies the separate-memory transfer, tested in memory.test.js.
    compile_all(tools,tmp_path,(ROOT/f'examples/abi/{name}.tw').read_bytes())


def test_methods(tools,tmp_path):
    src = (ROOT/'examples/methods.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,2),(20,42)])
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    assert xt(stream,20,ZERO)[0]==42


def test_loop_jumps(tools,tmp_path):
    src = (ROOT/'examples/loops.tw').read_bytes()
    cases = [(0,42),(2,42),(3,44),(4,42),(8,46)]
    execute(tools,tmp_path,src,cases)
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    for n,result in cases:
        assert xt(stream,n,ZERO)[0]==result


@pytest.mark.parametrize('mode',['-O2','-Oz'])
def test_numeric_operators(tools,tmp_path,mode):
    expressions = ['n%d','div_u(n,d)','rem_u(n,d)','n<<d','n>>d','n>>>d',
                   'wrap8(n)','wrap16(n)','sign8(n)','sign16(n)',
                   'lt_u(n,d)','le_u(n,d)','gt_u(n,d)','ge_u(n,d)']
    stores = ' '.join(f'store32({4*i},{expr})' for i,expr in enumerate(expressions,1))
    src = program(f'let d=load32(0) {stores} return n/d'.encode())
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm,mode)
    stream = stream_image(tools,tmp_path,wasm)
    for n,d in [(0,1),(1,1),(-1,32),(-257,256),(257,-3),(-257,-3),
                (-2147483648,1),(-2147483648,-2147483648),(2147483647,-2147483648),
                (0x1234abcd,33),(-1,-2),(1,0),(-2147483648,-1)]:
        mem = struct.pack('<I',d & MASK)+ZERO[4:]
        expected = host(js(tmp_path/'OUT.WAS')+['--arithmetic'],n,mem)
        if not d or (n==-2147483648 and d==-1):
            assert expected[0]==TRAP
        else:
            assert expected[0]==((-1 if n*d<0 else 1)*(abs(n)//abs(d))) & MASK
        assert run64(linux,n,mem,limit=10000)==expected
        assert xt(dos,n,mem)==expected
        assert xt(stream,n,mem,dos_trap=True)==expected


@pytest.mark.parametrize('expr',[b'n/0',b'n%0',b'div_u(n,0)',b'rem_u(n,0)'])
def test_numeric_zero_traps(tools,tmp_path,expr):
    wasm = compile_all(tools,tmp_path,program(b'return '+expr))
    dos,linux = images(tools[0],wasm)
    stream = stream_image(tools,tmp_path,wasm)
    assert run64(linux,1,ZERO)==(TRAP,ZERO)
    assert xt(dos,1,ZERO)==(TRAP,ZERO)
    assert xt(stream,1,ZERO,dos_trap=True)==(TRAP,ZERO)


def test_wide_storage_and_calls(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/measure.tw').read_bytes(),[(40,42),(0,2),(1,3)])


def test_wide_condition(tools,tmp_path):
    execute(tools,tmp_path,program(b'let x:i64=n while x/2>1 {x=x-1} return i32(x)'),
            [(7,3),(2,2)])


def test_wide_division(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/ratio.tw').read_bytes(),
            [(58,42),(-58,(-38)&MASK),(2147483647,1503238554),(-2147483648,(-1503238551)&MASK)])
    (tmp_path/'rem').mkdir()
    execute(tools,tmp_path/'rem',program(b'return wrap32(-9223372036854775808i64%n)'),
            [(-1,0),(0,TRAP),(3,MASK-1)])
    (tmp_path/'overflow').mkdir()
    execute(tools,tmp_path/'overflow',program(b'return wrap32(-9223372036854775808i64/n)'),
            [(-1,TRAP),(0,TRAP),(1,0)])


def test_wide_locals(tools,tmp_path):
    values = [0,1,-1,31,32,33,63,-2147483648,2147483647]
    src = (ROOT/'examples/wide.tw').read_bytes()
    execute(tools,tmp_path,src,[(n,(n&MASK)**2>>32) for n in values])
    src = program(b"""
        let x:i64=n
        let y=x*0x100000003i64+18446744073709551615u64
        x=(x<<n)-i64(y)
        return wrap32((x>>32)^x)+(x<0)
    """)
    def expected(n):
        x = ((n<<(n&63))-(n*0x100000003-1))&((1<<64)-1)
        return (((x>>32)^x)+(x>>63))&MASK
    (tmp_path/'mixed').mkdir()
    execute(tools,tmp_path/'mixed',src,[(n,expected(n)) for n in values])
    (tmp_path/'checked').mkdir()
    execute(tools,tmp_path/'checked',program(b'return i32(i64(n)*2)'),
            [(-1,MASK-1),(2147483647,TRAP)])


def test_packed_storage(tools,tmp_path):
    src = (ROOT/'examples/packed.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,42),(1,42),(2,TRAP),(-1,TRAP)])
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    result,mem = xt(stream,1,ZERO,dos_trap=True)
    assert result==42
    assert mem[:14]==bytes(7)+bytes([1,254,254,44,1,1,99])


def test_packed_page_crossing(tools,tmp_path):
    src = b"""struct Record { pad:[65535]u8, x:i16, sentinel:u8 }
        export fn run(n:i32)->i32 {
            let r:Record = Record {pad:[],x:-1,sentinel:7}
            r.x=n
            return r.x+r.sentinel
        }"""
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    for n in [-257,32767,32768]:
        expected = host(js(tmp_path/'OUT.WAS')+['--unreachable'],n,ZERO)
        assert expected[0]==(TRAP if n==32768 else (n+7)&MASK)
        assert expected[1][65535:65538]==struct.pack('<hB',-1 if n==32768 else n,7)
        assert run64(linux,n,ZERO,limit=5000000)==expected
        assert xt(dos,n,ZERO)==expected


def test_typed_integers(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/integers.tw').read_bytes(),
            [(0,0),(0x2aff0000,42),(0x80000000,128),(-1,255)])


@pytest.mark.parametrize('mode',[b'',b'frames auto ',b'frames area32 '])
def test_typed_narrowing(tools,tmp_path,mode):
    src = mode+b"""fn scale(x:i8,d:u8=2)->i16{return x*d}
        fn halve(n:u32)->u32{return n/2}
        export fn run(n:i32)->i32 {
            let x=scale(n)
            let y:u16=wrap16(x)
            let z=halve(y)
            return i32(z)+i8(n)
        }"""
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    stream = stream_image(tools,tmp_path,wasm)
    for n,result in [(0,0),(127,254),(-128,32512),(128,TRAP),(-129,TRAP)]:
        expected = host(js(tmp_path/'OUT.WAS')+['--unreachable'],n,ZERO)
        assert expected[0]==result
        assert run64(linux,n,ZERO,limit=10000)==expected
        assert xt(dos,n,ZERO)==expected
        assert xt(stream,n,ZERO,dos_trap=True)==expected


def test_aggregate_constants_and_defaults(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/initializers.tw').read_bytes(),
            [(0,35),(7,42),(-1,34)])


def test_wide_defaults(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/wide-defaults.tw').read_bytes(),
            [(0,6),(2,8),(-1,5)])


def test_inferred_integer_constants(tools,tmp_path):
    src = b"""frames auto
        const All = u64(-1)
        const High = (All / 3) >> 32
        const Width = u32(High & 7)
        const Bias = i64(u32(0xffffffff)) + 2
        fn pick(x:i64=Bias, y:i32=i32(Width))->i32 {
            return wrap32(x >> 32) + y
        }
        export fn run(n:i32)->i32 {
            let a:[Width]i32=[]
            a[0]=pick()
            return a[0]+n
        }"""
    execute(tools,tmp_path,src,[(0,6),(-1,5),(36,42)])


def test_numeric_defaults(tools,tmp_path):
    execute(tools,tmp_path,(ROOT/'examples/numbers.tw').read_bytes(),
            [(0,0),(0x002a0000,42),(-1,255)])


def test_constant_expressions(tools,tmp_path):
    src = (ROOT/'examples/constants.tw').read_bytes()
    execute(tools,tmp_path,src,[(-1,0xffffffff),(0,42),(1,43)])
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    for n,result in [(-1,0xffffffff),(0,42)]:
        assert xt(stream,n,ZERO)[0]==result


def test_named_arguments(tools,tmp_path):
    src = (ROOT/'examples/named.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,2),(20,42)])
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    assert xt(stream,20,ZERO)[0]==42


def test_destructure_results(tools,tmp_path):
    src = (ROOT/'examples/results.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,2),(20,42)])
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    assert xt(stream,20,ZERO)[0]==42


def test_auto_private_calls(tools,tmp_path):
    src = (ROOT/'examples/abi/auto.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,8),(11,41),(20,68)])
    stream = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    assert xt(stream,20,ZERO)[0]==68


def test_auto_scene(tools,tmp_path):
    src = (ROOT/'examples/abi/mixed.tw').read_bytes()
    auto = src.replace(b'fn direct32 ',b'fn ').replace(b'fn area32 ',b'fn ')
    binary = compile_all(tools,tmp_path,auto.replace(b'frames',b'frames auto'))
    manual = tmp_path/'manual'
    manual.mkdir()
    assert binary==compile_all(tools,manual,src)


def test_mixed_private_calls(tools,tmp_path):
    src = (ROOT/'examples/abi/mixed.tw').read_bytes()
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    stream = stream_image(tools,tmp_path,wasm)
    for n,answer in [(5,2442),(0,1942)]:
        expected = host(js(tmp_path/'OUT.WAS'),n,ZERO)
        assert expected[0]==answer
        assert xt(dos,n,ZERO)==xt(stream,n,ZERO)==expected
        assert run64(linux,n,ZERO,limit=1000000)==expected


@pytest.mark.parametrize('mode',[b'frames',b'frames area32'])
def test_mixed_private_recursion(tools,tmp_path,mode):
    src = mode+b'''
        fn direct32 count(n:i32)->i32 {
            let x=0
            if n { x=1+count(n-1) }
            return x
        }
        fn area32 add(p:[2]i32,n:i32)->i32 {
            let x=0
            if n { x=add(p,n-1) }
            return x+count(p[0])+p[1]
        }
        export fn run(n:i32)->i32 {
            return count(2)+add([count(3),count(7)],n)
        }'''
    execute(tools,tmp_path,src,[(0,12),(3,42)])


def test_generated_area32_scene(tools,tmp_path):
    src = (ROOT/'examples/abi/scene.tw').read_bytes()
    short = tmp_path/'short'
    short.mkdir()
    compile_all(tools,short,src.replace(b'26420',b'26416'),27)
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    expected = host(js(tmp_path/'OUT.WAS'),5,ZERO)
    result,mem = expected
    assert result==2442
    # 13,200 original bytes, local v, staged output, then private inputs.
    assert struct.unpack_from('<2I',mem,452)==(19,23)
    assert struct.unpack_from('<4I',mem,13200)==(24,23,24,23)
    assert struct.unpack_from('<2I',mem,13216+452)==(24,23)
    assert struct.unpack_from('<I',mem,26416)==(5,)
    assert xt(dos,5,ZERO)==expected
    assert run64(linux,5,ZERO,limit=1000000)==expected


def test_area32_nested(tools,tmp_path):
    src = (ROOT/'examples/arguments.tw').read_bytes()
    execute(tools,tmp_path,b'frames area32\n'+src,[(1,24),(2,TRAP)])
    streamed = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    assert xt(streamed,1,ZERO)[0]==24
    src = (ROOT/'examples/returns.tw').read_bytes()
    nested = tmp_path/'nested'
    nested.mkdir()
    execute(tools,nested,src.replace(b'frames',b'frames area32'),[(20,42),(0,2)])


def test_area32_recursion(tools,tmp_path):
    src = b'''frames 24 area32
        fn depth(n:i32)->i32 {
            let d=0
            if n { d=depth(n-1) }
            return d+1
        }
        export fn run(n:i32)->i32 { return depth(n) }'''
    execute(tools,tmp_path,src,[(0,1),(2,3),(3,TRAP)])


def test_area32_component_core(tools,tmp_path):
    # Use the component adapter's exact memory layout without a component host.
    shift = (ROOT/'examples/abi/shift.tw').read_bytes().replace(b'export fn',b'fn')
    src = shift+b'\n'+program(b'''
        store32(8,19) store32(12,23) store32(16,n)
        let status = shift(0,8)
        return status+100*load32(0)+load32(4)''')
    execute(tools,tmp_path,src,[(5,2423),(-20,(-77)&0xffffffff)])


def test_area32_physical_call(tools,tmp_path):
    # Exercise just the physical call within one memory. The caller owns
    # this disposable argument copy. The two coordinates straddle 64 KiB.
    probe = (ROOT/'examples/abi/probe.tw').read_bytes().replace(b'export fn',b'fn')
    src = probe+b'\n'+program(b'''
        store32(65532,19) store32(65536,23) store32(78280,n)
        let status = probe(16,65080)
        return status+100*load32(16)+load32(20)+load32(65532)''')
    execute(tools,tmp_path,src,[(5,2423),(0,1923)])


@pytest.mark.parametrize('frames',[False,True])
def test_aggregate_returns(tools,tmp_path,frames):
    src = (ROOT/'examples/returns.tw').read_bytes()
    if not frames:
        src = src.split(b'\n',1)[1]
    execute(tools,tmp_path,src,[(20,42),(0,2)])
    streamed = stream_image(tools,tmp_path,(tmp_path/'OUT.WAS').read_bytes())
    assert xt(streamed,20,ZERO)[0]==42


def test_recursive_array_return(tools,tmp_path):
    src = b'''frames 32
        fn descend(n:i32)->[2]i32 {
            let a:[2]i32=[1,2]
            if n { a=descend(n-1) a[0]=a[0]+1 }
            return a
        }
        export fn run(n:i32)->i32 {
            let x=descend(n)
            return x[0]+x[1]
        }'''
    execute(tools,tmp_path,src,[(0,3),(2,5),(3,TRAP)])


def test_wide_array_return(tools,tmp_path):
    # Caller and callee each own 64 KiB. Returning the callee's own
    # completed array needs no third copy or signature expansion.
    src = b'''frames 131072
        fn make(n:i32)->[16384]i32 {
            let a:[16384]i32=[]
            a[16383]=n
            return a
        }
        export fn run(n:i32)->i32 { let b=make(n) return b[16383] }'''
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    expected = host(js(tmp_path/'OUT.WAS'),42,ZERO)
    assert expected[0]==42
    assert xt(dos,42,ZERO)==expected
    assert run64(linux,42,ZERO,limit=3000000)==expected


@pytest.mark.parametrize('mode',[b'frames',b'frames area32'])
def test_return_trap_preserves_destination(tools,tmp_path,mode):
    src = mode+b'''
        fn make(n:i32)->[2]i32 {
            let a:[1]i32=[7]
            return [42,a[n]]
        }
        export fn run(n:i32)->i32 {
            let dst:[2]i32=[1,2]
            dst=make(n)
            return dst[0]+dst[1]
        }'''
    execute(tools,tmp_path,src,[(0,49),(1,TRAP)])
    _,mem = host(js(tmp_path/'OUT.WAS')+['--unreachable'],1,ZERO)
    assert struct.unpack_from('<2I',mem)==(1,2)


@pytest.mark.parametrize('decl,status',[
    (b'fn f()->P { return Q { x:0 } }',24),
    (b'fn f()->P { return P { x:0 } } fn g()->i32 { return f() }',24),
    (b'fn f()->P { return P { x:0 } } fn g()->Q { return f() }',24),
    (b'fn f()->[2]i32 { return [] } fn g()->[1][2]i32 { return f() }',24),
    (b'export fn f()->P { return P { x:0 } }',30),
    (b'import "M" "f" fn f()->[1]i32',30),
])
def test_reject_aggregate_results(tools,tmp_path,decl,status):
    compile_all(tools,tmp_path,b'struct P { x:i32 } struct Q { x:i32 } '+
                decl+b' '+program(b'return n'),status)


def test_polygons(tools,tmp_path):
    src = (ROOT/'examples/polygons.tw').read_bytes()
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    streamed = stream_image(tools,tmp_path,wasm)
    for n,result in [(7,47),(0,42),(16,TRAP)]:
        expected = host(js(tmp_path/'OUT.WAS')+['--unreachable'],n,ZERO)
        assert expected[0]==result
        assert xt(dos,n,ZERO)==xt(streamed,n,ZERO,dos_trap=True)==expected
        assert run64(linux,n,ZERO,limit=500000)==expected


@pytest.mark.parametrize('prefix',[b'',b'frames '])
def test_nested_aggregate_copy(tools,tmp_path,prefix):
    src = prefix+b'''struct Tile { tag:i32, rows:[2][2]i32, tail:i32 }
        fn edit(t:Tile) -> i32 {
            t.rows[0] = [t.rows[0][1],t.rows[0][0]]
            return t.rows[0][0]
        }
        export fn run(n:i32) -> i32 {
            let a = Tile { tag:1, rows:[[1,2],[3,4]], tail:5 }
            let b = a
            b.rows = [b.rows[1],b.rows[0]]
            let row = b.rows[n]
            b.rows[n] = b.rows[0]
            b.rows[n][n] = 77
            return 100*edit(a)+10*a.rows[0][0]+row[0]+b.tag+b.tail+b.rows[n][n]
        }'''
    execute(tools,tmp_path,src,[(0,296),(1,294),(2,TRAP),(MASK,TRAP)])


def test_array_parameters(tools,tmp_path):
    src = b'''frames struct Grid { rows:[2][2]i32 }
        fn edit(a:[2]i32) -> i32 { a[0]=7 return a[0]+a[1] }
        fn pick(g:Grid,n:i32) -> i32 {
            return edit(g.rows[n])+g.rows[n][0]+edit([5,n])+edit([])
        }
        export fn run(n:i32) -> i32 {
            return pick(Grid { rows:[[1,2],[3,4]] },n)
        }'''
    execute(tools,tmp_path,src,[(0,24),(1,29),(2,TRAP)])


def test_nested_iteration(tools,tmp_path):
    src = program(b'''let a:[2][3]i32=[[1,2,3],[]]
        let total=0
        for row in a { for x in row { total=total+x } }
        a[1]=a[0]
        a[0]=[]
        return total+a[n].len+a[n][2]''')
    execute(tools,tmp_path,src,[(0,9),(1,12),(2,TRAP)])


@pytest.mark.parametrize('body,status',[
    (b'let a:[2][3]i32=[] return a[0][3]',25),
    (b'let a:[2][3]i32=[] let b:[3][2]i32=a return n',24),
    (b'const a:[2][3]i32=[] a[n][1]=9 return n',12),
    (b'let a:[2][0]i32=[] return n',25),
    (b'let a:[65536][65536]i32=[] return n',27),
])
def test_nested_rejections(tools,tmp_path,body,status):
    compile_all(tools,tmp_path,program(body),status)


def test_nested_loops(tools,tmp_path):
    src = program(b'''let a:[2]i32 = [1,2] let b:[1]i32 = [3]
        let total = 0
        for x in a { for y in b { total = total*10+x+y } }
        for x in b { total = total*10+x }
        return total''')
    execute(tools,tmp_path,src,[(0,453)])


def test_array_identity(tools,tmp_path):
    # The complete descriptor exceeds one byte. Declaration, inferred
    # copy and assignment must agree even after a slot is reused.
    src = b'struct P { x:i32 } '+program(b'''
        let a:[9]P = [''' + b'P { x:n },'*8 + b'''P { x:5 }]
        if n { let tmp:[1]i32 = [n] }
        let b = a
        let c:[9]P = b
        b[8].x = 7
        a = b
        b[8].x = 1
        return 100*c[8].x+10*a[8].x+b[8].x+c.len''')
    execute(tools,tmp_path,src,[(0,580),(1,580)])


def test_nested_layout(tools,tmp_path):
    # Four bytes of prefix, then two 16-byte records. The second pair
    # starts at byte 24. A whole-pair store must leave both neighbors intact.
    src = b'struct Pair { x:i32,y:i32 } struct Item { tag:i32,p:Pair,tail:i32 } '+program(b'''
        let prefix:[1]i32=[91]
        let a:[2]Item=[
            Item { tag:1,p:Pair { x:2,y:3 },tail:4 },
            Item { tag:5,p:Pair { x:6,y:7 },tail:8 }]
        let local = a[n]
        a[n].p = Pair { x:local.p.y,y:local.p.x }
        return a[n].p.x*10+a[n].p.y''')
    execute(tools,tmp_path,src,[(0,32),(1,76),(2,TRAP)])
    _,memory = host(js(tmp_path/'OUT.WAS'),1,ZERO)
    assert struct.unpack_from('<9I',memory)==(91,1,2,3,4,5,7,6,8)


@pytest.mark.parametrize('overflow',[False,True])
def test_frame_end(tools,tmp_path,overflow):
    # Static allocation includes the skipped copies. Each uses 1024 bytes.
    body = (b'let a:[256]i32=['+b'1,'*255+b'2] '+b'if n { let b=a } '*126+
            b'let last=a last[255]=77 ')
    if overflow:
        compile_all(tools,tmp_path,program(body+b'let extra:[1]i32=[1] return n'),27)
    else:
        execute(tools,tmp_path,program(body+b'return last[255]'),[(0,77)])
        _,memory = host(js(tmp_path/'OUT.WAS'),0,ZERO)
        assert struct.unpack_from('<I',memory,len(memory)-4)==(77,)


def test_oversized_record_array(tools,tmp_path):
    src = b'struct Pair { x:i32,y:i32 } '+program(b'let a:[32768]Pair=[] return n')
    compile_all(tools,tmp_path,src,27)


@pytest.mark.parametrize('body',[
    b'let a:[1]P=[P { x:n }] let b:[1]Q=a',
    b'let a:[1]P=[P { x:n }] let b:[1]Q=[Q { x:n }] a=b',
    b'let a:[1]P=[P { x:n }] let b:[1]i32=a',
    b'let a:[1]i32=[n] let b:[9]i32=a',
    b'let a:[1]i32=[n] let b:[2049]i32=a',
    b'let a:[1]i32=[n] let b:[2]i32=[1,2] a=b',
])
def test_distinct_array_types(tools,tmp_path,body):
    src = b'struct P { x:i32 } struct Q { x:i32 } '+program(body+b' return n')
    compile_all(tools,tmp_path,src,24)


def test_stream_import_names(tools,tmp_path):
    # Five long pairs force multiple prefix writes.
    imports = b''.join(b'import "'+bytes([65+i])*127+b'" "'+b'f'*127+
                       b'" fn f%d(x:i32) -> i32\n'%i for i in range(5))
    compile_all(tools,tmp_path,imports+program(b'return f4(n)'))


@pytest.mark.parametrize('body,status',[
    (b'let a:[0]i32 = [] return n',25),
    (b'let a:[2]i32 = [1,2] return a[2]',25),
    (b'let a:[2]i32 = [1,2] a[-1] = 2 return n',25),
    (b'let a:[2]i32 = [1] return n',2),
    (b'let a:[2]i32 = [1,2,3] return n',2),
    (b'let a:[2]i32 = [1,2] let b:[3]i32 = a return n',24),
    (b'let a:[2]i32 = [1,2] for x in a { x = n } return n',12),
    (b'let a:[2]i32 = [1,2] for x in a { } return x',3),
    (b'let a:[2]i32 = [1,2] a.len = 0 return n',24),
    (b'let a:[2]i32 = [1,2] return a[a]',24),
],ids=['empty','past','negative','short','long','mismatch','readonly','scope','length','type'])
def test_array_reject(tools,tmp_path,body,status):
    compile_all(tools,tmp_path,program(body),status)


def wide_source(count):
    definitions = ''.join(f'fn f{i}() -> i32 {{ return {i} }}\n' for i in range(count-1))
    return (definitions+f'export fn run(n:i32) -> i32 {{ return f{count-2}()+n }}').encode()


def test_points(tools,tmp_path):
    execute(tools,tmp_path,ARRAY,[(0,129),(1,127),(3,125),(4,TRAP),(MASK,TRAP)])


@pytest.mark.parametrize('count',[49,253,254])
def test_function_table(tools,tmp_path,count):
    execute(tools,tmp_path,wide_source(count),[(1,count-1)])


def stream_image(tools,tmp_path,wasm):
    folder = tools[0]
    src = tmp_path/'GUEST.WAS'
    src.write_bytes(wasm)
    dest = tmp_path/'GUEST.BIN'
    exe = (folder/'TWE.EXE').read_bytes()
    r = invoke('E',exe,folder,src,dest,code_bytes=16*struct.unpack_from('<H',exe,10)[0]-2288-1024,
               short=True,dos=2,record_io=Counter())
    assert r['total']<=23504 and r['status']==0
    return dest.read_bytes()


def scale_source(functions,types,locals_count,params,depth):
    name = 'x'*1000
    fields = ''.join(f'struct P{i} {{ x:i32 }} ' for i in range(types))
    helpers = ''.join(f'fn f{i}()->i32{{return {i}}} ' for i in range(functions))
    signature = ','.join(f'a{i}:i32' for i in range(params))
    actual = ','.join(map(str,range(params)))
    locals_ = ''.join(f'let b{i}=n ' for i in range(locals_count))
    code = (fields+helpers+f'fn test({signature})->i32{{return a0+a{params-1}}} '+
            'export fn run(n:i32)->i32{ '+locals_+
            f'let {name}=P{types-1} {{ x:b{locals_count-1} }} '+
            'if n {'*depth+'n=n+1'+'}'*depth+'return '+'('*depth+name+'.x'+')'*depth+
            f'+f{functions-1}()+test({actual})+n }}')
    return code.encode()


def test_workstation_scale(tools,tmp_path):
    src = tmp_path/'scale.tw'
    src.write_bytes(scale_source(10000,1000,256,100,100))
    wasm = tmp_path/'scale.wasm'
    image = tmp_path/'scale.bin'
    subprocess.run(['node',ROOT/'tw.js','compile',src,'-o',wasm],check=True)
    subprocess.run(['node',ROOT/'tw.js','emit','x86_64',wasm,'-o',image],check=True)
    assert host(js(wasm),1,ZERO)==(10101,ZERO)
    assert run64(image.read_bytes(),1,ZERO,limit=100000)==(10101,ZERO)
    if os.environ.get('TURBOWAT_FULL_DOS'):
        folder,bounds,slot = tools
        output = tmp_path/'scale-dos.wasm'
        io = Counter()
        r = invoke('C',(folder/'AWC.EXE').read_bytes(),folder,src,output,application=True,
                   overlay=bounds,code_bytes=slot,dos=2,record_io=io,timeout_us=900_000_000)
        assert r['total']<=23504 and r['status']==0
        assert output.read_bytes()==wasm.read_bytes()
        print(r['total'],r['scratch'],io)


@pytest.mark.parametrize('dos',[2,6])
def test_record_exhaustion_cleanup(tools,tmp_path,dos):
    folder,bounds,slot = tools
    src = tmp_path/'disk.tw'
    src.write_bytes(wide_source(16))
    r = invoke('C',(folder/'AWC.EXE').read_bytes(),folder,src,tmp_path/'disk.wasm',
               application=True,overlay=bounds,code_bytes=slot,dos=dos,record_io=Counter(),
               disk_limit=100)
    assert r['status']==255
    assert not (folder/'TW18.$$$').exists()
    assert not (folder/'TW18').exists()


def test_dos_scale(tools,tmp_path):
    src = scale_source(260,36,130,100,40)
    wasm = compile_all(tools,tmp_path,src)
    expected = (361,ZERO)
    assert host(js(tmp_path/'OUT.WAS'),1,ZERO)==expected
    dos,linux = images(tools[0],wasm)
    assert run64(linux,1,ZERO,limit=100000)==expected
    assert xt(dos,1,ZERO)==expected
    assert xt(stream_image(tools,tmp_path,wasm),1,ZERO)==expected


def test_large_names(tools,tmp_path):
    long = b'x'*1000
    src = (b'import "'+long+b'" "'+long+b'" fn '+long+b'(n:i32)->i32 '+
           b'export fn '+long+b'Y(n:i32)->i32 {return '+long+b'(n)}')
    wasm = compile_all(tools,tmp_path,src)
    assert wasm.count(long)==3


def test_fixed_link(tools,tmp_path):
    from math import isqrt
    client = tmp_path/'mean.tw'
    client.write_text("""
        struct Acc64 { lo:i32, hi:i32 }
        import "FIXED" "accAddHi" fn high(a:Acc64,x:i32)->i32
        import "FIXED" "accDiv" fn mean(a:Acc64,n:i32)->i32
        import "FIXED" "isqrt32" fn root(n:i32)->i32
        export fn run(n:i32)->i32 {
            let a=Acc64 {lo:n,hi:n>>31}
            a.hi=high(a,n)
            a.lo=a.lo+n
            return mean(a,2)+root(n)
        }
    """, encoding='ascii')
    for name,source in [('FIXED','src/libwat/fixed.tw'),('MAIN','examples/fixed.tw'),('MEAN',client)]:
        subprocess.run(['node',ROOT/'tw.js','compile',ROOT/source,'-o',tmp_path/(name+'.WAS'),
                        '--unit',name],check=True)
    def linked(name):
        return subprocess.check_output(['node',ROOT/'tools/link.js',tools[0]/'near.wasm','17','--typed'],
                                       cwd=tmp_path,input=b'FIXED\r\n'+name+b'\r\n')
    image = linked(b'MAIN')
    mean = linked(b'MEAN')
    for n in (84,-3,-2147483648,2147483647):
        assert xt(image,n,ZERO)==((n//2)&MASK,ZERO)
        assert xt(mean,n,ZERO)==((n+isqrt(n&MASK))&MASK,ZERO)


def test_typed_near_link(tools,tmp_path):
    def build_unit(name,src):
        path = tmp_path/(name+'.tw')
        path.write_text(src,encoding='ascii')
        subprocess.run(['node',ROOT/'tw.js','compile',path,'-o',tmp_path/(name+'.WAS'),
                        '--unit',name],check=True)

    def link_units():
        return subprocess.run(['node',ROOT/'tools/link.js',tools[0]/'near.wasm','17','--typed'],
                              cwd=tmp_path,input=b'LIB\r\nMAIN\r\n',capture_output=True)

    decl = 'struct Pair { x:i32,y:i32 } '
    build_unit('LIB',decl+'export fn sum(a:Pair)->i32 { return a.x+a.y }')
    caller = decl+'import "LIB" "sum" fn plus(p:Pair)->i32 '+\
             'export fn run(n:i32)->i32 { return plus(Pair { x:n,y:2 }) }'
    build_unit('MAIN',caller)
    good = link_units()
    assert good.returncode==0,good.stderr
    assert xt(good.stdout,40,ZERO)==(42,ZERO)
    original = (tmp_path/'MAIN.WAS').read_bytes()
    build_unit('MAIN',caller.replace('Pair','Other'))
    assert (tmp_path/'MAIN.WAS').read_bytes()==original
    bad = link_units()
    assert bad.returncode and not bad.stdout
    assert b'MAIN -> LIB.sum argument 1: expected Other, got Pair' in bad.stderr
    build_unit('LIB','frames area32 '+decl+'export area32 fn sum(a:Pair)->i32 { return a.x+a.y }')
    build_unit('MAIN','frames area32 '+caller)
    area = link_units()
    assert area.returncode==0,area.stderr
    lib = bytearray(ZERO)
    value,main = xt(area.stdout,40,ZERO,unit_memories=[(0x50000,0x90000,lib)])
    assert value==42
    assert main[:12]==lib[:12]==struct.pack('<III',42,40,2)


def area_image(tools,tmp_path,sources):
    for name,text in sources.items():
        path = tmp_path/(name+'.tw')
        path.write_text(text,encoding='ascii')
        subprocess.run(['node',ROOT/'tw.js','compile',path,'-o',tmp_path/(name+'.WAS'),
                        '--unit',name],check=True)
    return subprocess.run(['node',ROOT/'tools/link.js',tools[0]/'near.wasm','1','--typed'],
                          cwd=tmp_path,input=''.join(name+'\n' for name in sources).encode(),
                          env=dict(os.environ,AS='missing-as',LD='missing-ld'),capture_output=True)


def compare_area(tools,tmp_path,sources,cases):
    image = area_image(tools,tmp_path,sources)
    assert image.returncode==0,image.stderr
    reference = subprocess.check_output(['node',ROOT/'tools/link.js',tools[0]/'near.wasm',
                                         '1','--typed','--gnu-reference'],cwd=tmp_path,
                                        input=''.join(name+'\n' for name in sources).encode())
    assert image.stdout==reference
    def native(*options):
        return subprocess.check_output(['node',ROOT/'tools/link.js',tools[0]/'x86_64.wasm',
                                        '--x86-64',*options], cwd=tmp_path,
                                       input=''.join(name+'\n' for name in sources).encode())
    image64,gnu = native(),native('--gnu-reference')
    for n,expected in cases:
        # Independently instantiate the original Wasm graph. Compare both
        # page pairs in full, including live frame bytes after a trap.
        ref = subprocess.check_output(['node','-e',"""
            const fs = require('fs'), units = {};
            const [linker,n,...names] = process.argv.slice(1);
            for (const name of names) {
                const file = name+'.WAS';
                units[name] = {wasm:fs.readFileSync(file),
                    interface:JSON.parse(fs.readFileSync(file+'.twi'))};
            }
            const g = require(linker).link(units);
            let v;
            try { v=g.MAIN.run(+n)>>>0; }
            catch(e) { if (!(e instanceof WebAssembly.RuntimeError)) throw e; v=2**32; }
            const header = Buffer.alloc(8);
            header.writeBigUInt64LE(BigInt(v));
            fs.writeFileSync(1,Buffer.concat([header,...names.map(k=>Buffer.from(g[k].memory.buffer))]));
        """,ROOT/'compiler/link.js',str(n),*sources],cwd=tmp_path)
        pages = [(0x50000,0x90000),(0x80000,0x30000)]
        stores = [(lo,hi,bytearray(ZERO)) for lo,hi in pages[:len(sources)-1]]
        result,main = xt(image.stdout,n,ZERO,unit_memories=stores)
        assert result==expected==int.from_bytes(ref[:8],'little')
        assert b''.join(bytes(store) for _,_,store in stores)+main==ref[8:]
        stride = len(ZERO)+8
        size = stride*len(sources)
        value,memory = run64(image64,n,bytes((size+4095)&~4095),limit=80000000)
        assert value==expected
        assert run64(gnu,n,bytes((size+4095)&~4095),limit=80000000)==(value,memory)
        assert b''.join(memory[i+8:i+stride] for i in range(0,size,stride))==ref[8:]


def test_area_integer_interfaces(tools,tmp_path):
    abi = ROOT/'examples/abi'
    sources = {'DATA':(abi/'readings.tw').read_text(),'MAIN':(abi/'scaled.tw').read_text()}
    compare_area(tools,tmp_path,sources,[(40,42),(-3,MASK)])
    sources['DATA'] = sources['DATA'].replace('step:u64','step:i64')
    result = area_image(tools,tmp_path,sources)
    assert result.returncode and not result.stdout
    assert b'expected u64, got i64' in result.stderr


def test_area_division(tools,tmp_path):
    sources = {'DATA':'frames area32 export area32 fn ratio(a:i64,b:i64)->i64{return 2+a/b}',
               'MAIN':'frames area32 import "DATA" "ratio" fn ratio(a:i64,b:i64)->i64 '
                      'export fn run(n:i32)->i32{return i32(ratio(i64(n)*7,10))}'}
    compare_area(tools,tmp_path,sources,[(58,42),(-58,(-38)&MASK)])


def test_native_area_logical_names(tools,tmp_path):
    name = 'LongUnitName'
    for unit,stem,src in [
        (name,'LIB','export fn bump(n:i32)->i32 { return n+2 }'),
        ('MainProgram','MainProgram','import "LongUnitName" "bump" fn bump(n:i32)->i32 '+
         'export fn run(n:i32)->i32 { return bump(n) }')
    ]:
        path = tmp_path/(stem+'.tw')
        path.write_text(src,encoding='ascii')
        subprocess.run(['node',ROOT/'tw.js','compile',path,'-o',tmp_path/(stem+'.WAS'),
                        '--unit',unit],check=True)
    def link(plan):
        return subprocess.run(['node',ROOT/'tools/link.js',tools[0]/'x86_64.wasm','--x86-64'],
                              cwd=tmp_path,input=plan,capture_output=True)
    good = link(b'LongUnitName=LIB\r\nMainProgram\r\n')
    assert good.returncode==0,good.stderr
    quoted = link(b'"LongUnitName"=LIB\nMainProgram\n')
    assert quoted.returncode==0 and quoted.stdout==good.stdout
    assert run64(good.stdout,40,bytes(2*len(ZERO)+4096),limit=10000)[0]==42
    for bad in [b'../LIB',b'LongUnitName=../LIB',b'LongUnitName=LIB=EXTRA',b'LongUnitName=']:
        result = link(bad+b'\nMainProgram\n')
        assert result.returncode and not result.stdout and b'Invalid typed unit plan' in result.stderr


def test_native_area_fixed_memory(tools,tmp_path):
    compare_area(tools,tmp_path,{'LIB':"""
        frames area32
        export area32 fn pages(n:i32)->i32 { return memgrow(n)+memsize()*20 }
    """,'MAIN':"""
        frames area32
        import "LIB" "pages" fn pages(n:i32)->i32
        export fn run(n:i32)->i32 { return pages(n) }
    """},[(0,42),(1,39)])


def test_native_area_growth(tools,tmp_path):
    sources = {'LIB':"""
        memory 1 3 frames 32 area32
        export area32 fn grow(n:i32)->i32 {
            let old=memgrow(n)
            return old*10+memsize()
        }
    """,'MAIN':"""
        memory 1 2 frames 32 area32
        import "LIB" "grow" fn grow(n:i32)->i32
        export fn run(n:i32)->i32 {
            let old=memgrow(1)
            return grow(n)*10+memsize()
        }
    """}
    near = area_image(tools,tmp_path,sources)
    assert near.returncode and not near.stdout and b'two fixed pages' in near.stderr
    code = subprocess.check_output(['node',ROOT/'tools/link.js',tools[0]/'x86_64.wasm','--x86-64'],
                                   cwd=tmp_path,input=b'LIB\nMAIN\n')
    memory = bytes(5*65536+4096)
    for expected in (122,232,TRAP):
        value,memory = run64(code,1,memory,limit=10000)
        assert value==expected
        if expected==232:
            # A forged persisted growth count must trap before entry.
            memory = memory[:4]+struct.pack('<I',3)+memory[8:]


def test_native_area_mismatch(tools,tmp_path):
    sources = {'LIB':'frames area32 export area32 fn f()->(i32,i32) { return 1,2 }',
               'MAIN':'frames area32 import "LIB" "f" fn f()->(i32,[1]i32) '+
                      'export fn run(n:i32)->i32 { let x,y=f() return x+y[0] }'}
    near = area_image(tools,tmp_path,sources)
    systemv = subprocess.run(['node',ROOT/'tools/link.js',tools[0]/'x86_64.wasm','--x86-64'],
                             cwd=tmp_path,input=b'LIB\nMAIN\n',capture_output=True)
    for proc in [near,systemv]:
        assert proc.returncode and not proc.stdout and b'MAIN -> LIB.f result 2' in proc.stderr


def test_native_area_split_output(tools,tmp_path):
    path = ROOT/'examples/abi'
    compare_area(tools,tmp_path,{'PARTS':(path/'parts.tw').read_text(),
        'MAIN':(path/'combine.tw').read_text()},[(40,42)])


def test_native_area_failure_status(tools,tmp_path):
    sources = {'LIB':'frames area32 export area32 fn value()->i32 { return 42 }',
               'MAIN':'frames area32 import "LIB" "value" fn value()->i32 '+
                      'export fn run(n:i32)->i32 { return value() }'}
    assert area_image(tools,tmp_path,sources).returncode==0
    # An independent provider may return a nonzero status after writing
    # its staging area. Keep the verified core signature unchanged.
    file = tmp_path/'LIB.WAS'
    wasm = file.read_bytes()
    assert wasm.endswith(bytes([65,0,11]))
    wasm = wasm[:-2]+bytes([1,11])
    file.write_bytes(wasm)
    sidecar = tmp_path/'LIB.WAS.twi'
    meta = json.loads(sidecar.read_text())
    meta['wasmSHA256'] = sha256(wasm).hexdigest()
    sidecar.write_text(json.dumps(meta))
    def link(tool,option):
        return subprocess.check_output(['node',ROOT/'tools/link.js',tools[0]/tool,option],
                                       cwd=tmp_path,input=b'LIB\nMAIN\n')
    lib = bytearray(ZERO)
    status,main = xt(link('near.wasm','17'),0,ZERO,unit_memories=[(0x50000,0x90000,lib)])
    assert status==TRAP and main==ZERO and lib[0]==42
    status,mem = run64(link('x86_64.wasm','--x86-64'),0,bytes(2*len(ZERO)+4096),limit=10000)
    assert status==TRAP and mem[8]==42 and mem[len(ZERO)+16:]==bytes(len(mem)-len(ZERO)-16)


def test_native_area_scene(tools,tmp_path):
    path = ROOT/'examples/abi'
    compare_area(tools,tmp_path,{'GEOMETRY':(path/'geometry.tw').read_text(),
        'MAIN':(path/'client.tw').read_text().replace('"geometry"','"GEOMETRY"')},[(5,2442)])


def test_native_area_callbacks(tools,tmp_path):
    compare_area(tools,tmp_path,{'LIB':"""
        frames 32 area32
        import "MAIN" "again" fn again(n:i32)->i32
        export area32 fn bounce(n:i32)->i32 { return again(n)+1 }
    """,'MAIN':"""
        frames 32 area32
        import "LIB" "bounce" fn bounce(n:i32)->i32
        export area32 fn again(n:i32)->i32 {
            let x=n
            if n { x=bounce(n-1) }
            return x+1
        }
        export fn run(n:i32)->i32 {
            let live:[2]i32=[40,n]
            let v=bounce(n)
            return live[0]+v
        }
    """},[(0,42),(1,TRAP)])


def test_native_area_empty_multiple_and_trap(tools,tmp_path):
    compare_area(tools,tmp_path,{'LIB':"""
        frames 32 area32
        export area32 fn start()->(i32,[2]i32) { return 40,[1,2] }
        export area32 fn pick(n:i32)->i32 {
            let a:[2]i32=[1,2]
            return a[n]
        }
    """,'MAIN':"""
        frames area32
        import "LIB" "start" fn start()->(i32,[2]i32)
        import "LIB" "pick" fn pick(n:i32)->i32
        export fn run(n:i32)->i32 {
            let x,a=start()
            return x+pick(n)
        }
    """},[(1,42),(2,TRAP)])


def test_native_area_page_boundary(tools,tmp_path):
    compare_area(tools,tmp_path,{'LIB':"""
        frames 131072 area32
        export area32 fn last(a:[16383]i32,k:i32)->i32 { return a[16382]+k }
    """,'MAIN':"""
        frames 131072 area32
        import "LIB" "last" fn last(a:[16383]i32,k:i32)->i32
        export fn run(n:i32)->i32 {
            let a:[16383]i32=[]
            a[16382]=n
            return last(a,2)
        }
    """},[(40,42)])


def test_native_area_repeated_calls(tools,tmp_path):
    # Two call sites reuse each gate. The outer call has no stack arguments.
    compare_area(tools,tmp_path,{'LIB':"""
        frames 32 area32
        export area32 fn add(n:i32)->i32 { return n+1 }
    """,'MID':"""
        frames 32 area32
        import "LIB" "add" fn add(n:i32)->i32
        export fn start()->i32 { return add(add(19)) }
    """,'MAIN':"""
        import "MID" "start" fn start()->i32
        export fn run(n:i32)->i32 { return start()+start()+n }
    """},[(0,42)])


def test_native_area_direct_entry(tools,tmp_path):
    compare_area(tools,tmp_path,{'LIB':"""
        frames 32 area32
        export area32 fn add(n:i32)->i32 { store32(0,7) return n+load32(0) }
    """,'MID':"""
        frames 32 area32
        import "LIB" "add" fn add(n:i32)->i32
        export fn calc(a:i32,b:i32)->i32 { store32(0,3) return add(a-b)+load32(0) }
    """,'MAIN':"""
        import "MID" "calc" fn calc(a:i32,b:i32)->i32
        export fn run(n:i32)->i32 { store32(0,2) return calc(n,10)+load32(0) }
    """},[(40,42)])


@pytest.mark.parametrize('records',[False,True])
def test_near_link_large_interface(tools,tmp_path,records):
    name = 'x'*1800
    decl = 'struct Pair { x:i32,y:i32 } ' if records else ''
    kind = 'Pair' if records else 'i32'
    params = ','.join(f'a{i}:{kind}' for i in range(100))
    args = ','.join(f'Pair {{ x:0,y:{i} }}' if records else str(i) for i in range(100))
    value = 'a99.y' if records else 'a99'
    lib = decl+''.join(f'fn f{i}()->i32{{return {i}}} ' for i in range(260))
    lib += f'export fn {name}({params})->i32{{return {value}+f259()}}'
    main = (decl+f'import "LIB" "{name}" fn sum({params})->i32 '+
            f'export fn run(n:i32)->i32{{return sum({args})+n}}')
    for unit,src in [('LIB',lib),('MAIN',main)]:
        path = tmp_path/(unit+'.tw')
        path.write_text(src,encoding='ascii')
        subprocess.run(['node',ROOT/'tw.js','compile',path,'-o',tmp_path/(unit+'.WAS')],check=True)
    image = subprocess.run(['node',ROOT/'tools/link.js',tools[0]/'near.wasm','17','65535'],
                           cwd=tmp_path,input=b'LIB\nMAIN\n',capture_output=True,check=True).stdout
    assert xt(image,1,ZERO)==(359,ZERO)


@pytest.mark.parametrize('count',[4,32,64])
def test_linear(tools,tmp_path,count):
    src = program(b'let a:['+str(count).encode()+b']i32=['+b'1,'*(count-1)+b'1] '
                  b'let total = 0 for x in a { total = total+x } return total+a[n]')
    code = execute(tools,tmp_path,src,[(count-1,count+1),(count,TRAP)])
    events = []
    xt(code,count-1,ZERO,trace=lambda a,size,write,v:events.append((write,a,size)))
    reads = [(a,size) for wr,a,size in events if not wr]
    assert sum(size for _,size in reads)==4*(count+1)
    assert [a for a,_ in reads if a%4==0]==[4*i for i in range(count)]+[4*(count-1)]


def test_scopes(tools,tmp_path):
    src = program(b'let a:[2]i32=[1,2] let total=0 '+
                  b'for x in a { total=total+x } '*16+
                  b'let x = total+1 return x')
    execute(tools,tmp_path,src,[(0,49)])


def test_immutable_and_scoped(tools,tmp_path):
    src = b'struct P { x:i32 } '+program(b'''
        const a:[2]P = [P { x:1 },P { x:2 }]
        const p = a[1]
        let total = 0
        for x in a {
            let u = x.x
            if n { const y = p total = total+y.x+u }
            else { let y = u total = total+y }
        }
        let u = total
        while total<9 { let y = total+1 total = y }
        return u*10+total''')
    execute(tools,tmp_path,src,[(0,39),(1,79)])


def test_alias(tools,tmp_path):
    src = program(b'''let a:[3]i32=[1,2,3]
        let b = a
        a = [a[2],a[1],a[0]]
        b = a
        a[n] = b[n]+7
        return 100*b[0]+10*a[2]+a[n]''')
    execute(tools,tmp_path,src,[(0,320),(2,388),(3,TRAP)])


def test_subrecord(tools,tmp_path):
    src = b'struct P { x:i32,y:i32 } struct B { p:P } '+program(b'''
        let a:[2]B = [B { p:P { x:1,y:2 } },B { p:P { x:3,y:4 } }]
        let p = a[n].p
        a[n].p = P { x:a[1].p.y, y:a[n].p.x }
        return p.y*10+a[n].p.y''')
    execute(tools,tmp_path,src,[(0,21),(1,43),(2,TRAP)])


def test_call(tools,tmp_path):
    src = b'fn f(x:i32) -> i32 { let a:[2]i32 = [x,x+1] return a[1] } '+program(
        b'let a:[2]i32 = [42,7] a[n] = f(a[n]) return a[0]*10+a[1]')
    execute(tools,tmp_path,src,[(0,437),(1,428)])


def test_minimum(tools,tmp_path):
    execute(tools,tmp_path,program(b'return -2147483648'),[(1,0x80000000)])


@pytest.mark.parametrize('body,status',[
    (b'return 2147483648',4),
    (b'return -2147483649',4),
    (b'return -21474836480',4),
    (b'return n-2147483648',4),
    (b'let a:[1]i32=[0] return a.l e n',24),
    (b'let a:[1]i32=[0] return a[1]',25),
    (b'let a:[1]i32=[0] return load8(0)',26),
    (b'store32(0,n) let a:[1]i32=[0] return n',26),
    (b'view v=[0,1] let a:[1]i32=[0] return n',26),
    (b'let a:[32768]i32=[0]',2),
    (b'let a:[1]i32=[0] let b:[32768]i32=a return n',27),
    (b'let a:[1]i32=[0] for x in a {} return x',3),
    (b'const a:[1]i32=[0] a[0]=2 return n',12),
    (b'if n { let x = n } return x',3),
],ids=['positive','negative','overflow','binary','length','past','raw','write','view','exact','full','scope',
       'immutable','block'])
def test_reject(tools,tmp_path,body,status):
    compile_all(tools,tmp_path,program(body),status)

def test_dos_loader_reference(tools,tmp_path):
    import dos_gnu
    folder,bounds,slot = tools
    assert dos_gnu.build(tmp_path)==(bounds,slot)
    for name in ('AWC.BIN','AWC.EXE','TWE.BIN','TWE.EXE'):
        assert (folder/name).read_bytes()==(tmp_path/name).read_bytes(), name


def test_checkpoint(tools):
    folder = tools[0]
    expected = json.loads((ROOT/'tests/checkpoint.json').read_text())
    for name in ('AWC.BIN','AWC.EXE','TWE.EXE','TWE.BIN'):
        assert sha256((folder/name).read_bytes()).hexdigest()==expected[name]


RECT = (ROOT/'examples/rectangle.tw').read_bytes()


@pytest.mark.parametrize('n',[0,1,MASK])
def test_rectangle(tools,tmp_path,n):
    single(tools,tmp_path,RECT,n,(110*n+17)&MASK)


def test_swap_and_subvalues(tools,tmp_path):
    src = RECT.split(b'    let copy')[0]+b'''
    let p = r.origin
    let s: Point = r.size
    let x = r.size.y*2+1
    r = Rect { origin:r.size, size:r.origin }
    r.size = r.origin
    r.origin = Point { x:r.size.y, y:p.x }
    r.size.y = 0
    return p.x*10000+s.y*1000+r.origin.x*100+r.origin.y*10+x
}'''
    single(tools,tmp_path,src,2,24429)


def test_nested_order(tools,tmp_path):
    src = b'''struct P { x:i32, y:i32 }
    struct Pair { a:P, b:P }
    fn mark(n:i32) -> i32 {
        store8(0,load8(0)*4+n)
        return n
    }
    export fn run(n:i32) -> i32 {
        let a = Pair { a:P { x:mark(1),y:mark(2) }, b:P { x:mark(3),y:mark(0) } }
        a = Pair { a:a.b, b:a.a }
        return a.a.x*100+a.b.x*10+a.b.y
    }'''
    single(tools,tmp_path,src,1,312,bytes([108])+ZERO[1:])


@pytest.mark.parametrize('depth',[12,64])
def test_deep_path(tools,tmp_path,depth):
    ty,val = 'i32','n'
    decl = ''
    for i in range(depth):
        decl += f'struct T{i} {{ child:{ty} }}\n'
        ty = f'T{i}'
        val = f'{ty} {{ child:{val} }}'
    path = 'a'+'.child'*depth
    src = (decl+f'''export fn run(n:i32) -> i32 {{
        let a = {val}
        let b = {path}+1
        let c = a{'.child'*(depth-5)}
        {path} = b
        return {path}+c.child.child.child.child.child
    }}''').encode()
    single(tools,tmp_path,src,9,19)


@pytest.mark.parametrize('count',[23,24,100])
def test_descriptor_capacity(tools,tmp_path,count):
    fields = ','.join(f'x{i}:i32' for i in range(count))
    values = ','.join(f'x{i}:n+{i}' for i in range(count))
    src = (f'struct Entry {{ {fields} }} export fn run(n:i32) -> i32 {{ '
           f'let e:Entry = Entry {{ {values} }} return e.x22 }}').encode()
    execute(tools,tmp_path,src,[(8,30)])


@pytest.mark.parametrize('depth',[31,32])
def test_arity_table_boundary(tools,tmp_path,depth):
    src = RECT.replace(b'export fn',b'fn id(x:i32) -> i32 { return x }\nexport fn')
    src = src.replace(b'x: n,',b'x: '+b'id('*depth+b'n'+b')'*depth+b',')
    single(tools,tmp_path,src,1,127)


@pytest.mark.parametrize('src,status',[
    (RECT.replace(b'origin: Point,',b'origin: Rect,'),24),
    (RECT.replace(b'origin: Point,',b'origin: Future,')+b'struct Future { v:i32 }',24),
    (RECT.replace(b'copy.origin.x =',b'copy.origin.x.x ='),24),
    (RECT.replace(b'copy.origin.x =',b'copy.origin.z ='),24),
    (RECT.replace(b'copy.origin.y',b'copy.origin'),24),
    (RECT.replace(b'copy.origin.x+1',b'r.size'),24),
    (RECT.replace(b'copy.origin.x = copy.origin.x+1',b'copy.origin = r'),24),
    (b'struct Other { x:i32,y:i32 }\n'+RECT.replace(b'let copy = r',b'let p:Other = r.origin'),24),
],ids=['recursive','forward','scalar','missing','aggregate','expression','wrong-copy','nominal'])
def test_record_reject(tools,tmp_path,src,status):
    compile_all(tools,tmp_path,src,status)


def single(tools,tmp_path,src,n,result,memory=ZERO):
    execute(tools,tmp_path,src,[(n,result)])
    if memory != ZERO:
        assert host(js(tmp_path/'OUT.WAS'),n,ZERO)==(result,memory)
