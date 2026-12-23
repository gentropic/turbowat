"""E51 design probe using existing BOOT1 operations and checked emitters."""
import pytest
import unicorn as uc
from unicorn import x86_const as reg

from build18 import stage
from check import ROOT, TRAP, ZERO, xt
from test05 import host

pytestmark = pytest.mark.backend

RAW = b"""export fn run(i:i32) -> i32 {
    return load8(65534 + i)
}
"""
CHECKED = b"""export fn run(i:i32) -> i32 {
    let address = 131072
    if (i >= 0) & (i < 4) {
        address = 65534 + i
    }
    return load8(address)
}
"""


def run64(image, index, memory, *, limit=1000):
    """Call the trusted E22 System V image with a synthetic return address."""
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
    code, stack, data = 0x10000, 0x20000, 0x40000
    stop = code + len(image)
    cpu.mem_map(code, (len(image)+4095)&~4095)
    cpu.mem_write(code, image)
    cpu.mem_map(stack, 4096)
    cpu.mem_write(stack + 4088, stop.to_bytes(8, 'little'))
    cpu.mem_map(data, len(memory))
    cpu.mem_write(data, memory)
    cpu.reg_write(reg.UC_X86_REG_RSP, stack + 4088)
    cpu.reg_write(reg.UC_X86_REG_RDI, index)
    cpu.reg_write(reg.UC_X86_REG_RSI, data)
    cpu.emu_start(code, stop, count=limit)
    assert cpu.reg_read(reg.UC_X86_REG_RIP) == stop
    return cpu.reg_read(reg.UC_X86_REG_RAX), bytes(cpu.mem_read(data, len(memory)))


FOUR = CHECKED.replace(b'(i >= 0) & (i < 4)', b'!(i & -4)')


@pytest.mark.parametrize('source', [RAW, CHECKED, FOUR], ids=['raw', 'slice', 'four'])
def test_slice(tmp_path, source):
    wasm = stage('twc.js', source)
    module = tmp_path / 'read.wasm'
    module.write_bytes(wasm)
    dos = stage('emit86.js', wasm, '-O2')
    linux = stage('emit64.js', wasm)
    print(f'Wasm {len(wasm)}, 8086 {len(dos)}, x86-64 {len(linux)} bytes')
    memory = ZERO[:65533] + b'!ABCD?' + ZERO[65539:]
    for i in (-1, 0, 1, 2, 3, 4, 0x7fffffff, -0x80000000, -65534):
        address = (65534 + i) & 0xffffffff
        valid = address < len(memory) if source == RAW else 0 <= i < 4
        expected = (memory[address] if valid else TRAP, memory)
        arg = i & 0xffffffff
        assert host(['node', ROOT/'tools/runner.js', module], arg, memory) == expected
        assert xt(dos, arg, memory) == expected
        assert run64(linux, arg, memory) == expected
