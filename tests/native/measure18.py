"""E18. Run trusted 8086 DOS loaders with guarded data, stack and file I/O."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import unicorn as uc
from unicorn import x86_const as reg

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'))
from build18 import ROOT, STACK, TOOLS, loader, seed, stage

DATA = 0x30000
SS = 0x50000
PAGE = 4096


def invoke(key, exe, folder, source, dest, *, short=False, disk_limit=None, trace=False,
           dos=6, fail_create=False, application=False, code_bytes=None, overlay=None,
           count_instructions=False, record_io=None, phases=False):
    """The DOS shim supplies files only. The 8086 adapter does all buffering."""
    header = struct.unpack_from('<14H', exe)
    host = exe[32:]
    reserve = header[5]*16
    assert header[5] == header[6] and header[8] == STACK
    assert header[7]*16+STACK == len(host)+reserve
    capacity = code_bytes if code_bytes is not None else TOOLS[key][3]*1024
    budget = reserve-capacity-STACK
    assert budget in ((1632,3072) if application and record_io is not None else
                      (3072,) if application else (4096,8192,16384,32768,65536))
    code = DATA-capacity-len(host)
    m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
    start = code//PAGE*PAGE
    m.mem_map(start, DATA-start)
    m.mem_write(code, host)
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
    spool = (directory if dos==2 else folder)/'TW18.$$$'
    version_queries = 0
    made_dir = False
    files = {}
    loads = []
    images = []

    def stack_write(cpu, access, addr, size, value, unused):
        nonlocal low
        if addr+size > SS+STACK:
            raise ValueError('stack overflow')
        low = min(low, addr-SS)

    def interrupt(cpu, number, unused):
        nonlocal raw, low, scratch, status, exited, version_queries, made_dir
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
            if phases:
                name = ('GEN.BIN','FIN.BIN')[len(images)]
                images.append(name)
                assert 5 not in files
            assert bytes(cpu.mem_read(p,8)) == name.encode()+b'\0'
            if phases and not (folder/name).exists():
                result,error = 2,True
            else:
                files[5] = opened.enter_context((folder/name).open('rb', buffering=0))
                result = 5
        elif op == 0x30:
            version_queries += 1
            result = dos | (11<<8)
            cpu.reg_write(reg.UC_X86_REG_BX, 0xff00)
        elif op in (0x39, 0x3a):
            assert dos == 2 and bytes(cpu.mem_read(p,5)) == b'TW18\0'
            if op == 0x39:
                try:
                    directory.mkdir()
                    made_dir = True
                except FileExistsError:
                    result, error = 5, True
            else:
                assert made_dir
                directory.rmdir()
                made_dir = False
        elif op in (0x5b, 0x3c, 0x41):
            name = (b'TW18\\' if dos==2 else b'') + b'TW18.$$$\0'
            assert bytes(cpu.mem_read(p,len(name))) == name
            assert made_dir == (dos==2)
            if op == 0x41:
                assert 6 not in files
                spool.unlink()
            else:
                assert op == (0x3c if dos==2 else 0x5b) and cx == 0
                if fail_create or spool.exists():
                    result, error = 5, True
                else:
                    files[6] = opened.enter_context(spool.open('x+b', buffering=0))
                    result = 6
        elif op == 0x3e:
            files.pop(bx).close()
        elif op == 0x42:
            if bx == 6 and record_io is not None:
                record_io['seeks'] += 1
            if bx == 0 and ax == 0x4202 and not phases:
                cpu.mem_protect(start, DATA-start, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            if bx == 5:
                assert overlay and ax == 0x4200 and cx == 0
                loads.append(dx)
            result = files[bx].seek((cx<<16)+dx, ax & 255)
            cpu.reg_write(reg.UC_X86_REG_DX, result>>16)
        elif op == 0x3f:
            if bx == 5:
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
            if bx == 6 and record_io is not None:
                record_io['read'] += result
            if bx == 5:
                raw += result
        elif op == 0x40:
            assert DATA <= p < p+cx <= DATA+budget
            if short:
                cx = min(cx, 19)
            if disk_limit is not None and files[bx].tell()+cx > disk_limit:
                result, error = 0, True
            else:
                result = files[bx].write(cpu.mem_read(p,cx))
                if bx == 6 and record_io is not None:
                    record_io['write'] += result
                if bx == 6:
                    scratch = max(scratch, files[bx].tell())
        else:
            raise ValueError(f'unexpected DOS service {ax:x}')
        cpu.reg_write(reg.UC_X86_REG_AX, result & 65535)
        cpu.reg_write(reg.UC_X86_REG_EFLAGS, (cpu.reg_read(reg.UC_X86_REG_EFLAGS)&~1) | error)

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
        m.emu_start(code, DATA, timeout=60_000_000)
        if not exited:
            raise RuntimeError('DOS filter did not exit')
    assert version_queries == int(key=='C') and not made_dir
    return dict(tool=key, status=status, data=budget, stack=STACK, stack_used=STACK-low if trace else None,
                loader=len(host), code=raw, slot=capacity, psp=256,
                total=256+len(host)+reserve, scratch=scratch, output=dest.stat().st_size,
                **({'loads':loads} if overlay else {}),
                **({'images':images} if phases else {}),
                **({'instructions':instructions} if count_instructions else {}))


def rebuild(work, budgets, trace=False, dos=6):
    initial = work/'seed'
    seed(initial)
    current = initial
    for number, budget in enumerate(budgets, 1):
        next_dir = work/f'gen{number}'
        next_dir.mkdir()
        hosts = {key:loader(key,budget) for key in TOOLS}

        def run(key, src, name, expected):
            output = next_dir/name
            row = invoke(key, hosts[key], current, src, output, dos=dos, trace=trace and number==len(budgets))
            if row['status'] or output.read_bytes()!=expected.read_bytes():
                raise ValueError(f'{budget} KiB {name} mismatch: {row}')
            print(json.dumps(dict(generation=number, file=name, **row)),flush=True)
            return output

        for key in TOOLS:
            stem = f'TW{key}'
            wasm = run('C',initial/(stem+'.TW'),stem+'.WAS',initial/(stem+'.WAS'))
            run('E',wasm,stem+'.BIN',initial/(stem+'.BIN'))
        # The experimental raw filters run under the loader. Package the
        # ordinary frontend as a separate, independently runnable DOS EXE.
        wasm = run('C',initial/'MOD.TW','MOD.WAS',ROOT/'bootstrap/module.wasm')
        raw = run('E',wasm,'MOD.BIN',ROOT/'tests/fixtures/module86d.bin')
        reference = initial/'MOD.EXE'
        if not reference.exists():
            reference.write_bytes(stage('pack86.js',raw.read_bytes()))
        run('P',raw,'MOD.EXE',reference)
        current = next_dir


def faults(work):
    folder = work/'seed'
    hosts = {key:loader(key,4) for key in TOOLS}
    # Exercise the high half of the length and cursor across 64 KiB.
    source = folder/'LONG.TW'
    source.write_bytes(b'//'+b'a'*70000+b'\n'+(ROOT/'examples/calls.tw').read_bytes())
    expected = stage('twc.js', (ROOT/'examples/calls.tw').read_bytes())
    for key in TOOLS:
        if key == 'E':
            expected = stage('emit86.js',expected,'-Oz')
        if key == 'P':
            expected = stage('pack86.js',expected)
        output = folder/f'SHORT{key}'
        row = invoke(key, hosts[key], folder, source, output, short=True)
        assert row['status']==0 and output.read_bytes()==expected
        failed = invoke(key, hosts[key], folder, source, folder/f'FAIL{key}', disk_limit=8)
        assert failed['status']==255 and not (folder/'TW18.$$$').exists()
        source = output

    # Keep the running emitter dense in its 16 KiB slot. Optimize the output only.
    fast = (folder/'TWE2.EXE').read_bytes()
    for name in ('TWC', 'TWE'):
        source = folder/(name+'.WAS')
        output = folder/(name+'.O2')
        row = invoke('E', fast, folder, source, output, short=True)
        assert row['status']==0 and output.read_bytes()==stage('emit86.js', source.read_bytes(), '-O2')


def version_checks(work):
    folder = work/'seed'
    exe = (folder/'TWC.EXE').read_bytes()
    source = ROOT/'examples/calls.tw'
    expected = stage('twc.js', source.read_bytes())
    directory = folder/'TW18'
    spool = folder/'TW18.$$$'
    for dos in (2, 3, 6):
        def compile_case(label, **options):
            output = folder/f'{dos}-{label}'
            row = invoke('C', exe, folder, source, output, dos=dos, **options)
            return row['status'], output.read_bytes()

        assert compile_case('create', fail_create=True) == (254, b'')
        assert compile_case('full', disk_limit=8) == (255, b'')
        assert not spool.exists() and not directory.exists()
        directory.mkdir()
        sentinel = directory/'TW18.$$$'
        sentinel.write_bytes(b'keep')
        spool.write_bytes(b'keep')
        assert compile_case('collision') == (254, b'')
        assert sentinel.read_bytes() == spool.read_bytes() == b'keep'
        # Leave the other version's pathname occupied during success.
        if dos==2:
            sentinel.unlink()
            directory.rmdir()
        else:
            spool.unlink()
        assert compile_case('ok', short=True) == (0, expected)
        if dos==2:
            assert not directory.exists() and spool.read_bytes()==b'keep'
            spool.unlink()
        else:
            assert not spool.exists() and sentinel.read_bytes()==b'keep'
            sentinel.unlink()
            directory.rmdir()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dos',type=int,choices=(2,3,6),default=6)
    parser.add_argument('--check',action='store_true',help='test I/O faults and omit slow stack tracing')
    parser.add_argument('budgets',type=int,nargs='*',default=[64,32,16,8,4,4])
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        rebuild(Path(tmp), args.budgets, trace=not args.check, dos=args.dos)
        if args.check:
            faults(Path(tmp))
            version_checks(Path(tmp))
