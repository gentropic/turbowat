from contextlib import ExitStack
from pathlib import Path
from time import monotonic
import re
import struct
import unicorn as uc
from unicorn import x86_const as reg
from dos import STACK

DATA = 0x30000
SS = 0x50000
PAGE = 4096


def invoke(key, exe, folder, source, dest, *, short=False, disk_limit=None, trace=False,
           dos=6, fail_create=False, application=False, code_bytes=None, overlay=None,
           tail=b'', count_instructions=False, record_io=None, phases=False, timeout_us=60_000_000):
    """The DOS shim supplies files only. The 8086 adapter does all buffering."""
    header = struct.unpack_from('<14H', exe)
    host = exe[32:]
    reserve = header[5]*16
    assert header[5] == header[6] and header[8] == STACK
    assert header[7]*16+STACK == len(host)+reserve
    disk = key in ('AWL','AWS','AWP','AWB','AWE','AWX')
    capacity = 0 if disk else code_bytes
    budget = reserve-capacity-STACK
    if disk:
        assert budget == {'AWS':1600, 'AWL':1840}.get(key,2048)
    else:
        assert budget in ((2288,) if key=='E' else (1632,3072) if application and record_io is not None else
                          (3072,) if application else (4096,8192,16384,32768,65536))
    code = DATA-capacity-len(host)
    m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
    start = (code-(256 if key in ('AWX','E') else 0))//PAGE*PAGE
    m.mem_map(start, DATA-start)
    m.mem_write(code, host)
    if key in ('AWX','E'):
        assert len(tail) <= 126
        m.mem_write(code-128, bytes([len(tail)])+tail+b'\r')
        m.reg_write(reg.UC_X86_REG_DS, (code-256)>>4)
    m.mem_map(DATA, max(PAGE,budget), uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    if budget < PAGE:
        def guard(cpu, access, address, size, value, user):
            assert address+size <= DATA+budget
        m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, guard,
                   begin=DATA+budget-3, end=DATA+PAGE-1)
    # Move SS away from DS so that an overrun faults instead of entering
    # the stack. An underflow of the 1 KiB SP wraps into an unmapped page.
    m.mem_map(SS, PAGE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.reg_write(reg.UC_X86_REG_CS, code>>4)
    m.reg_write(reg.UC_X86_REG_SS, SS>>4)
    m.reg_write(reg.UC_X86_REG_SP, STACK)
    low = STACK
    scratch = raw = status = 0
    exited = False
    directory = folder/'TW18'
    spool = (directory if dos==2 or disk else folder)/'TW18.$$$'
    version_queries = 0
    made_dir = False
    files = {}
    lengths = {}
    work_peak = scratch_peak = output_end = 0
    loads = []
    images = []
    restart = False

    def stack_write(cpu, access, addr, size, value, unused):
        nonlocal low
        if addr+size > SS+STACK:
            raise ValueError('stack overflow')
        low = min(low, addr-SS)

    def interrupt(cpu, number, unused):
        nonlocal work_peak, scratch_peak, output_end, raw, low, scratch, status, exited, version_queries, made_dir, restart
        if number != 0x21:
            raise ValueError(f'unexpected interrupt {number}')
        # Unicorn callbacks omit the CPU-pushed FLAGS, CS and IP.
        sp = cpu.reg_read(reg.UC_X86_REG_SP)
        assert 6 <= sp <= STACK
        low = min(low, sp-6)
        ax = cpu.reg_read(reg.UC_X86_REG_AX)
        bx = cpu.reg_read(reg.UC_X86_REG_BX)
        cx = cpu.reg_read(reg.UC_X86_REG_CX)
        dx = cpu.reg_read(reg.UC_X86_REG_DX)
        p = cpu.reg_read(reg.UC_X86_REG_DS)*16+dx
        op = ax>>8
        result = 0
        error = False
        if op == 0x4c:
            status = ax & 255
            exited = True
            cpu.emu_stop()
            return
        if op == 0x3d:
            name = ('AW' if application else 'TW')+key+'.BIN'
            if key=='E':
                expected = tail.strip() or b'TWE.BIN'
                assert bytes(cpu.mem_read(p,len(expected)+1)) == expected+b'\0'
            if phases:
                name = ('GEN.BIN','FIN.BIN')[len(images)]
                images.append(name)
                assert 5 not in files
            if disk:
                assert key in ('AWL','AWS') and 5 not in files
                name = bytes(cpu.mem_read(p,13)).split(b'\0')[0].decode()
                assert re.fullmatch(r'[A-Z0-9_]{1,8}\.WAS', name)
            elif key!='E':
                assert bytes(cpu.mem_read(p,8)) == name.encode()+b'\0'
            if (phases or disk) and not (folder/name).exists():
                result,error = 2,True
            else:
                files[5] = opened.enter_context((folder/name).open('rb', buffering=0))
                result = 5
        elif op == 0x30:
            version_queries += 1
            result = dos | (11<<8)
            cpu.reg_write(reg.UC_X86_REG_BX, 0xff00)
        elif op in (0x39, 0x3a):
            assert (dos == 2 or disk) and bytes(cpu.mem_read(p,5)) == b'TW18\0'
            if op == 0x39:
                try:
                    directory.mkdir()
                    made_dir = True
                    work_peak = max(work_peak, (output_end+1023)//1024+1)
                    scratch_peak = max(scratch_peak, 1)
                except FileExistsError:
                    result, error = 5, True
            else:
                assert made_dir
                directory.rmdir()
                made_dir = False
        elif op in (0x5b, 0x3c, 0x41):
            name = (b'TW18\\' if dos==2 or disk else b'') + b'TW18.$$$\0'
            handle = 6
            path = spool
            if key in ('AWL','AWS'):
                digit = cpu.mem_read(p+8,1)[0]
                assert 48 <= digit <= 49
                handle += digit-48
                name = name[:8]+bytes([digit])+name[9:]
                path = directory/name[5:-1].decode()
            assert bytes(cpu.mem_read(p,len(name))) == name
            assert made_dir == (dos==2 or disk)
            if op == 0x41:
                assert handle not in files
                path.unlink()
                if key in ('AWL','AWS') and record_io is not None:
                    record_io['release',handle] = (lengths[handle],files[1].tell())
                del lengths[handle]
            else:
                assert op == (0x3c if dos==2 or disk else 0x5b) and cx == 0
                if fail_create is True or fail_create==handle or path.exists():
                    result, error = 5, True
                else:
                    files[handle] = opened.enter_context(path.open('x+b', buffering=0))
                    lengths[handle] = 0
                    result = handle
        elif op == 0x3e:
            files.pop(bx).close()
        elif op == 0x42:
            if bx in lengths and record_io is not None:
                record_io['seeks'] += 1
            if bx == 0 and ax == 0x4202 and not phases:
                cpu.mem_protect(start, DATA-start, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            if bx == 5 and not disk:
                assert overlay and ax == 0x4200
                loads.append((cx<<16)+dx)
            result = files[bx].seek((cx<<16)+dx, ax & 255)
            cpu.reg_write(reg.UC_X86_REG_DX, result>>16)
        elif op == 0x3f:
            if bx == 5 and not disk:
                if phases:
                    assert p == code+len(host)+files[5].tell() and p+cx == DATA
                    if not files[5].tell():
                        cpu.ctl_remove_cache(p, DATA)
                elif overlay:
                    base = code+len(host)
                    if loads:
                        offset = loads[-1]
                        end = overlay[overlay.index(offset)+1]
                        assert p == base+overlay[1]+files[5].tell()-offset
                        assert p+cx <= DATA and files[5].tell()+cx == end
                        # DOS replaces code outside Unicorn's instruction stream.
                        if files[5].tell() == offset:
                            # Repeatedly translating overlays eventually fills
                            # Unicorn's code cache. Flush between emulation
                            # calls, after DOS returns to the resident loader.
                            if len(loads)%512==0:
                                restart = True
                            else:
                                cpu.ctl_remove_cache(p, DATA)
                    else:
                        assert p == base+raw and raw+cx == overlay[1]
                else:
                    assert p == code+len(host)+raw and p+cx == DATA
            else:
                assert DATA <= p <= p+cx <= DATA+budget
            if short:
                cx = min(cx, 31)
            buf = files[bx].read(cx)
            if buf:
                cpu.mem_write(p, buf)
            result = len(buf)
            if bx in lengths and record_io is not None:
                record_io['read'] += result
            if bx == 5 and not disk:
                raw += result
        elif op == 0x40 and not cx:
            assert disk and bx == 6
            size = files[bx].truncate()
            lengths[bx] = size
            if record_io is not None:
                record_io['truncate',size] += 1
            result = 0
        elif op == 0x40:
            assert DATA <= p < p+cx <= DATA+budget
            if short:
                cx = min(cx, 19)
            if disk_limit is not None and files[bx].tell()+cx > disk_limit:
                result, error = 0, True
            else:
                result = files[bx].write(cpu.mem_read(p,cx))
                if bx in lengths and record_io is not None:
                    record_io['write'] += result
                if bx in lengths:
                    lengths[bx] = max(lengths[bx],files[bx].tell())
                    scratch = max(scratch,sum(lengths.values()))
                clusters = sum((n+1023)//1024 for n in lengths.values()) + int(made_dir)
                scratch_peak = max(scratch_peak, clusters)
                if bx==1:
                    output_end = max(output_end,files[1].tell())
                work_peak = max(work_peak,clusters+(output_end+1023)//1024)
        else:
            raise ValueError(f'unexpected DOS service {ax:x}')
        cpu.reg_write(reg.UC_X86_REG_AX, result & 65535)
        cpu.reg_write(reg.UC_X86_REG_EFLAGS, (cpu.reg_read(reg.UC_X86_REG_EFLAGS)&~1) | error)
        if restart:
            cpu.emu_stop()

    m.hook_add(uc.UC_HOOK_INTR, interrupt)
    if count_instructions:
        instructions = 0
        def count(cpu, address, size, unused):
            nonlocal instructions
            instructions += 1
        m.hook_add(uc.UC_HOOK_CODE, count)
    if trace:
        m.hook_add(uc.UC_HOOK_MEM_WRITE, stack_write, begin=SS, end=SS+PAGE-1)
    with ExitStack() as opened:
        files[0] = opened.enter_context(source.open('rb', buffering=0))
        files[1] = opened.enter_context(dest.open('xb', buffering=0))
        deadline = monotonic()+timeout_us/1e6
        resume = code
        while True:
            restart = False
            remaining = int((deadline-monotonic())*1e6)
            if remaining<=0:
                break
            m.emu_start(resume, DATA, timeout=remaining)
            if not restart:
                break
            m.ctl_flush_tb()
            resume = (m.reg_read(reg.UC_X86_REG_CS)<<4)+m.reg_read(reg.UC_X86_REG_IP)
        if not exited:
            raise RuntimeError('DOS filter did not exit')
    assert version_queries == int(key in ('C','E')) and not made_dir
    diagnostic = {}
    if key=='C' and application and record_io is not None and status:
        length, = struct.unpack('<I',m.mem_read(DATA+1252,4))
        if 0<length<=736:
            offset, = struct.unpack('<I',m.mem_read(DATA+24,4))
            diagnostic = {'offset':offset, 'detail':bytes(m.mem_read(DATA+32,length))}
    return dict(tool=key, status=status, data=budget, stack=STACK, stack_used=STACK-low if trace else None,
                **diagnostic,
                loader=len(host), code=raw, slot=capacity, psp=256,
                total=256+len(host)+reserve, scratch=scratch, output=dest.stat().st_size,
                work_peak=work_peak*1024, scratch_peak=scratch_peak*1024,
                **({'loads':loads} if overlay else {}),
                **({'images':images} if phases else {}),
                **({'instructions':instructions} if count_instructions else {}))
