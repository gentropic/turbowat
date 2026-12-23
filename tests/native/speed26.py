"""Build and validate trusted E26 DOS COM benchmarks before timing in 86Box."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import os
import re
import struct
import subprocess

from check import ROOT, ZERO, xt
from test05 import host, js
from test08 import node

SRC = ROOT/'tests/bench26'
CASES = {'sum': 1024, 'calls': 1024, 'sieve': 1024, 'sort': 64}


def answer(case, n):
    case = case.removesuffix('-high')
    if case in ('sum', 'words'):
        return n*n
    if case == 'calls':
        return n*(n-1)
    if case == 'sort':
        return sum(i*i for i in range(1, n+1))
    return sum(all(i % j for j in range(2, i)) for i in range(2, n))


def assemble(folder, name, **symbols):
    options = [arg for k, v in symbols.items() for arg in ('--defsym', f'{k}={v}')]
    subprocess.run([os.getenv('AS', 'as'), '--32', *options, SRC/name, '-o', 'code.o'],
                   cwd=folder, check=True)
    subprocess.run([os.getenv('LD', 'ld'), '-m', 'elf_i386', '--oformat', 'binary',
                    '-Ttext', '0x100', '-e', '0x100', 'code.o', '-o', 'code.bin'],
                   cwd=folder, check=True)
    return (folder/'code.bin').read_bytes()


def watcom(folder, case, narrow):
    opts = ['-q', '-bt=dos', '-0', '-ms', '-s', '-otexan', '-zl', '-d'+case.upper()]
    if narrow:
        opts.append('-dNARROW')
    subprocess.run(['wcc', *opts, SRC/'kernels.c'], cwd=folder, check=True)
    library = Path(os.environ['WATCOM'])/'lib286/dos/clibs.lib'
    link = subprocess.run(['wlink', 'format', 'raw', 'bin', 'option', 'quiet,nodefaultlibs,map=c.map',
                           'name', 'c.bin', 'file', 'kernels.obj', 'library', library],
                          cwd=folder, capture_output=True, text=True)
    if link.returncode:
        raise RuntimeError(link.stdout+link.stderr)
    match = re.search(r'^([0-9a-fA-F]+)[* ]+run_\s*$', (folder/'c.map').read_text(), re.M)
    return (folder/'c.bin').read_bytes(), int(match[1], 16)


def kernels(folder, case, wasm, include_c):
    for mode in ('-O0', '-Os', '-Oz', '-O2'):
        yield mode, node('emit86.js', wasm, mode), 0
    if include_c:
        for narrow in (False, True):
            yield 'C16' if narrow else 'C32', *watcom(folder, case, narrow)
    yield 'ASM', assemble(folder, 'hand.s', **{case.upper(): 1}), 0


def bounds_variants(case):
    # Same byte kernels on each page. Move only the three scratch bases.
    base = case.removesuffix('-high')
    if base == 'words':
        text = (SRC/'words.tw').read_bytes()
    else:
        src = ROOT/'examples' if base in ('sum', 'calls') else SRC
        text = (src/(base+'.tw')).read_bytes()
    if case.endswith('-high'):
        text = re.sub(rb'\b(255|256|257)\b', lambda m: str(65536+int(m[0])).encode(), text)
    wasm = node('twc.js', text)
    for options in [('-O2',), ('-O2', '--unchecked')]:
        yield ' '.join(options), wasm, node('emit86.js', wasm, *options), 0


def variants(folder, case, include_c, study):
    src = ROOT/'examples' if case in ('sum', 'calls') else SRC
    text = (src/(case+'.tw')).read_bytes()
    if not study:
        wasm = node('twc.js', text)
        for mode, raw, entry in kernels(folder, case, wasm, include_c):
            yield mode, wasm, raw, entry
        return
    # Change only odd(i) and its use in the loop. Keep the other calls.
    for inline in (False, True):
        for add in (False, True):
            body = text
            if inline:
                body = body[body.index(b'fn accumulate'):].replace(b'odd(i)', b'(i*2+1)')
            assert body.count(b'i*2') == 1
            if add:
                body = body.replace(b'i*2', b'i+i')
            wasm = node('twc.js', body)
            label = ('inline' if inline else 'call') + ('-add' if add else '-mul')
            yield label, wasm, node('emit86.js', wasm, '-Os'), 0


def build(out, include_c=True, study=False, bounds=False):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        cases = dict(CASES)
        if bounds:
            cases['words'] = 256
            for name in ('sieve', 'sort', 'words'):
                cases[name+'-high'] = cases[name]
        for case, n in cases.items():
            if study and case != 'calls':
                continue
            rows = bounds_variants(case) if bounds else variants(folder, case, include_c, study)
            for mode, wasm, raw, entry in rows:
                module = folder/'case.wasm'
                module.write_bytes(wasm)
                inputs = [1, 2, 13, n]
                references = [host(js(module), x, ZERO) for x in inputs]
                for x, (value, _) in zip(inputs, references):
                    assert value == answer(case, x)
                assert 0 <= entry < len(raw)
                image = b'\xe9'+struct.pack('<H', entry)+raw
                for x, ref in zip(inputs, references):
                    if xt(image, x, ZERO) != ref:
                        raise ValueError(f'{case} {mode} mismatch at {x}')
                expected = answer(case, n)
                timer = assemble(folder, 'timer.s', input=n, expected=expected, entry=entry)
                stem = f'B{len(records):02}'
                (out/(stem+'.COM')).write_bytes(timer+raw)
                records.append(dict(stem=stem, case=case, mode=mode, n=n, expected=expected,
                                    bytes=len(raw)))
                print(case, mode, len(raw), 'bytes verified')
    (out/'cases.json').write_text(json.dumps(records, indent=2)+'\n')


def smoke(folder):
    build(folder, include_c=False)
    check_timers(folder)


def check_timers(folder):
    """Exercise all portable COMs with synthetic BIOS ticks. Never use these for timing."""
    import unicorn as uc
    from unicorn import x86_const as reg

    for row in json.loads((folder/'cases.json').read_text()):
        data = (folder/(row['stem']+'.COM')).read_bytes()
        machine = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
        machine.mem_map(0x10000, 3*65536)
        machine.mem_write(0x10100, data)
        for segment in (reg.UC_X86_REG_CS, reg.UC_X86_REG_SS, reg.UC_X86_REG_DS, reg.UC_X86_REG_ES):
            machine.reg_write(segment, 0x1000)
        machine.reg_write(reg.UC_X86_REG_SP, 0xfffe)
        # First batch takes 20 ticks. Double its count and retain the following three.
        ticks = iter([65530, 14, 15, 55, 56, 95, 96, 136, 137, 178])
        output = []

        def interrupt(cpu, number, unused):
            if number == 0x1a:
                cpu.reg_write(reg.UC_X86_REG_DX, next(ticks))
                return
            assert number == 0x21
            if cpu.reg_read(reg.UC_X86_REG_AH) == 0x40:
                address = 16*cpu.reg_read(reg.UC_X86_REG_DS)+cpu.reg_read(reg.UC_X86_REG_DX)
                size = cpu.reg_read(reg.UC_X86_REG_CX)
                output.append(bytes(cpu.mem_read(address, size)))
                cpu.reg_write(reg.UC_X86_REG_AX, size)
                cpu.reg_write(reg.UC_X86_REG_EFLAGS, 2)
                return
            assert cpu.reg_read(reg.UC_X86_REG_AX) == 0x4c00
            output.append(b'exit')
            cpu.emu_stop()

        machine.hook_add(uc.UC_HOOK_INTR, interrupt)
        machine.emu_start(0x10100, 0x20000, count=20000000)
        assert output == [struct.pack('<5H', 2, 40, 39, 40, 41), b'exit'], row


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='portable correctness tests only')
    parser.add_argument('--calls', action='store_true', help='isolate multiplication and call costs')
    parser.add_argument('--bounds', action='store_true', help='E33 checked and unchecked pairs')
    args = parser.parse_args()
    if args.bounds:
        build(ROOT/'build/e33/timing', bounds=True)
    elif args.calls:
        build(ROOT/'build/e26/calls', study=True)
    elif args.check:
        with TemporaryDirectory() as folder:
            smoke(Path(folder))
    else:
        build(ROOT/'build/e26')
