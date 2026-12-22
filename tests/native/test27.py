"""Run trusted -O2 output against V8, including the optimizer compiling itself."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

from check import ROOT, MASK, xt
from roundtrip import leb
from test05 import host, input_memory, js
from test07 import wrap
from test08 import node
from test09 import MEM, EDGES, fixtures as memory_cases
from test10 import fixtures as calls


def cases():
    # Combine independent results in memory so a later op cannot mask a mistake.
    stores = bytearray()
    def save(code):
        stores.extend(b'\x41'+leb(len(stores), True)+code+b'\x36\x02\x00')

    def const(value):
        return b'\x41'+leb(value, True)

    get = b'\x20\x00'
    for x in (-2147483648, -65537, -1, 0, 1, 2, 3, 4, 8, 16, 32, 65535, 65536, 2147483647):
        for op in (b'\x6a', b'\x6b', b'\x6c'):
            save(get+const(x)+op)
            save(const(2147483647)+const(x)+op)
            save(get+const(1)+const(x)+op+b'\x6a')
    save(bytes.fromhex('4101 4102 4103 6b 6c'))
    save(bytes.fromhex('2000 4182808000 6c'))
    save(bytes.fromhex('2000 4101 6a 4102 6c'))
    # A cached value below a fused increment, a spill, and a consumed top.
    save(bytes.fromhex('2000 2000 4101 6a 2100 2000 6b'))
    save(bytes.fromhex('2000 4102 4103 4104 6a 6a 6b'))
    save(bytes.fromhex('2000 2000 4102 6c 2100 4103 6a'))
    # Carry, borrow and operand order with stacked and register left values.
    for op in (b'\x6a', b'\x6b'):
        save(get+get+op)
        for x in (1, 65535, 65536, -1, 0x7fffffff, -0x80000000):
            save(const(x)+get+op)
            save(get+const(x)+op+get+op)
    yield 'arithmetic', wrap(bytes(stores)+get), EDGES
    yield 'checked load times zero', wrap(bytes.fromhex('2000 280200 4100 6c')), EDGES
    yield 'side effect times zero', node('twc.js', b"""
        fn touch(x:i32)->i32 { store32(32,x) return x }
        export fn run(n:i32)->i32 { return touch(n)*0 }
    """), EDGES
    yield 'live across calls', node('twc.js', b"""
        fn one()->i32 { return 1 }
        fn twice(x:i32)->i32 { x = x+x return x }
        export fn run(n:i32)->i32 { return n-(one()+twice(n)) }
    """), EDGES
    # The two pages normally repeat every 256 bytes. Make a write observable
    # in only one page, then check both the result and all of linear memory.
    yield 'byte pages', node('twc.js', b"""
        export fn run(n:i32)->i32 {
            store8(n,load8(37)+256)
            return load8(n)*256+load8(n^65536)
        }
    """), [0, 65535, 65536, 131071, 131072, -1]
    # Preserve an older result under a literal address and a folded value.
    yield 'literal pair over live top', wrap(bytes.fromhex(
        '2000 4104 41ff01 4102 6a 3a0000 4104 2d0000 6a')), EDGES
    yield 'stack address', wrap(bytes.fromhex(
        '2000 4100 2100 4101 3a0000 2000')), EDGES
    for x in (-1, 0, 1, 256, 0x12345678):
        for offset in (0, 1, 65536, 131071):
            arg = bytes([0])+leb(offset)
            code = get+const(x)+bytes([58])+arg+get+bytes([45])+arg
            yield f'store8 {x}+{offset}', wrap(code), [0, 65535, 65536, 131071, 131072, -1]
    # One iteration at most. Test a branch, a loop and a Boolean value
    # with the same comparison, including signed subtraction overflow.
    for op, stop in [('==', 0), ('!=', 1), ('<', 1), ('>', 1), ('<=', 2), ('>=', 0)]:
        yield 'direct '+op, node('twc.js', f"""
            export fn run(n:i32)->i32 {{
                let x = n
                let v = 0
                if n {op} 1 {{ v = 8 }} else {{ v = 16 }}
                while x {op} 1 {{ v = v+4 x = {stop} }}
                if n {op} -1 {{ v = v+2 }}
                return v+!(n {op} 1)
            }}
        """.encode()), EDGES+[2, -2, 65537, -65535]
    # A direct condition still needs a near jump past a large body.
    far = '02400340 2000 4100 4a 450d01 '+'20002100'*2800+'41002100 0c00 0b0b 2000'
    yield 'direct far loop', wrap(bytes.fromhex(far)), [-1, 0, 1]
    # Keep flags, increments and different BP displacements in the same chain.
    yield 'local arithmetic', node('twc.js', b"""
        fn mix(a:i32,b:i32)->i32 {
            let x = a
            let y = b
            x = x+y
            y = y+1
            a = (x<y)-a
            return x-y+a-b
        }
        export fn run(n:i32)->i32 { return mix(n,65535) }
    """), EDGES
    yield 'last local', wrap(bytes.fromhex('2000 2117 4101 2017 6b'),
                             bytes([1,23,127])), EDGES
    yield from memory_cases()
    for name, wasm in calls():
        yield name, wasm, [0, 12, -1]


def test(work):
    subprocess.run(['node', ROOT/'tools/build11.js', '-O2', work], check=True)
    emitter = work/'emit86.wasm'
    program = work/'case.wasm'
    for label, wasm, inputs in cases():
        raw = node('emit86.js', wasm, '-O2', emitter)
        program.write_bytes(wasm)
        for n in inputs:
            assert xt(raw, n & MASK, MEM) == host(js(program), n, MEM), (label, n)
    for name, folder in [('module','frontend'), ('emit86','backend'), ('pack86','backend')]:
        source = (ROOT/f'src/{folder}/{name}.tw').read_bytes()
        wasm = (work/f'{name}.wasm').read_bytes()
        raw = (work/f'{name}.bin').read_bytes()
        exe = (work/('TW'+{'module':'C','emit86':'E','pack86':'P'}[name]+'.EXE')).read_bytes()
        for tool, data, expected in [('module',source,wasm), ('emit86',wasm,raw), ('pack86',raw,exe)]:
            mem = bytearray(input_memory(data))
            if tool == 'emit86':
                mem[12:16] = (0x4f540000).to_bytes(4, 'little')
                mem[36:40] = b'\x03-O2'
            result = xt((work/f'{tool}.bin').read_bytes(), len(data), bytes(mem))
            assert result == host(js(work/f'{tool}.wasm'), len(data), mem), (name,tool)
            size, after = result
            assert size == len(expected) and after[65536:65536+size] == expected, (name,tool)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as tmp:
        test(Path(tmp))
