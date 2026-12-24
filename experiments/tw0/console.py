"""Boot a trusted TW0 monitor and attach a byte terminal on port zero."""
import argparse
from io import BytesIO
from pathlib import Path
import struct
import sys

import unicorn as uc
from unicorn import x86_const as x86

CORE, MONITOR, DATA, TOP = 0x10000, 0x20000, 0x100000, 0x200000
TOOLS = 327680


def boot(folder, stdin, stdout, timeout=0, preload=b''):
    core, monitor, compiler, translator = (
        (folder/name).read_bytes() for name in
        ('core.bin', 'console.tw0', 'bridge.tw0', 'translate.tw0'))
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_32)
    cpu.mem_map(CORE, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_write(CORE, core)
    cpu.mem_map(MONITOR, 65536, uc.UC_PROT_READ)
    cpu.mem_write(MONITOR, monitor)
    rw = uc.UC_PROT_READ | uc.UC_PROT_WRITE
    cpu.mem_map(DATA, TOOLS, rw)
    rom = compiler+translator
    cpu.mem_map(DATA+TOOLS, (len(rom)+4095)&-4096, uc.UC_PROT_READ)
    cpu.mem_write(DATA+TOOLS, rom)
    cpu.mem_map(TOP-65536, 65536, rw)
    # STOP on the outermost image returns to a zero PC and halts.
    cpu.mem_write(TOP-12, struct.pack('<III', len(compiler), 0, 0))
    for reg, value in [('EBX', CORE+2), ('ESI', MONITOR), ('EDI', DATA), ('ESP', TOP-12)]:
        cpu.reg_write(getattr(x86, 'UC_X86_REG_'+reg), value)

    initial = BytesIO(preload)

    def rx(machine, port, width, context):
        b = initial.read(1)
        if b:
            return b[0]
        stdout.flush()
        b = stdin.read(1)
        return b[0] if b else 0xffffffff

    def tx(machine, port, width, value, context):
        stdout.write(bytes([value]))
        if value == 10:
            stdout.flush()

    cpu.hook_add(uc.UC_HOOK_INSN, rx, None, 1, 0, x86.UC_X86_INS_IN)
    cpu.hook_add(uc.UC_HOOK_INSN, tx, None, 1, 0, x86.UC_X86_INS_OUT)
    cpu.emu_start(CORE, CORE+len(core), timeout=timeout)
    stdout.flush()
    if (cpu.reg_read(x86.UC_X86_REG_EIP) != CORE+core.index(b'\xf4', 2+core[2])+1 or
            cpu.reg_read(x86.UC_X86_REG_ESP) != TOP or cpu.reg_read(x86.UC_X86_REG_ECX)):
        raise RuntimeError('monitor did not exit cleanly')
    return cpu


def terminal_source(source):
    # Send the same terminal input as a human, then collect the guest's
    # published bytes. The monitor invokes both tools inside the VM.
    source = source.replace(b'\r\n', b'\n')
    if any(b in source for b in (b'\r', b'\x08', b'\x7f')) or any(
            line.startswith(b':') for line in source.split(b'\n')):
        raise ValueError('source contains terminal controls or a command line')
    if source and not source.endswith(b'\n'):
        source += b'\n'
    if len(source) > 61440:
        raise ValueError('source exceeds the monitor buffer')
    return source


def compile_source(folder, source):
    source = terminal_source(source)
    output = BytesIO()
    cpu = boot(folder, BytesIO(source+b':build\n:quit\n'), output, timeout=60_000_000)
    n, k = struct.unpack('<II', cpu.mem_read(DATA+32, 8))
    if not (0 < n <= 61440 and 0 < k <= 65536):
        raise ValueError(output.getvalue().splitlines()[-2].split(b'> ')[-1].decode('ascii'))
    return (bytes(cpu.mem_read(DATA+69632, n)), bytes(cpu.mem_read(DATA+131072, k)))


def rebuild(folder, dest):
    here = Path(__file__).resolve().parent
    images = {'core.bin': (folder/'core.bin').read_bytes()}
    for path in [here.parents[1]/'bootstrap/bridge.tw', here/'translate.tw', here/'console.tw']:
        wasm, image = compile_source(folder, path.read_bytes())
        name = path.stem+'.tw0'
        if image != (folder/name).read_bytes():
            raise ValueError('guest rebuild differs for '+name)
        images[name] = image
        images[path.stem+'.wasm'] = wasm
        print(name, len(image), 'identical bytes')
    dest.mkdir(parents=True)
    for name, image in images.items():
        (dest/name).write_bytes(image)
    output = BytesIO()
    boot(dest, BytesIO(b'export fn run(n:i32) -> i32 { return n*2 }\n:run 21\n:quit\n'),
         output, timeout=60_000_000)
    if not output.getvalue().endswith(b'= 42\n> '):
        raise RuntimeError('rebuilt monitor smoke test failed')
    print('Rebuilt console booted and returned 42')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='trusted kit from build_console.py')
    parser.add_argument('--load', type=Path, metavar='FILE', help='start with a trusted source file')
    parser.add_argument('--save', type=Path, metavar='NEW_FILE', help='save source on clean exit')
    parser.add_argument('--emit', type=Path, metavar='NEW_DIR',
                        help='compile --load to Wasm and TW0 and exit')
    parser.add_argument('--rebuild', type=Path, metavar='NEW_DIR',
                        help='rebuild and compare the three guest images, then boot them')
    args = parser.parse_args()
    if args.rebuild and (args.load or args.save or args.emit):
        parser.error('--rebuild runs in a separate session')
    if args.emit and (not args.load or args.save):
        parser.error('use --emit with --load alone')
    try:
        if args.rebuild:
            rebuild(args.folder, args.rebuild)
        elif args.emit:
            wasm, image = compile_source(args.folder, args.load.read_bytes())
            args.emit.mkdir(parents=True)
            (args.emit/(args.load.stem+'.wasm')).write_bytes(wasm)
            (args.emit/(args.load.stem+'.tw0')).write_bytes(image)
        else:
            if args.save and args.save.exists():
                parser.error('--save needs a new filename')
            preload = terminal_source(args.load.read_bytes()) if args.load else b''
            cpu = boot(args.folder, sys.stdin.buffer, sys.stdout.buffer, preload=preload)
            if args.save:
                n, = struct.unpack('<I', cpu.mem_read(DATA+40, 4))
                if n > 61440:
                    raise ValueError('invalid source length')
                with args.save.open('xb') as f:
                    f.write(cpu.mem_read(DATA+4096, n))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        sys.exit(130)
