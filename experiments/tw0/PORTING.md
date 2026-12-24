# TW0 porting specification · console profile

This document describes the contract for running the three existing
TW0 workstation images on a new CPU. The [386 port](core.s) and the
[twelve-operation port](port12.asm) both run the same bytes. The
tiny, base and dense experiments have [different encodings](README.md#machine-card).
Only trusted images and source are in scope. TW0 provides no isolation,
memory checks or validation of untrusted programs.

## What to learn about a new machine

1. Find the reset or monitor entry point and a means of depositing code
   and initial data. Identify writable memory, address units, reserved
   areas, banks, alignment restrictions and which regions can be read
   as bytes. The interpreter must be able to read newly emitted guest
   bytecode as data. It never needs native execution permission for it.
2. Identify how to load and store a byte through a computed address, load
   a constant, move values, test for zero and sign, and transfer control.
   Find a way to add and subtract with wraparound, mask, XOR and shift.
   For narrow CPUs also establish carry and borrow behavior.
3. Find a blocking byte input, a byte output and a way to return to
   the monitor or signal completion. Decide how EOF is distinguished
   from all 256 byte values. A serial interface suffices.
4. Implement the machine below, run the diagnostic, then load the kit.
   Preserve any registers, interrupt state and stack required by your
   host when entering from an existing monitor or operating system.

The twelve operations are a **sufficient vocabulary** under the addressing
and word assumptions below. There is no claim of mathematical minimality.
A different CPU can synthesize missing primitives or use richer ones.

## TW0 machine card

All guest words, pointers, displacements and stack cells are 32 bits.
Use little-endian words at arbitrary byte addresses. Wrap results modulo
2^32. Signed computations use two's complement. A Boolean is exactly
0 or 1. Keep four pieces of state, in registers or memory.

| State | Meaning |
| --- | --- |
| IP | Byte address of the next TW0 instruction |
| SP | Byte address of the top word on a downward growing stack |
| FP | Address of the current frame's saved FP |
| B | Base added to guest data addresses |

A push subtracts four from SP before writing. A pop reads then adds
four. Fetch one unsigned byte and advance IP. For multibyte instructions,
advance IP past the immediate before applying a branch. Operands below
are listed bottom to top. Unmentioned words survive. The stack and
code use machine addresses. Data references and EXEC offsets use B.

| Byte, decimal | Name | Effect |
| --- | --- | --- |
| 0 | STOP | Pop result, saved B, saved IP, in that order. Restore B and IP. If IP is zero, finish with result. Otherwise push result and resume. |
| 1 | LIT | Read four immediate bytes and push that word. |
| 2 | GET | Replace slot index i by word at FP + 4i. |
| 3 | PUT | Consume value, i and write value at FP + 4i. |
| 4, 5 | LOAD, BYTE | Replace address a by word or zero-extended byte at B + a. |
| 6, 7 | STORE, STORE8 | Consume a, value and store the word or its low byte at B + a. |
| 8, 9, 10 | ADD, SUB, MUL | Replace x, y by x+y, x−y or the low word of x×y. |
| 11, 12, 13 | AND, OR, XOR | Replace x, y by the bitwise result. |
| 14 | SAR | Replace x, y by x shifted right with sign replication, count y AND 31. |
| 15 | EQZ | Replace x by the Boolean x == 0. |
| 16, 17 | LT, GT | Replace x, y by the signed Boolean x < y or x > y. |
| 18 | JMP | Read a four-byte displacement and add it to IP. |
| 19 | BZ | Read the same displacement, pop x, add displacement only if x is zero. |
| 20 | CALL | Read displacement, push the advanced IP, add displacement to IP. |
| 21 | ENTER | Pop local count, push FP, set FP to SP, push that many zero words. |
| 22 | RET | Pop argument count then result. Set SP to FP, pop FP then IP, discard the arguments, push result. |
| 23 | IN | Push one input byte, or 0xffffffff for EOF. |
| 24 | OUT | Write the low byte of the top word and leave the entire word on the stack. |
| 25 | EXEC | Consume code offset, data offset, clear length in bytes, argument. See below. |
| 26–127 | Short literal | Push opcode − 55, including negative values down to −29. |
| 128–255 | Short GET | Push the word in slot opcode − 192. |

Push arguments in source order. FP slots 0 and +1 hold the saved frame
and return PC. The final argument is +2 and the first local is −1.
A filter image starts with CALL followed by STOP. The caller stacks
a saved IP, saved B and one argument before entry. The outer host
supplies zero for both saved words.

EXEC computes both new addresses from the **old** B. Save IP and B
on the stack in that order, set IP and B to the computed addresses,
zero the requested span starting at the new B and push the argument.
The callee's ordinary CALL, ENTER and RET preserve FP. STOP returns
one word to the parent. Never recurse through the native host just
to run a child. Guest workspaces can overlap intentionally.

### Synthesis recipes

- Read an unaligned word from the highest addressed byte down. Before
  each additional byte double the accumulator eight times and add the
  byte. To store, write low byte first and use eight logical right shifts
  between stores. This works on big-endian hosts too.
- Compute OR as `(x XOR y) XOR (x AND y)`. For MUL, start at zero,
  add x when y is odd, double x and logically shift y right until zero.
- For SAR, save x AND 0x80000000 and add it back after each logical
  shift. For signed LT inspect the sign of x XOR y. If signs differ,
  the sign of x is the answer. Otherwise use the sign of x−y. Reverse
  operands to get GT. Subtraction alone fails for opposite extremes.
- On an 8-bit host represent a word as four bytes. Propagate carry or
  borrow from low to high, and shifts from high to low. Map a wider
  byte address to a bank and offset before each byte transfer. A word
  may cross a bank boundary. Neither narrow implementation nor banking
  has been measured here.

## Concrete twelve-operation CPU

[The C99 emulator](twelve.c) implements only the CPU and its devices.
[The interpreter](port12.asm) implements all TW0 semantics. There is
one real instruction per assembly line, no macro instructions, and no
native stack, multiply, comparison flags, word data access or syscall.
[The assembler](twelve.py) resolves labels and prepares memory.

Reset with native PC zero and sixteen zeroed 32-bit registers. RAM
addresses count bytes. The first instruction byte has the operation
in the high nibble and register D in the low nibble. S is a following
byte in 0..15. Immediate values are little endian. Native branches
use absolute addresses. Ordinary execution continues at the next byte.

| High nibble | Assembly | Bytes | Effect |
| --- | --- | ---: | --- |
| 0 | LOAD8 D S | 2 | D receives the zero-extended byte at address S |
| 1 | STORE8 D S | 2 | Byte at address D receives low byte of S |
| 2 | MOV D S | 2 | D receives S |
| 3 | CONST D imm32 | 5 | D receives the next four bytes |
| 4 | ADD D S | 2 | D receives D + S modulo 2^32 |
| 5 | SUB D S | 2 | D receives D − S modulo 2^32 |
| 6 | AND D S | 2 | D receives D AND S |
| 7 | XOR D S | 2 | D receives D XOR S |
| 8 | SHR D | 1 | Logical right shift D by exactly one |
| 9 | JMP D | 1 | Set native PC to D |
| A | JZ D addr16 | 3 | Jump if D is zero |
| B | JNEG D addr16 | 3 | Jump if bit 31 of D is set |

Opcodes C..F, unknown registers and unmapped accesses fault. Conditional
targets occupy the first 64 KiB. JMP reaches any address. Address and
data registers are interchangeable. The names below are conventions.

| Registers in numeric order | Purpose |
| --- | --- |
| 0–2 z, one, four | Constants initialized in software |
| 3–6 ip, sp, fp, base | TW0 state |
| 7–9 x, y, t | Right operand and scratch |
| 10–13 a, v, b, k | Byte address, transferred word, byte scratch, counter |
| 14–15 lr, u | Helper return address and dispatch scratch |

Load lr with a continuation address and use JZ z to enter a helper.
JMP lr returns. For machines lacking indirect jumps, inline the small
helpers or branch on a saved continuation number.

**Devices.** LOAD8 at 0xffffffff blocks for a byte, returning zero at
EOF. LOAD8 at 0xfffffffe reports 1 if that last read hit EOF, else 0.
STORE8 at 0xffffffff transmits a byte. STORE8 at 0xfffffffe powers off
with an eight-bit exit status. These are board services. A physical
port can replace them with its own terminal and termination sequences.

### Boot layout

The demonstration uses a zero-filled 512 KiB RAM image. This is a
convenient layout, not a minimum. Offsets below are absolute hex.

| Address | Initial content |
| --- | --- |
| 00000 | Twelve-operation interpreter, entered at reset |
| 04000 | console.tw0, initial TW0 IP |
| 10000 | Initial B, start of 320 KiB workspace |
| 60000 | bridge.tw0 immediately followed by translate.tw0 |
| 7fff4 | Compiler length in bytes, initial SP |
| 7fff8 | Saved B = 0 |
| 7fffc | Saved IP = 0 |

Set FP to zero. Leave space above the tools for the descending stack.
Use the [workspace map](CONSOLE.md#machine-notes) relative to B. A port
may move these regions provided it preserves the offsets used by the
monitor, the stack discipline and the initial argument.

## Bring-up and conformance

1. Check the native CPU first. A store of 0x12345678 at data offset 1
   must produce bytes `78 56 34 12` via your word helper. Check
   0xffffffff + 1 wraps to zero and a logical shift of 0x80000000
   yields 0x40000000.
2. For a first TW0 smoke test put hex `18 00` at IP and supply 65 as
   the initial argument. Expect the character A and exit status 65.
   This needs only OUT and STOP plus the initial stack.
3. Run the full diagnostic below, then the console. Enter
   `export fn run(n:i32) -> i32 { return n*2 }`, then `:run 21`.
   Expect `= 42`. Exit with `:quit`.
4. Rebuild the three guest tools from source, compare their bytes, and
   boot the result. The native interpreter remains the original port.

### Standalone diagnostic

Start from the boot layout above with empty workspace and no tools.
Keep both zero sentinel words. Replace the argument at SP with 0x12345678.
At B+128 deposit hex `37 04 08 38 08 00` and at B+256 deposit
`78 78 78 78`. These offsets are decimal. Load the following 208 bytes
at IP. The left column gives the absolute address in hex.

~~~text
4000  14 01 00 00 00 00 38 15 c2 36 03 01 01 00 00 00
4010  36 02 06 01 05 00 00 00 01 ff ff ff 7f 38 08 06
4020  01 09 00 00 00 37 38 09 06 01 0d 00 00 00 34 3e
4030  0a 06 01 11 00 00 00 3d 3a 0b 06 01 15 00 00 00
4040  3d 3a 0c 06 01 19 00 00 00 3d 3a 0d 06 01 1d 00
4050  00 00 01 00 00 00 80 76 0e 06 01 21 00 00 00 37
4060  0f 06 01 25 00 00 00 01 00 00 00 80 01 ff ff ff
4070  7f 10 06 01 29 00 00 00 01 ff ff ff 7f 01 00 00
4080  00 80 11 06 01 2d 00 00 00 38 04 06 01 31 00 00
4090  00 7e 36 07 7e 05 06 01 35 00 00 00 37 13 01 00
40a0  00 00 00 12 01 00 00 00 00 61 06 01 39 00 00 00
40b0  01 80 00 00 00 01 00 01 00 00 3b 60 19 06 01 3d
40c0  00 00 00 17 18 06 01 41 00 00 00 17 06 37 38 16
~~~

Supply one byte Z (0x5a) followed by EOF without a newline. Expect Z
and exit status zero. Read 17 consecutive little-endian 32-bit words
starting at **B+1**. The unaligned start is intentional.

~~~text
0x12345678  -2147483648  -1  -21  2  7  5  -1  1  1  1
0x12345678  255  42  42  90  -1
~~~

Check byte B+71 is 0xff and bytes B+256 through B+259 are zero.
This exercises all 26 guest opcodes in 15,457 reference CPU instructions.
The test suite also compares the output and first 260 workspace bytes
against the 386 port.

### Reproduce on zero-gravitas

Use a fresh output directory for verification. If you already have the
[console kit](CONSOLE.md), skip the build_console.py step.

~~~powershell
. ./build/zero-gravitas.ps1
.venv/Scripts/python.exe experiments/tw0/build_console.py build/tw0/console
clang -O3 -std=c99 experiments/tw0/twelve.c -o build/tw0/twelve.exe
.venv/Scripts/python.exe experiments/tw0/twelve.py build/tw0/console build/tw0/port12 --verify build/tw0/twelve.exe
.\build\tw0\twelve.exe .\build\tw0\port12\verification\rebuilt.img
~~~

[The assembler and harness](twelve.py) prepare RAM, feed source through
the terminal, collect outputs and compare generations. The [CPU emulator](twelve.c)
executes only the twelve native operations. Each tool is built in a fresh
boot with its source followed by `:build` and `:quit`, using LF line endings.

| Guest tool | Wasm bytes | TW0 bytes | CPU instructions |
| --- | ---: | ---: | ---: |
| bridge | 7,158 | 6,659 | 1,029,312,251 |
| translate | 2,785 | 2,677 | 364,027,250 |
| console | 2,172 | 1,903 | 271,629,288 |
| Total per generation | 12,115 | 11,239 | 1,664,968,789 |

Both rebuilds produced byte-identical TW0 images with the same counts.
The third kit compiled and ran the doubling example in 3,676,892
instructions. The interpreter adds 821 bytes (294 instructions) for a
combined 12,060 bytes of code. The 512 KiB RAM image also includes
workspace and unused space. Instruction counts alone give no hardware
timing guarantee.

## Four and sixteen operations

The same guest images run on two variants of the reference CPU. Both
keep the registers, memory layout, branch encoding and byte devices.
The emulator selects its instruction set at compile time. The assembler
and [four-op expansion](four.py) run before boot.

### Four · a subset of the twelve

Keep only LOAD8, STORE8, SUB and JNEG with their existing encodings.
The first instruction `load8 one z` encodes as `01 00`. At reset z is
zero, so reading the first byte of code gives +1. Subtract it from
another zero register to get −1. Keep both values throughout execution.

- Subtract a register from itself to clear it. Subtract a value from
  zero to negate it, then subtract the negation to add.
- Branch on the permanent −1 for an unconditional jump. For equality
  with zero, first exclude negative values, then test whether subtracting
  one from a copy gives a negative value.
- Read a word from high byte to low using repeated doubling. To write,
  store the low byte directly, then collect the top three bytes by
  testing the sign bit and doubling. AND and XOR scan two words from
  the top bit down. A logical right shift copies just the top 31 bits.

The generated port4.asm lists every primitive instruction. The generator
specializes the fixed [sixteen-op source](port16.asm) and its scratch
registers. It inlines the word transfers. This favors a simple expansion
over code size. Four suffices under these reset and device assumptions.
There is no claim of a universal minimum.

### Sixteen · four word transfers

The extra instructions use the same two-register format as LOAD8.
All transfers use four consecutive little-endian RAM bytes, including
unaligned addresses. A transfer outside RAM faults. Devices still use
byte operations.

| Hex | Operation | Effect |
| --- | --- | --- |
| C | LOAD32 D S | Load the word at S into D |
| D | STORE32 D S | Store S at address D |
| E | POP D S | Read at S, advance S by four, then assign the word to D |
| F | PUSH D S | Save the value of S, decrement D by four, then store the saved value at D |

Any register can serve as the address. POP also fetches branch
displacements and literals through IP. The interpreter replaces helper
calls with these transfers. It pops directly into the frame and instruction
pointers, keeps the result handler in lr and the fetch loop in k, and
uses the same first-byte trick as the four-op port. Reset must clear
registers and place the interpreter at address zero.

The builder emits the raw 493-byte core and `core16.sector`, the same
bytes followed by 19 zero bytes. This sector equals the first 512 bytes
of the RAM image. The reference machine still needs the rest of the kit
loaded separately. The sector contains no PC firmware entry point, disk
loader or guest tools.

### Matched runs

| CPU operations | Core bytes | Diagnostic steps | One kit rebuild | Doubling session |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 8,227 | 80,661 | 7,772,085,469 | 16,420,515 |
| 12 | 821 | 15,457 | 1,664,968,789 | 3,676,892 |
| 16 | 493 | 2,596 | 350,960,360 | 1,291,043 |

Counts cover the same inputs as the twelve-operation run above. Each
variant reproduced all three tools twice and ran the third kit.
Sixteen uses 78.9% fewer instructions per rebuild than twelve.
Word transfers can cost multiple bus cycles on real hardware.

Before compaction (c44db46), the Clang -O3 emulators on zero-gravitas took 5.581 s for twelve
and 1.196 s for sixteen (medians of three interleaved runs), a 4.67×
speedup. Four took 21.758 s in one run. Each measurement includes
launching three processes, loading the images and piping source and
terminal output. It excludes assembly, RAM dumps and byte comparisons.
Tests were running concurrently, so treat the times as illustrative.

In a separate comparison on the same sixteen-op emulator, the original
564-byte and compact 493-byte cores took 1.058 s and 0.994 s respectively
(medians of three interleaved runs each). The times overlap. The workload
fell by 8,536,408 native instructions per rebuild, about 2.4%.

To repeat the two additional runs with a prepared console kit, choose
fresh output directories for each verification.

~~~powershell
foreach ($n in 4,16) {
    clang -std=c99 -O3 "-DOPS=$n" experiments/tw0/twelve.c -o "build/tw0/cpu$n.exe"
    .venv/Scripts/python.exe experiments/tw0/twelve.py build/tw0/console "build/tw0/cpu$n" --ops $n --verify "build/tw0/cpu$n.exe"
}
~~~
