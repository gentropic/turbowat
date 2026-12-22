"""Trace trusted 8086 filters against Node's Wasm outputs. One byte per access."""
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import ROOT, xt
from test05 import host, input_memory, js

SRC, OUT = 4096, 65536
TOOLS = [('module', 'src/frontend', 'TWC.EXE'), ('emit86', 'src/backend', 'TWE.EXE'),
         ('pack86', 'src/backend', 'TWP.EXE'), ('calls', 'examples', None)]


class Trace:
    def __init__(self, tool, n, flag):
        self.tool = tool
        self.n = n
        self.reserved = {'module': 2624, 'emit86': 592 if flag == '-Oz' else 436,
                         'pack86': 12}[tool]
        self.scratch = set()
        self.front = self.window = self.gap = self.rereads = 0
        self.high = self.span = self.reads = self.rewrites = self.late = 0
        self.before_move = self.without_entry = 0
        self.written = bytearray(65535)
        self.global_names = self.local_names = self.peak_names = 0

    def __call__(self, addr, size, write, value):
        # The baseline, compact and dense guest memory sequences all use
        # byte instructions, including for each of the four bytes of an i32.
        if size != 1:
            raise ValueError(f'unexpected access width {size}')
        if 0 <= addr < self.reserved:
            self.scratch.add(addr)
            if write and self.tool == 'module':
                # Source-level name slots start with a length. A new
                # function resets the local count, leaving stale spellings.
                if addr == 12 and value == 0:
                    self.local_names = 0
                elif 32 <= addr < 800 and addr % 32 == 0:
                    self.local_names += value + 1
                elif 960 <= addr < 2496 and addr % 32 == 0:
                    self.global_names += value + 1
                self.peak_names = max(self.peak_names, self.local_names + self.global_names)
        elif SRC <= addr < SRC+self.n and not write:
            i = addr-SRC
            self.gap = max(self.gap, i-self.front)
            self.rereads += i < self.front
            self.front = max(self.front, i+1)
            self.window = max(self.window, self.front-i)
        elif OUT <= addr < OUT+len(self.written):
            i = addr-OUT
            if write:
                self.rewrites += self.written[i]
                self.late += i < self.high and not self.written[i]
                self.written[i] = 1
            else:
                if not self.written[i]:
                    raise ValueError('read of unwritten output')
                self.reads += 1
            self.high = max(self.high, i+1)
            self.span = max(self.span, self.high-i)
            if self.tool == 'emit86' and i >= 6:
                self.without_entry = max(self.without_entry, self.high-i)
            if not self.reads:
                self.before_move = self.span
        else:
            raise ValueError(f'unexpected access at {addr}, write={write}')

    def report(self):
        return dict(source=self.n, consumed=self.front, gap=self.gap,
                    input_window=self.window, revisits=self.rereads,
                    output=self.high, output_window=self.span, output_reads=self.reads,
                    overwrites=self.rewrites, late_fills=self.late,
                    initial_window=self.before_move, after_stub_window=self.without_entry,
                    scratch_touched=len(self.scratch),
                    scratch_end=max(self.scratch, default=-1)+1, scratch_reserved=self.reserved,
                    name_bytes=self.peak_names)


def probe(image, tool, data, flag, expected):
    mem = bytearray(131072)
    struct.pack_into('<4I', mem, 0, SRC, OUT, 65535, 0x4f540000)
    if tool == 'emit86':
        mem[36:41] = bytes([4])+b' '+flag.encode('ascii')
    mem[SRC:SRC+len(data)] = data
    trace = Trace(tool, len(data), flag)
    n, after = xt(image, len(data), bytes(mem), trace=trace)
    if isinstance(expected, int):
        if n != (expected & 0xffffffff):
            raise ValueError(f'expected {expected}, got {n}')
    elif (n != len(expected) or n != trace.high or not all(trace.written[:n])
          or after[OUT:OUT+n] != expected):
        raise ValueError(f'{tool} result mismatch')
    return trace.report()


def stress():
    name = b'a'*31
    yield 'identifier', b'export fn run('+name+b':i32)->i32{return '+name+b'}', None
    yield 'comment', b'//'+b'x'*8192+b'\nexport fn run(n:i32)->i32{return n}', None
    # 47 named helpers plus run, its parameter and 23 locals.
    helpers = ''.join(f'fn f{i:030d}()->i32{{return 0}}' for i in range(47))
    locals_ = ''.join(f'let v{i:030d}=0 ' for i in range(23))
    full = helpers+'export fn run('+('n'*31)+':i32)->i32{'+locals_+'return '+('n'*31)+'}'
    yield 'names', full.encode(), None
    yield 'invalid', b'export fn run('+b'a'*8192+b':i32)->i32{return 0}', -10


def measure(work, flag):
    subprocess.run(['node', ROOT/'tools/build11.js', flag, work], check=True, stdout=subprocess.DEVNULL)
    def run(tool, label, data, expected):
        image = (work/f'{tool}.bin').read_bytes()
        row = probe(image, tool, data, flag, expected)
        if isinstance(expected, bytes):
            # Replay at the exact ABI floor, with adjacent buffers and no spare
            # output capacity. The engine still allocates both Wasm pages.
            start = row['scratch_reserved']
            out = start+len(data)
            mem = bytearray(input_memory(data, start, out, len(expected)))
            if tool == 'emit86':
                struct.pack_into('<I', mem, 12, 0x4f540000)
                mem[36:40] = bytes([3])+flag.encode('ascii')
            n, after = host(js(work/f'{tool}.wasm'), len(data), mem)
            if n != len(expected) or after[out:out+n] != expected or after[start:out] != data:
                raise ValueError(f'{flag} {tool} packed replay on {label} failed')
            # No second guest data page. Code and SS stay independent.
            limit = 32768 if flag == '-Oz' else 65536
            if out+n > limit:
                raise ValueError(f'{flag} {tool} on {label} exceeds {limit}')
            if xt(image, len(data), bytes(mem), linear_limit=limit) != (n, after[:limit]):
                raise ValueError(f'{flag} {tool} guarded replay on {label} failed')
            row.update(packed_end=out+n, mapped=limit)
        return dict(mode=flag, tool=tool, case=label, **row)

    for name, folder, exe in TOOLS:
        source = (ROOT/folder/f'{name}.tw').read_bytes()
        wasm = (work/f'{name}.wasm').read_bytes()
        raw = (work/f'{name}.bin').read_bytes()
        yield run('module', name, source, wasm)
        yield run('emit86', name, wasm, raw)
        if exe:
            yield run('pack86', name, raw, (work/exe).read_bytes())
    if flag == '-Oz':
        for label, data, expected in stress():
            if expected is None:
                expected = subprocess.check_output(['node', ROOT/'tools/twc.js'], input=data)
            yield run('module', label, data, expected)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with TemporaryDirectory() as directory:
        for flag in sys.argv[1:] or ['-O0', '-Os', '-Oz']:
            for row in measure(Path(directory), flag):
                print(json.dumps(row), flush=True)
