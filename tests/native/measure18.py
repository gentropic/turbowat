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


def invoke(key, exe, folder, source, dest, *, short=False, disk_limit=None, trace=False):
    """The DOS shim supplies files only. The 8086 adapter does all buffering."""
    header = struct.unpack_from('<14H', exe)
    host = exe[32:]
    reserve = header[5]*16
    assert header[5] == header[6] and header[8] == STACK
    assert header[7]*16+STACK == len(host)+reserve
    capacity = TOOLS[key][3]*1024
    budget = reserve-capacity-STACK
    assert budget in (4096,8192,16384,32768,65536)
    code = DATA-capacity-len(host)
    m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
    start = code//PAGE*PAGE
    m.mem_map(start, DATA-start)
    m.mem_write(code, host)
    m.mem_map(DATA, budget, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    # Move SS away from DS so that an overrun faults instead of entering
    # the stack. An underflow of the 1 KiB SP wraps into an unmapped page.
    m.mem_map(SS, PAGE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.reg_write(reg.UC_X86_REG_CS, code>>4)
    m.reg_write(reg.UC_X86_REG_SS, SS>>4)
    m.reg_write(reg.UC_X86_REG_SP, STACK)
    low = STACK
    scratch = raw = status = 0
    exited = False
    spool = folder/'TW18.$$$'
    files = {}

    def stack_write(cpu, access, addr, size, value, unused):
        nonlocal low
        if addr+size > SS+STACK:
            raise ValueError('stack overflow')
        low = min(low, addr-SS)

    def interrupt(cpu, number, unused):
        nonlocal raw, low, scratch, status, exited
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
            assert bytes(cpu.mem_read(p,8)) == f'TW{key}.BIN'.encode()+b'\0'
            files[5] = opened.enter_context((folder/f'TW{key}.BIN').open('rb', buffering=0))
            result = 5
        elif op in (0x5b,0x41):
            assert bytes(cpu.mem_read(p,9)) == b'TW18.$$$\0'
            if op == 0x5b:
                files[6] = opened.enter_context(spool.open('x+b', buffering=0))
                result = 6
            else:
                spool.unlink()
        elif op == 0x3e:
            files.pop(bx).close()
        elif op == 0x42:
            if bx == 0 and ax == 0x4202:
                cpu.mem_protect(start, DATA-start, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            result = files[bx].seek((cx<<16)+dx, ax & 255)
            cpu.reg_write(reg.UC_X86_REG_DX, result>>16)
        elif op == 0x3f:
            if bx == 5:
                assert p == code+len(host)+raw and p+cx == DATA
            else:
                assert DATA <= p <= p+cx <= DATA+budget
            if short:
                cx = min(cx, 31)
            buf = files[bx].read(cx)
            if buf:
                cpu.mem_write(p, buf)
            result = len(buf)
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
                if bx == 6:
                    scratch = max(scratch, files[bx].tell())
        else:
            raise ValueError(f'unexpected DOS service {ax:x}')
        cpu.reg_write(reg.UC_X86_REG_AX, result & 65535)
        cpu.reg_write(reg.UC_X86_REG_EFLAGS, (cpu.reg_read(reg.UC_X86_REG_EFLAGS)&~1) | error)

    m.hook_add(uc.UC_HOOK_INTR, interrupt)
    if trace:
        m.hook_add(uc.UC_HOOK_MEM_WRITE, stack_write, begin=SS, end=SS+PAGE-1)
    with ExitStack() as opened:
        files[0] = opened.enter_context(source.open('rb', buffering=0))
        files[1] = opened.enter_context(dest.open('xb', buffering=0))
        m.emu_start(code, DATA, timeout=60_000_000)
        if not exited:
            raise RuntimeError('DOS filter did not exit')
    return dict(tool=key, status=status, data=budget, stack=STACK, stack_used=STACK-low if trace else None,
                loader=len(host), code=raw, slot=capacity, psp=256,
                total=256+len(host)+reserve, scratch=scratch, output=dest.stat().st_size)


def rebuild(work, budgets, trace=False):
    initial = work/'seed'
    seed(initial)
    current = initial
    for number, budget in enumerate(budgets, 1):
        next_dir = work/f'gen{number}'
        next_dir.mkdir()
        hosts = {key:loader(key,budget) for key in TOOLS}

        def run(key, src, name, expected):
            output = next_dir/name
            row = invoke(key, hosts[key], current, src, output, trace=trace and number==len(budgets))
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='test I/O faults and omit slow stack tracing')
    parser.add_argument('budgets',type=int,nargs='*',default=[64,32,16,8,4,4])
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        rebuild(Path(tmp), args.budgets, trace=not args.check)
        if args.check:
            faults(Path(tmp))
