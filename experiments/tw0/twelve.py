"""Two-pass assembler and flat boot image builder for the 12-op TW0 port."""
import argparse
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
OPS = 'load8 store8 mov const add sub and xor shr jmp jz jneg'.split()
REGS = 'z one four ip sp fp base x y t a v b k lr u'.split()
SIZE = 512 * 1024
MONITOR = 0x4000
DATA = 0x10000
TOOLS = DATA + 327680


def assemble(source, ops=OPS):
    labels = {}
    code = bytearray()
    refs = []
    for line, text in enumerate(source.splitlines(), 1):
        words = text.partition('#')[0].split()
        if not words:
            continue
        if len(words) == 1 and words[0].endswith(':'):
            label = words[0][:-1]
            if not label.isidentifier() or label in labels:
                raise ValueError(f'line {line}: invalid or repeated label')
            labels[label] = len(code)
            continue
        try:
            op = ops.index(words[0])
            if len(words) != (2 if op in (8, 9) else 3):
                raise ValueError('bad operand count')
            code.append(op*16 + REGS.index(words[1]))
            if op in (3, 10, 11):
                width = 4 if op == 3 else 2
                refs.append((len(code), width, words[2], line))
                code.extend(bytes(width))
            elif op not in (8, 9):
                code.append(REGS.index(words[2]))
        except ValueError as exc:
            raise ValueError(f'line {line}: {exc}') from exc
    for at, width, token, line in refs:
        try:
            value = labels[token] if token in labels else int(token, 0)
            code[at:at+width] = value.to_bytes(width, 'little', signed=value < 0 and width == 4)
        except (ValueError, OverflowError) as exc:
            raise ValueError(f'line {line}: bad immediate {token}') from exc
    return bytes(code)


def image(kit, core):
    monitor, compiler, translator = [(kit/(name+'.tw0')).read_bytes()
                                     for name in ('console', 'bridge', 'translate')]
    ram = bytearray(SIZE)
    for start, end, data in [(0, MONITOR, core), (MONITOR, DATA, monitor),
                             (TOOLS, SIZE-12, compiler+translator)]:
        if not 0 < len(data) <= end-start:
            raise ValueError(f'image does not fit at {start:#x}')
        ram[start:start+len(data)] = data
    struct.pack_into('<III', ram, SIZE-12, len(compiler), 0, 0)
    return ram


def diagnostic(core):
    # Standalone TW0 code. All 26 opcodes, no compiler or translator.
    # CALL +1, STOP, ENTER 1, save the argument into local -1.
    code = bytearray([20, 1, 0, 0, 0, 0, 56, 21, 194, 54, 3])

    def lit(word):
        return bytes([1]) + struct.pack('<I', word)

    low, high = lit(0x80000000), lit(0x7fffffff)
    # Every expression writes one result to an unaligned word.
    expressions = [
        bytes([54, 2]),                    # full GET
        high + bytes([56, 8]),             # wrap through sign bit
        bytes([55, 56, 9]),                # subtract
        bytes([52, 62, 10]),               # -3 times 7
        bytes([61, 58, 11]), bytes([61, 58, 12]), bytes([61, 58, 13]),
        low + bytes([118, 14]),            # SAR by 63 masks to 31
        bytes([55, 15]),
        low + high + bytes([16]), high + low + bytes([17]),
        bytes([56, 4]),                    # load word at 1
        bytes([126, 54, 7, 126, 5]),       # write/read byte at 71
        bytes([55, 19, 1, 0, 0, 0, 0, 18, 1, 0, 0, 0, 0, 97]),
        lit(128) + lit(256) + bytes([59, 96, 25]),  # child(41)
        bytes([23, 24]), bytes([23])       # echo Z, then read EOF
    ]
    for i, expression in enumerate(expressions):
        code.extend(lit(1+4*i) + expression + bytes([6]))
    code.extend([55, 56, 22])  # return zero, one argument
    ram = bytearray(SIZE)
    ram[:len(core)] = core
    ram[MONITOR:MONITOR+len(code)] = code
    struct.pack_into('<I', ram, SIZE-12, 0x12345678)
    # Add the child's cleared word at offset zero and one to the argument.
    ram[DATA+128:DATA+134] = bytes([55, 4, 8, 56, 8, 0])
    ram[DATA+256:DATA+260] = b'xxxx'
    return code, ram


