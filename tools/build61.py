"""E61. Partition the E60 near compiler on the staging host."""
from bisect import bisect_right
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from build import ROOT, binutil, cmd
from build18 import dos_image, stage
from build60 import frontend, linker, units


def mapped(folder, plan, *, source=linker):
    # Report unit boundaries and every near call, including shared dense
    # operations. The six-byte entry wrapper has a separate call at +2.
    src = source().decode()
    if src.count('z = put(0xe8)') != 2:
        raise ValueError('unexpected near call emitter')
    src = src.replace('z = put(0xe8)', 'z = write(-1,load32(20))\n        z = put(0xe8)')
    src = src.replace('z = name(n)\n        z = expect(10)',
                      'z = write(-2,load32(20))\n        z = name(n)\n        z = expect(10)')
    wasm = folder/'MAP.WAS'
    wasm.write_bytes(stage('twc.js', src.encode(), ROOT/'bootstrap/module.wasm'))
    r = subprocess.run(['node', ROOT/'tests/backend/files42.js', wasm, '256', '65535', 'map61'],
                       input=plan, cwd=folder, capture_output=True, check=True)
    rows = [tuple(map(int, l.split())) for l in r.stderr.splitlines() if l.startswith(b'-')]
    starts = [p for k,p in rows if k == -2]
    if len(starts) != 5 or starts[0] != 6:
        raise ValueError('expected five E60 units')
    return r.stdout, [0, *starts[2:], len(r.stdout)], [2]+[p for k,p in rows if k == -1]


def partition(raw, bounds, calls):
    resident = bounds[1]
    gates, patches, helpers = [], {}, set()
    for i in range(1, len(bounds)-1):
        gates.append(f'unit{i}: .word {bounds[i]}, {bounds[i+1]-bounds[i]}')
    for p in calls:
        target = p+3+struct.unpack_from('<h', raw, p+1)[0]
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
            gates.extend([f'{name}: pop si', f'mov si,offset unit{callee}', 'call load61',
                          f'call raw+{resident+target-bounds[callee]}'])
            if caller:
                gates.extend([f'mov si,offset unit{caller}', 'call load61'])
            gates.append(f'jmp raw+{site+3}')
        patches[p] = (name, -site-3)
    return '\n'.join(gates)+'\n', patches


def pack(folder, raw, bounds, calls, *, records=None):
    gates, patches = partition(raw, bounds, calls)
    capacity = (bounds[1]+max(b-a for a,b in zip(bounds[1:], bounds[2:]))+15)&~15
    defs = dict(tool=ord('C'), base=2896, slot=1296, capacity=capacity, imports=1,
                packed=1, wide=1, named=1, application_tools=1, overlays=1, resident=bounds[1])
    data_bytes = 3072
    if records is not None:
        defs['records'] = 1
        if records == 'disk':
            defs.update(paged=1, base=1472)
            data_bytes = 1632
        elif records != 'resident':
            raise ValueError('unknown record store')
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd/'gates.s').write_text(gates, encoding='ascii')
        ad = ROOT/'src/adapters'
        opts = [arg for k,v in defs.items() for arg in ('--defsym',f'{k}={v}')]
        cmd([binutil('as'), '--32', '--divide', '-I', ad, *opts, ad/'small18.s', '-o', 'host.o'], wd)
        cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0',
             '-e', '0', 'host.o', '-o', 'host.bin'], wd)
        host = (wd/'host.bin').read_bytes()
        symbols = {n:int(a,16) for a,_,n in (l.split() for l in
                   cmd([binutil('nm'),'host.o'], wd).decode().splitlines())}
    assert symbols['raw'] == len(host)
    image = bytearray(raw)
    for p,(symbol,delta) in patches.items():
        struct.pack_into('<h', image, p+1, symbols[symbol]-len(host)+delta)
    (folder/'AWC.EXE').write_bytes(dos_image(host, data_bytes, capacity))
    (folder/'AWC.BIN').write_bytes(image)
    return capacity


def build(folder, *, paired=False, source=None, records=None, near=linker):
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    modules = dict(units(frontend() if source is None else source))
    plan = ('\r\n'.join(modules)+'\r\n').encode()
    for name,src in modules.items():
        (folder/(name+'.TW')).write_bytes(src)
        (folder/(name+'.WAS')).write_bytes(stage('twc.js', src))
    raw, bounds, calls = mapped(folder, plan, source=near)
    if paired:
        # Keep EXPR and STMT together so parsing a statement can call the
        # expression parser repeatedly without replacing the window.
        del bounds[2]
    capacity = pack(folder, raw, bounds, calls, records=records)
    return raw, bounds, capacity


if __name__ == '__main__':
    raw, bounds, capacity = build(ROOT/'build/e61')
    print('E61', len(raw), bounds, capacity)
