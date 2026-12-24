"""Measure TW0 against the independent Wasm engine. Trusted input only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import unicorn as uc
from unicorn import x86_const as x86

from lower import PROFILES, lower

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CORE, CODE, DATA, TOP = 0x10000, 0x20000, 0x100000, 0x200000


def assemble(profile, stats=False):
    with TemporaryDirectory() as tmp:
        flags = ['--defsym', profile+'=1']
        if stats:
            flags += ['--defsym', 'stats=1']
        subprocess.run([os.getenv('AS', 'as'), '--32', *flags, HERE/'core.s',
                        '-o', 'core.o'], cwd=tmp, check=True)
        subprocess.run([os.getenv('LD', 'ld'), '-m', 'elf_i386', '--oformat', 'binary',
                        '-Ttext', '0', '-e', '0', 'core.o', '-o', 'core.bin'], cwd=tmp, check=True)
        return (Path(tmp)/'core.bin').read_bytes()


def execute(core, code, source, *, console=False):
    if len(source) > 65536-4096:
        raise ValueError("source exceeds frozen filter input")
    m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
    if core[:1] != b'\xeb' or not 0 < len(code) <= DATA-CODE-4096:
        raise ValueError('invalid entry or image outside test harness mapping')
    m.mem_map(CORE, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CORE, core)
    m.mem_map(CODE, (len(code)+4095)&-4096, uc.UC_PROT_READ)
    m.mem_write(CODE, code)
    rw = uc.UC_PROT_READ | uc.UC_PROT_WRITE
    # The counters live outside the two Wasm pages. Only the probe writes them.
    m.mem_map(DATA-4096, 4096+131072, rw)
    m.mem_write(DATA-8, struct.pack('<I', TOP))
    m.mem_write(DATA, struct.pack('<III', 4096, 65536, 65536))
    m.mem_write(DATA+4096, source)
    m.mem_map(TOP-65536, 65536, rw)
    sp = TOP-(12 if console else 4)
    m.mem_write(sp, struct.pack('<I', len(source)))
    for reg, value in [('EBX',CORE+2), ('ESI',CODE), ('EDI',DATA), ('ESP',sp)]:
        m.reg_write(getattr(x86, 'UC_X86_REG_'+reg), value)
    m.emu_start(CORE, CORE+len(core), timeout=60_000_000)
    if m.reg_read(x86.UC_X86_REG_EIP) != CORE+core.index(b'\xf4', 2+core[2])+1 or m.reg_read(x86.UC_X86_REG_ESP) != TOP:
        raise RuntimeError("did not halt with one result")
    n = m.reg_read(x86.UC_X86_REG_ECX)
    if not 0 < n <= 65536:
        raise RuntimeError(f"guest returned {n}")
    low, steps = struct.unpack('<II', m.mem_read(DATA-8, 8))
    return bytes(m.mem_read(DATA+65536, n)), steps, TOP-low


def reference(wasm, source):
    return subprocess.check_output(['node','-e', """
        const fs = require('fs');
        const {filter} = require('./compiler');
        process.stdout.write(filter(fs.readFileSync(0), fs.readFileSync(process.argv[1])));
    """, source], cwd=ROOT, input=wasm)


def trial(profile, out=None):
    core, probe = assemble(profile), assemble(profile, True)
    checkpoints = json.loads((ROOT/'tests/checkpoint.json').read_text())
    seed = (ROOT/'bootstrap/module.wasm').read_bytes()
    code = lower(seed, profile)
    print(profile, end=' ')
    print(len(core), 'core bytes,', len(seed), 'Wasm bytes,', len(code), 'TW0 bytes')

    def compare(image, wasm, src):
        source = src.read_bytes()
        result, steps, stack = execute(probe, image, source)
        if result != execute(core, image, source)[0] or result != reference(wasm, src):
            raise AssertionError(src)
        print(src.relative_to(ROOT), len(result), 'identical bytes,', steps, 'steps,', stack, 'stack bytes', flush=True)
        return result

    if compare(code, seed, ROOT/'bootstrap/module.tw') != seed:
        raise AssertionError("seed failed to reproduce itself")
    bridge = compare(code, seed, ROOT/'bootstrap/bridge.tw')
    image = lower(bridge, profile)
    print(len(image), 'bridge TW0 bytes')
    for line in (ROOT/'tools/twc.units').read_text().splitlines():
        unit, source = line.split('=')
        module = compare(image, bridge, ROOT/source)
        if hashlib.sha256(module).hexdigest() != checkpoints[unit+'.WAS']:
            raise AssertionError(unit)
        if unit == 'MODULE':
            break
    else:
        raise ValueError("missing MODULE")
    if out:
        dest = out/profile
        dest.mkdir(parents=True, exist_ok=True)
        (dest/'core.bin').write_bytes(core)
        with (dest/'core.txt').open('w', encoding='ascii') as listing:
            print('Offset  Bytes                                            Sum8', file=listing)
            for i in range(0, len(core), 16):
                row = core[i:i+16]
                print(f"{i:04X}    {row.hex(' ').upper():47}  {sum(row)&255:02X}", file=listing)
        (dest/'module.tw0').write_bytes(code)
        (dest/'bridge.tw0').write_bytes(image)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=(*PROFILES, 'all'), default='base', nargs='?')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    for profile in PROFILES if args.profile == 'all' else [args.profile]:
        trial(profile, args.out)
