"""DOS far code. Load the MZ independently at two segment bases."""
import struct
import subprocess

import pytest

from adapter39 import fragment
from build18 import ROOT, stage
from build47 import build
from reference47 import compare
from test_files42 import dos_project
from test_pack64 import linux
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def project(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('segments47')
    build(folder)
    return folder


def execute(exe,base,tail=b'',stdin=b''):
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_INTR
    from unicorn import x86_const as reg
    magic,last,pages,count,h,minmem,maxmem,ss,sp,_,ip,cs,table,_ = struct.unpack_from('<14H',exe)
    assert magic==0x5a4d and len(exe)==(pages-1)*512+(last or 512)
    assert table+count*4<=16*h
    image = bytearray(exe[h*16:])
    assert minmem==maxmem==0x2400 and ss*16+sp==len(image)+16*minmem
    for i in range(count):
        off,seg = struct.unpack_from('<HH',exe,table+4*i)
        p = seg*16+off
        assert image[p-3]==0x9a
        target, = struct.unpack_from('<H',image,p)
        assert target*16<len(image)
        struct.pack_into('<H',image,p,target+base)
    cpu = Uc(UC_ARCH_X86,UC_MODE_16)
    cpu.mem_map(0,1<<20)
    cpu.mem_write(base*16,bytes(image))
    cpu.mem_write((base-16)*16+128,bytes([len(tail)])+tail+b'\r')
    for key,val in [('CS',base+cs),('SS',base+ss),('SP',sp),('DS',base-16),('ES',base-16)]:
        cpu.reg_write(getattr(reg,'UC_X86_REG_'+key),val)
    output = bytearray()
    status = []

    def interrupt(cpu,no,_):
        nonlocal stdin

        def read(key):
            return cpu.reg_read(getattr(reg,'UC_X86_REG_'+key))
        assert no==0x21
        if read('AH') in (0x3f,0x40):
            addr = read('DS')*16+read('DX')
            n = read('CX')
            if read('AH')==0x40:
                assert read('BX')==1
                output.extend(cpu.mem_read(addr,n))
            else:
                assert read('BX')==0
                n = min(n,len(stdin))
                if n:
                    cpu.mem_write(addr,stdin[:n])
                    stdin = stdin[n:]
            cpu.reg_write(reg.UC_X86_REG_AX,n)
            cpu.reg_write(reg.UC_X86_REG_EFLAGS,read('EFLAGS')&~1)
        else:
            assert read('AH')==0x4c
            status.append(read('AL'))
            cpu.emu_stop()
    cpu.hook_add(UC_HOOK_INTR,interrupt)
    cpu.emu_start((base+cs)*16+ip,0xfffff,count=2000000)
    return status,bytes(output)


@pytest.mark.parametrize('base',[0x800,0x3123])
def test_relocate(project,base):
    exe = (project/'APP.EXE').read_bytes()
    assert len(exe)-16*struct.unpack_from('<H',exe,8)[0]>65536
    assert execute(exe,base)==([0],b'A')


def link(project,folder,plan,width=256):
    return subprocess.run(['node',ROOT/'tests/backend/files42.js',project/'AWL.WAS',str(width),'655360'],
                          cwd=folder,input=plan,capture_output=True,timeout=15)


def pack(project,data,width=512):
    return subprocess.run(['node',ROOT/'tools/pack47.js',project/'AWP.WAS',str(width)],
                          input=data,capture_output=True,timeout=15)


def test_windows(project):
    assert fragment(False,True)==(ROOT/'src/backend/adapter47.tw').read_text()
    raw = link(project,project,(project/'PROJECT.LST').read_bytes(),1)
    assert raw.returncode==0 and raw.stdout==(project/'APP.BIN').read_bytes()
    exe = pack(project,raw.stdout,1)
    assert exe.returncode==0 and exe.stdout==(project/'APP.EXE').read_bytes()


def test_bad_records(project):
    raw = (project/'APP.BIN').read_bytes()
    for bad in [raw[:-1],raw+b'X',b'XXXX'+raw[4:],raw[:6]+b'\x01\0'+raw[8:],
                raw[:8]+b'\0\0'+raw[10:],raw[:12]+b'\x01\0'+raw[14:]]:
        result = pack(project,bad)
        assert result.returncode in (3,15,27) and not result.stdout


def test_function_limit(project,tmp_path):
    src = b'export fn run(x:i32) -> i32 {\n'+b'x=x+2\n'*3200+b'return x }'
    (tmp_path/'ONE.WAS').write_bytes(stage('twc.js',src))
    result = link(project,tmp_path,b'ONE')
    assert result.returncode==27 and not result.stdout


def test_services(project,tmp_path):
    (tmp_path/'TAG.WAS').write_bytes(stage('twc.js',(ROOT/'examples/tag.tw').read_bytes()))
    raw = link(project,tmp_path,b'TAG')
    assert raw.returncode==0
    exe = pack(project,raw.stdout)
    assert exe.returncode==0
    assert execute(exe.stdout,0x2400,b' "Build log"',b'ok\r\n')==([0],b'Build log> ok')


def test_bounds(project,tmp_path):
    src = b'export fn run(x:i32) -> i32 { return load32(131069) }'
    (tmp_path/'ONE.WAS').write_bytes(stage('twc.js',src))
    raw = link(project,tmp_path,b'ONE')
    assert raw.returncode==0
    assert execute(pack(project,raw.stdout).stdout,0x1000)==([2],b'')


def reference_case(project,tmp_path):
    src = (b'fn f(x:i32) -> i32 { return load32(x)+2 }\n'
           b'export fn run(x:i32) -> i32 { return f(f(x)) }')
    wasm,exe = tmp_path/'REF.WAS',tmp_path/'REF.EXE'
    wasm.write_bytes(stage('twc.js',src))
    raw = link(project,tmp_path,b'REF')
    assert raw.returncode==0
    exe.write_bytes(pack(project,raw.stdout).stdout)
    return wasm,exe


@linux
@pytest.mark.linux
def test_reference(project,tmp_path):
    compare(*reference_case(project,tmp_path))


@pytest.mark.dos
def test_dos(project,tmp_path):
    dos_project(project,tmp_path,missing=21,packager=True)
