# TW0 · a hand-enterable bootstrap VM

For a new architecture start with the [TW0 porting specification](PORTING.md)
and its [four, twelve and sixteen-operation CPUs](PORTING.md#four-and-sixteen-operations).

The [sixteen-operation interpreter](port16.asm) fits in one 512-byte
sector with 19 bytes free. See the [measurements](PORTING.md#matched-runs)
for the separate guest workload.

Can a machine smaller than 256 bytes execute a real TurboWAT compiler?
On an emulated flat 32-bit 386, yes. The most useful result here is
the **193-byte dense interpreter plus a 4,839-byte compiler image**.
Together they occupy 5,032 bytes before host setup and working memory.
The 168-byte core wins if the operator has to type the interpreter
and can load the guest from another medium.

For interactive editing and self-rebuilding, see the [TW0 console](CONSOLE.md).
Its separate 229-byte profile adds terminal I/O and nested execution.

## Measurement

| Encoding | 386 core | Seed image | Bridge image | TW0 steps to reproduce the seed |
| --- | ---: | ---: | ---: | ---: |
| tiny | 168 B | 12,743 B | 14,677 B | 5,827,155 |
| base | 187 B | 5,695 B | 6,659 B | 4,738,652 |
| dense | 193 B | 4,839 B | 5,689 B | 4,738,652 |

The count includes the initial jump, all 23 dispatch entries, code and
halt. GNU as and ld produce a flat binary without alignment padding.
The extra 19 bytes in base compress constants and local reads. Another
six bytes let dense use signed 16-bit displacements. Use base if a
link is too far. These are three measured encodings, with no claim of
optimality. Instruction counts measure dispatches, not CPU cycles.

Each trial ran two builds. The uninstrumented binary produced the
reported outputs. A second build counted steps and sampled ESP at
dispatch. The deepest observed stack was 352 bytes including operands,
locals and return state. Separately the harness reserves 64 KiB of
stack and provides the frozen compiler's two 64 KiB Wasm data pages.
This experiment does not establish a 48 KiB implementation.

## Reproduce

Use Python 3.11+, Unicorn, Node and GNU ELF binutils with i386 support.
Set AS and LD to override the assembler and linker. Run both commands from the repo root.

~~~sh
uv run --locked python experiments/tw0/run.py all --out build/tw0
uv run --locked python -m pytest -p no:faulthandler -q tests/test_tw0.py
~~~

Each profile directory contains core.bin, a hand-entry listing core.txt
with hexadecimal row offsets and byte sums modulo 256, module.tw0 and
bridge.tw0. Keep images paired with their interpreter. There is no
on-disk header. Run with just tiny, base or dense to select one.

1. [lower.py](lower.py) translates the frozen [module.wasm](../../bootstrap/module.wasm).
2. [core.s](core.s) executes that image in Unicorn. Given module.tw it
   reproduces all 6,132 bytes of the original Wasm. Given bridge.tw it
   produces the 7,158-byte bridge.
3. The host lowers that freshly generated bridge to TW0. It compiles
   all nine current frontend sources from tools/twc.units to Wasm.
4. [run.py](run.py) compares every output with V8 running the original
   Wasm and compares the frontend modules with the repository checkpoints.

Only the two trusted, import-free filters are translated and executed.
The translator, source loading, setup, output extraction, verification
and emulator are external. Running the frontend modules together requires
imports, shared workspace and compiler I/O hooks. The console now performs that second
translation inside the guest after initial provisioning. Canonical
artifacts remain Wasm. The independent C99 recovery route is unchanged.

## Machine card

Words are 32 bits, little endian. The instruction stream, byte-addressed
data and downward-growing word stack are separate. The rightmost operand
is on top. Arithmetic wraps. No validation, stack guards, memory checks
or isolation are provided by the core. Use only trusted inputs. The
translator assumes the structured control flow and balanced stack of
the frozen compiler, including zero memory offsets and empty block types.
It is not a general Wasm runtime.

| Decimal | Mnemonic | Effect |
| --- | --- | --- |
| 0 | STOP | Halt with top word as result |
| 1 | LIT | Push the next four bytes as a word |
| 2, 3 | GET, PUT | Replace slot index with its value, or consume value and index to write the slot |
| 4, 5 | LOAD, BYTE | Replace address with a word or zero-extended byte |
| 6, 7 | STORE, STORE8 | Consume address and value, storing a word or its low byte |
| 8–14 | ADD, SUB, MUL, AND, OR, XOR, SAR | Combine left and right, arithmetic shift uses low five count bits |
| 15 | EQZ | Replace value with 1 if zero, else 0 |
| 16, 17 | LT, GT | Signed comparison returns 0 or 1 |
| 18, 19 | JMP, BZ | Relative branch, BZ consumes a condition and jumps on zero |
| 20 | CALL | Save next PC on the stack and branch |
| 21 | ENTER | Pop local count, save previous frame, establish frame and push zero locals |
| 22 | RET | Pop argument count and result, unwind frame, restore PC, discard arguments and push result |
| 23–127 | Short constant | Push opcode minus 55, base and dense only |
| 128–255 | Short GET | Read slot opcode minus 192, base and dense only |

Branches and calls carry a signed displacement from the end of the
instruction, two bytes in dense and four otherwise. Slot 0 is the
saved frame, +1 the return PC, +2 the last argument and −1 the first
local. Wider slots use LIT and GET or PUT. The host supplies the
initial argument. The image begins with CALL followed by STOP.

For the 386 implementation set EBX to core + 2, ESI to the guest
image, EDI to zeroed data and ESP to the stacked input length.
Use flat segments and clear DF. Write 4096, 65536 and 65536 into
the first three data words and place the source at offset 4096.
Enter at core byte zero. HLT ends the emulator run with the output
length in ECX and output bytes at offset 65536. HLT requires a
privileged environment or an emulator. This binary has no OS entry
point, filesystem or device driver.