def verify(cpu, core, kit, dest, count=12):
    def run(boot, text):
        with TemporaryDirectory() as tmp:
            src, dump = Path(tmp)/'boot.img', Path(tmp)/'after.img'
            src.write_bytes(boot)
            p = subprocess.run([cpu, src, dump], input=text, capture_output=True, timeout=120)
            if p.returncode or f', {count} opcodes'.encode() not in p.stderr:
                raise RuntimeError(p.stderr.decode())
            print(p.stderr.decode().strip())
            return p.stdout, dump.read_bytes()[DATA:]

    _, probe = diagnostic(core)
    output, data = run(probe, b'Z')
    expected = (0x12345678, -2147483648, -1, -21, 2, 7, 5, -1, 1, 1, 1,
                0x12345678, 255, 42, 42, 90, -1)
    if output != b'Z' or struct.unpack_from('<17i', data, 1) != expected:
        raise ValueError('TW0 diagnostic failed')
    print('Diagnostic passed')
    dest.mkdir(parents=True)
    for generation in ('second', 'third'):
        boot = image(kit, core)
        child = dest/generation
        child.mkdir()
        for path in (HERE.parents[1]/'bootstrap/bridge.tw', HERE/'translate.tw', HERE/'console.tw'):
            text = path.read_bytes().replace(b'\r\n', b'\n')
            output, ram = run(boot, text.rstrip(b'\n')+b'\n:build\n:quit\n')
            n, k = struct.unpack_from('<II', ram, 32)
            name = path.stem+'.tw0'
            if not (0 < n <= 61440 and 0 < k <= 65536):
                raise ValueError(output[-120:])
            wasm, program = ram[69632:69632+n], ram[131072:131072+k]
            if program != (kit/name).read_bytes():
                raise ValueError(name+' differs')
            (child/name).write_bytes(program)
            (child/(path.stem+'.wasm')).write_bytes(wasm)
            print(generation, name, k, 'identical bytes')
        kit = child
    final = image(kit, core)
    output, _ = run(final, b'export fn run(n:i32) -> i32 { return n*2 }\n:run 21\n:quit\n')
    if not output.endswith(b'= 42\n> '):
        raise ValueError(output[-120:])
    (dest/'rebuilt.img').write_bytes(final)
    print('Third kit booted and returned 42')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--verify', type=Path, metavar='CPU',
                        help='run diagnostics and two guest rebuilds with this emulator')
    parser.add_argument('--ops', type=int, choices=(4, 12, 16), default=12)
    args = parser.parse_args()
    source = (HERE/('port12.asm' if args.ops == 12 else 'port16.asm')).read_text()
    ops = OPS
    if args.ops == 4:
        from four import lower
        source = lower(source)
    if args.ops == 16:
        ops = OPS + 'load32 store32 pop push'.split()
    core = assemble(source, ops)
    if args.ops == 16 and len(core) > 512:
        raise ValueError('sixteen-op interpreter exceeds one 512-byte sector')
    boot = image(args.kit, core)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.ops == 4:
        (args.output/'port4.asm').write_bytes(source.encode())
    (args.output/f'core{args.ops}.bin').write_bytes(core)
    if args.ops == 16:
        (args.output/'core16.sector').write_bytes(core.ljust(512, b'\0'))
    (args.output/'boot.img').write_bytes(boot)
    code, probe = diagnostic(core)
    (args.output/'diagnostic.tw0').write_bytes(code)
    (args.output/'diagnostic.img').write_bytes(probe)
    print(len(core), 'interpreter bytes,', len(boot), 'bytes of initialized RAM')
    if args.verify:
        verify(args.verify.resolve(), core, args.kit, args.output/'verification', args.ops)
