from pathlib import Path
import subprocess as sp, struct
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

def xt(blob,n,mem,measure=None,*,trace=None,linear_limit=2*PAGE,stack_trace=None,dos_trap=False,unit_memories=()):
    # Nonadjacent page mappings. The gap has no valid physical memory.
    m=uc.Uc(uc.UC_ARCH_X86,uc.UC_MODE_16)
    code,stack,a,b=0x10000,0x20000,0x40000,0x70000
    if linear_limit>2*PAGE:
        b=a+PAGE
    for page in (code,stack): m.mem_map(page,PAGE)
    low_size=min(PAGE,linear_limit)
    m.mem_map(a,low_size)
    if linear_limit>PAGE: m.mem_map(b,linear_limit-PAGE)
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
    # Typed area images use plan-order descriptors at the foot of SS.
    # The last (entry) unit takes its pages directly from DS and ES.
    for i,(lo,hi,data) in enumerate(unit_memories):
        assert len(data)==2*PAGE and not ((lo|hi)&15)
        for page,start in [(lo,0),(hi,PAGE)]:
            m.mem_map(page,PAGE)
            m.mem_write(page,bytes(data[start:start+PAGE]))
        m.mem_write(stack+i*6,struct.pack('<HHH',lo>>4,hi>>4,0))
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
        if dos_trap:
            # TWE terminates the DOS process with status 253 on unreachable.
            assert interrupts==[0x21] and m.reg_read(reg.UC_X86_REG_AX)==0x4cfd
        else:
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
    for i,(lo,hi,store) in enumerate(unit_memories):
        store[:PAGE]=m.mem_read(lo,PAGE)
        store[PAGE:]=m.mem_read(hi,PAGE)
    if unit_memories and not interrupts:
        for i in range(len(unit_memories)+1):
            assert m.mem_read(stack+i*6+4,2)==bytes(2)
    data=m.mem_read(a,low_size)
    if linear_limit>PAGE: data+=m.mem_read(b,linear_limit-PAGE)
    return r,bytes(data)

def run64(image, index, memory, *, limit=1000, growth=None, stack_bytes=4096, stack_trace=None):
    """Call the trusted System V image with a synthetic return address."""
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
    code, stack, data = 0x10000, 0x20000, 0x40000
    stop = code + len(image)
    if stop>=stack:
        stack=(stop+4096)&~4095
    data=max(data,stack+stack_bytes+4096)
    cpu.mem_map(code, (len(image)+4095)&~4095)
    cpu.mem_write(code, image)
    cpu.mem_map(stack, stack_bytes)
    cpu.mem_write(stack + stack_bytes-8, stop.to_bytes(8, 'little'))
    if stack_trace is not None:
        def observe_stack(m,access,address,size,value,user):
            stack_trace(address-stack,size,access==uc.UC_MEM_WRITE,value)
        cpu.hook_add(uc.UC_HOOK_MEM_WRITE,observe_stack,begin=stack,end=stack+stack_bytes-1)
    if growth is not None:
        cpu.mem_map(data-4096,4096)
        cpu.mem_write(data-4,struct.pack('<I',growth))
    if memory:
        cpu.mem_map(data, len(memory))
        cpu.mem_write(data, memory)
    cpu.reg_write(reg.UC_X86_REG_RSP, stack + stack_bytes-8)
    cpu.reg_write(reg.UC_X86_REG_RDI, index)
    cpu.reg_write(reg.UC_X86_REG_RSI, data)
    cpu.emu_start(code, stop, count=limit)
    assert cpu.reg_read(reg.UC_X86_REG_RIP) == stop
    return cpu.reg_read(reg.UC_X86_REG_RAX), bytes(cpu.mem_read(data, len(memory)))


def host(cmd,n,mem):
    packet=call(cmd+[str(n)],bytes(mem))[0]
    return struct.unpack_from('<Q',packet)[0],packet[8:]

def js(filename):
    return ['node',str(ROOT/'tools/runner.js'),filename]
