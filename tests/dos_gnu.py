"""Independent Python and GNU reference for DOS packaging."""
import os
from bisect import bisect_right
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
def binutil(name):
    return os.getenv(name.upper(),name)

STACK = 1024

def cmd(args,wd,data=None):
    p=subprocess.run(args,cwd=wd,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if p.returncode: raise RuntimeError(p.stderr.decode())
    return p.stdout

def dos_image(host, data_bytes, code_bytes):
    n = len(host)+32
    ss = (len(host)+data_bytes+code_bytes)//16
    reserve = (data_bytes+code_bytes+STACK)//16
    return struct.pack('<14H4x', 0x5a4d, n%512, (n+511)//512, 0, 2, reserve, reserve,
                       ss, STACK, 0, 0, 0, 28, 0) + host


def mapped(folder, plan):
    wasm = folder/'near.wasm'
    packet = cmd(['node', ROOT/'tools/link.js', wasm, '256', 'grow', '--dos-kit'], folder, plan)
    mode, size, units, count = struct.unpack_from('<4I', packet)
    starts = struct.unpack_from(f'<{units}I', packet, 16)
    offsets = list(struct.unpack_from(f'<{count}i', packet, 16+4*units))
    raw = packet[16+4*(units+count):]
    if (mode != 67 or len(raw) != size or units != len(plan.splitlines())
            or starts[0] != 6):
        raise ValueError('unit map differs from the frontend plan')
    # The implicit entry takes the last bank. Other nonzero banks
    # precede their sites as negative records.
    extended = size > 65535
    calls = [(2, offsets.pop() if extended else 0)]
    records = iter(offsets)
    for offset in records:
        bank = 0
        if extended and offset < 0:
            bank = -offset
            offset = next(records)
        if not 0 <= bank <= 32767 or not calls[-1][0]+3 <= offset <= size-3:
            raise ValueError('invalid call map')
        calls.append((offset, bank))
    return raw, [0, *starts[2:], size], calls


def partition(raw, bounds, calls):
    resident = bounds[1]
    gates, patches, helpers = [], {}, set()
    for i in range(1, len(bounds)-1):
        gates.append(f'unit{i}: .word {bounds[i] & 65535}, {bounds[i+1]-bounds[i]}')
        if len(raw) > 65535:
            gates.append(f'.word {bounds[i] >> 16}')
        gates.extend([f'enter{i}: stc', f'jmp loadunit{i}', f'resume{i}: clc',
                      f'loadunit{i}: mov si,offset unit{i}', '.byte 0xe9', '.word load61-.-2'])
    for p, bank in calls:
        # A near call adds its displacement to the 16-bit IP, including
        # the entry call when the final overlay starts beyond 32 KiB.
        target = (p+3+struct.unpack_from('<h', raw, p+1)[0]) & 0xffff
        target += bank << 16
        if raw[p] != 0xe8 or not 0 <= target < len(raw):
            raise ValueError('invalid call map')
        caller = bisect_right(bounds, p)-1
        callee = bisect_right(bounds, target)-1
        if caller == callee:
            continue
        site = p-bounds[caller]+resident if caller else p
        if not callee:
            patches[p] = ('raw', target-site-3)
            continue
        if raw[target] == 0x5e:
            # Dense helpers pop SI and jump through it. The short jump
            # immediately before each helper gives its complete length.
            code = raw[target:target+raw[target-1]]
            if raw[target-2]!=0xeb or code[-2:]!=b'\xff\xe6':
                raise ValueError('unknown cross-unit dense helper')
            name = f'helper{target}'
            if target not in helpers:
                gates.append(f'{name}: .byte '+','.join(map(str, code)))
                helpers.add(target)
        else:
            if raw[target:target+3] != b'\x55\x89\xe5':
                raise ValueError('expected a function entry')
            name = f'gate{p}'
            gates.extend([f'{name}: call enter{callee}',
                          f'.word raw+{resident+target-bounds[callee]}'])
            if caller:
                gates.extend([f'call resume{caller}', f'.word raw+{site+3}'])
            else:
                gates.append(f'jmp raw+{site+3}')
        patches[p] = (name, -site-3)
    return '\n'.join(gates)+'\n', patches


def pack(folder, raw, bounds, calls):
    gates, patches = partition(raw, bounds, calls)
    capacity = (bounds[1]+max(b-a for a,b in zip(bounds[1:], bounds[2:]))+15)&~15
    defs = dict(tool=ord('C'), base=2896, slot=1296, capacity=capacity, imports=1,
                packed=1, wide=1, named=1, application_tools=1, overlays=1, resident=bounds[1])
    if len(raw) > 65535:
        defs['extended_offsets'] = 1
    data_bytes = 1632
    defs.update(records=1, paged=1, segmented=1, base=1472)
    host, symbols = assemble(defs, gates)
    assert symbols['raw'] == len(host)
    image = bytearray(raw)
    for p,(symbol,delta) in patches.items():
        struct.pack_into('<h', image, p+1, symbols[symbol]-len(host)+delta)
    (folder/'AWC.EXE').write_bytes(dos_image(host, data_bytes, capacity))
    (folder/'AWC.BIN').write_bytes(image)
    return capacity


def assemble(defs, gates=''):
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd/'gates.s').write_text(gates, encoding='ascii')
        ad = ROOT/'runtime/dos'
        opts = [arg for k,v in defs.items() for arg in ('--defsym',f'{k}={v}')]
        cmd([binutil('as'), '--32', '--divide', '-I', ad, *opts, ad/'loader.s', '-o', 'host.o'], wd)
        cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0',
             '-e', '0', 'host.o', '-o', 'host.bin'], wd)
        host = (wd/'host.bin').read_bytes()
        symbols = {n:int(a,16) for a,_,n in (l.split() for l in
                   cmd([binutil('nm'),'host.o'], wd).decode().splitlines())}
    return host, symbols


def build(folder):
    folder = folder.resolve()
    subprocess.run(['node', ROOT/'tw.js','build',folder], check=True)
    plan = (folder/'units.lst').read_bytes()
    raw, bounds, calls = mapped(folder, plan)
    slot = pack(folder, raw, bounds, calls)
    capacity = ((folder/'TWE.BIN').stat().st_size+16)&~15
    host, _ = assemble(dict(tool=ord('E'), base=1232, slot=1216, capacity=capacity,
                            wide69=1, image_path=1, records=1))
    (folder/'TWE.EXE').write_bytes(dos_image(host, 2288, capacity))
    for key in ('AWC','TWE'):
        exe = (folder/(key+'.EXE')).read_bytes()
        if 256+len(exe)-32+16*struct.unpack_from('<H',exe,10)[0] > 23504:
            raise ValueError(key+' exceeds DOS 2 process budget')
    return bounds, slot


if __name__ == '__main__':
    print(build(ROOT/'build/dos-gnu'))
