# TurboWAT E02 · A lexer that reads itself

**22 December 2026 · Independent compiler experiment · Experimental subset of TurboWAT draft 0.1**

The first part of the compiler now exists as a TurboWAT program. A C seed compiler reads lexer.tw once and emits a standard WebAssembly module. A separate program reads that binary once and emits directly callable x86 machine code. The lexer can scan its own source in all three environments. The parser and code generators are still written in C.

Open **TurboWAT-Lexer.html** locally to use the embedded 737-byte module. No server, installation or network request is needed. Edit a sample, select any token to highlight its original text or export the offsets to TSV. “Cross 64 KiB” places ore_grade123 at byte 65533. The viewer accepts ASCII for exact correspondence between byte and editor offsets. It executes only the bundled lexer. Rebuild with `python3 viewer.py` after regenerating lexer.wasm.

## What ran

| Input to the lexer | Tokens | Name-like | Decimal | Other symbols |
|---|---:|---:|---:|---:|
| Its complete 2,724-byte source | 581 | 219 | 62 | 300 |
| sum.tw | 42 | 21 | 4 | 17 |

The reference lexer is the actual C scanner in front.c with token tracing enabled. Names include keywords. The harness compares class, start and length of every token, two counts, total, status, return value and all 131,072 bytes of guest memory. It uses separate expected results for selected lexical edge cases and independent Python oracles for arithmetic and memory. It exercises an independently assembled Wasm module as well.

| Backend | Function image, including wrapper | Entry and local initialization code across functions | Call sites | Inline memory sequences |
|---|---:|---:|---:|---:|
| System V AMD64 wrapper | 2,161 B | 247 B | 66 B | 263 B |
| 8086 baseline | 3,409 B | 388 B | 55 B | 384 B |
| 8086 compact | 3,265 B | 388 B | 55 B | 384 B |

The lexer uses six functions, eleven static calls, nine static memory operations and six fusible increments. E01's ADD/ADC fusion saved 144 bytes, about 4.2% of the 8086 image. Function prologues and inline memory operations together occupy 772 bytes of compact code. That makes explicit initialization of already initialized locals and duplicated memory access logic worth investigating before broader arithmetic optimization. Load/store costs above include bounds checks. None of these byte counts are timing estimates.

**Resources.** On the self-input test the 16-bit emulator observed stack writes down to 96 bytes below the entry SP in both modes. This excludes the caller's return address and is specific to this input. It is neither compiler stack usage nor a worst-case guarantee. Guest memory has two fixed 64 KiB pages. The output table is deliberately generous for observability. A parser consuming one token at a time would not need the whole table.

The frontend used a 659-byte encoded body spool, 12 locals at the largest function, parser depth 9 and 25 output/scratch seeks. Two length patches per function account for 24 seeks. The last rewinds the spool. TWGEN recorded peak operand depth 4, control depth 6 and 68 output seeks per mode. It uses the output file itself to patch jumps and calls. This is a demonstration of streaming input with seekable scratch. It does not predict SD-card latency. See results.txt for host build section sizes and GCC stack-frame estimates. These exclude library overhead and do not establish a microcontroller RAM budget.

## Reproduce

Test platform: x86-64 Linux with GCC, GNU binutils, Python 3, Unicorn 2.1.4 and Node.js. The C99 tools need libc and no external packages. The harness runs native code from fixed, trusted project fixtures. Use a temporary working directory for your own builds. These are research tools without a hostile-input sandbox.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install unicorn==2.1.4
.venv/bin/python check.py
```

The harness builds both programs in a temporary directory, repeats compilation for determinism, verifies lexer.wasm matches the seed compiler output and removes the temporary files on exit. Do not disable Python assertions. The Node runner uses the platform's WebAssembly implementation. A small GNU assembler wrapper inserts the binary function body into a native executable for testing. Unicorn emulates 16-bit x86 and monitors stack writes. This does not test period timings, actual DOS startup or enforce the original 8086 instruction set. The backend intentionally emits 8086-era instructions.

For manual inspection, run these commands from the extracted project directory. They use fresh output filenames inside the build folder.

```sh
mkdir -p build
gcc -std=c99 -Os -Wall -Wextra -Werror front.c -o build/front
gcc -std=c99 -Os -Wall -Wextra -Werror back.c -o build/back
build/front build/lexer.wasm < lexer.tw
cmp lexer.wasm build/lexer.wasm
build/front --tokens < lexer.tw | head
build/back 64 build/amd.bin < build/lexer.wasm
build/back 86 build/xt.bin < build/lexer.wasm
build/back 86c build/xtc.bin < build/lexer.wasm
objdump -D -b binary -m i8086 -M intel build/xtc.bin
```

For a simple standalone invocation in Node.js use

```js
const fs = require('fs')
const binary = fs.readFileSync('lexer.wasm')
const { memory, run } = new WebAssembly.Instance(new WebAssembly.Module(binary)).exports
const src = fs.readFileSync('lexer.tw')
new Uint8Array(memory.buffer).set(src)
console.log(run(src.length))
console.log(new Uint32Array(memory.buffer, 98304, 4))
```

The numbers should be 581 and [219, 62, 581, 0] on a little-endian host. To regenerate boundary.wasm with an independent assembler, use `wat2wasm boundary.wat -o boundary.wasm` with WABT 1.0.37 (npm build reporting 1.0.36 git~1.0.37). Both fixture source and compiled binary are included. No WABT installation is needed to run the tests.

## Scanner contract

The caller fills [0,n) with source bytes, then invokes exported run(i32). Memory is exported as memory. Integers in the following layout are little-endian 32-bit words.

| Bytes | Content |
|---|---|
| 0…98,303 | Input, at most 96 KiB |
| 98,304…98,319 | Names, decimals, number of records, status |
| 98,320…131,067 | Up to 2,729 records, three words each: class, start, length |
| 131,068…131,071 | Unused |

Status zero returns the number of tokens. Status one returns −1 for invalid length. Status two returns −2 after the first 2,729 records, leaving a valid prefix and counts. The scanner never reads beyond the specified end. The caller may reuse memory. Ignore records past the current count.

Class 1 matches ASCII letters and underscore followed by letters, digits or underscore. Class 2 is a run of decimal digits. Class 3 covers the pairs ->, ==, !=, <= and >=, or a single remaining byte. Space, horizontal tab, CR, LF and // comments through line end are skipped. The scanner is byte-oriented. It does not decode strings, classify keywords, reject malformed UTF-8 or validate literal ranges. Source grammar checks belong to the seed parser. C trace mode reports arbitrary token lengths even though compiling a name longer than 31 bytes is rejected.

## Compiler boundary

- Optional earlier helper definitions, followed by exactly one exported run with one i32 parameter. All functions return one i32. Direct calls to earlier functions only. At most 48 functions, eight parameters, 24 slots per function including arguments, 31-byte identifiers, 32 combined parser levels. No recursion, forward declarations, or imports.
- Mutable parameters and let, immutable const, optional i32 binding annotations. Leading initialized bindings only. Final return. Assignment, if/else and while. Expressions include parentheses, positive decimal values through 2147483647, + and −, signed comparisons, bitwise & and |. These bitwise operators evaluate both sides. No short-circuit boolean operators yet. Use parentheses to make comparison grouping explicit.
- load8, load32, store8 and store32. Fixed two-page guest memory, even for a leaf program. No runtime allocator. The compiler accepts only a narrower subset of draft BOOT1. The experiment adds const and uses the draft writer's fixed-width section slots. It does not supersede the full draft.
- The decoder expects standard magic and version, then type, function, fixed memory, export and code sections in that order. Exports must be memory then run, pointing to memory zero and the final function. No custom sections. The accepted instructions match the frontend, including its particular block/loop/eqz/br_if pattern. At most 64 live operands, 32 nested control levels. Out-of-range static offsets, unsupported layouts and operations fail compilation. This is not a general Wasm validator.
- Both compilers consume stdin once. The front spools already emitted body bytes to tmpfile while collecting signatures. The back uses a seekable image. A failing prototype may leave partial output. Never consume an output after failure. Production atomic commit and failure diagnostics remain future work.

## Native ABI and boundaries

The 64-bit callable wrapper takes EDI = argument and RSI = pointer to 131,072 accessible bytes. RAX returns an unsigned zero-extended i32 or 2^32 on a bounds trap. R11 retains the entry frame for a trap in a nested call. The internal ABI uses caller-pushed arguments, callee pop and private stack slots. The harness invokes only this wrapper.

8086 callable code starts at CS:0. DX:AX holds the argument and result. SS:SP contains a near return address. DS points at guest page zero and ES at page one. The harness places their physical bases at 40000h and 70000h with an unmapped gap. A bounds violation emits INT 3 as a harness signal. The emulator stops the machine, reports a trap and examines both guest pages. A DOS host would need a real trap adapter. The blobs are not .COM or .EXE files.

The 8086 memory sequence adds the static offset using ADD/ADC and checks final carry, high word and last legal byte before any write. Four-byte accesses advance byte by byte, switching DS to the second page on low-word wrap. Successful operations restore DS. Every trap test compares both complete pages, including the bytes that would have been overwritten by a partial store.

## What was tested

- 27 lexer cases including self, sum.tw, a 512-byte buffered-input crossing, a 65,536-byte page crossing, all byte values, full/overflow tables, invalid lengths, comments, deterministic random streams and maximum input.
- 85 memory cases covering two widths, loads, stores, addresses around both boundaries, high unsigned values and the independent WABT fixture. Its offset of one tests effective address overflow at 0xffffffff.
- 56 control and arithmetic cases including nested loops, direct calls, signed comparisons and carry. Each of the 168 positive or trapping cases runs through four execution paths. Ten negative source cases plus 78 negative module cases per backend mode are separate.
- The sample is an executable lexer, **not a self-hosting compiler**. The seed still tokenizes the source, parses it and emits Wasm. The next experiment should make the token consumer real: replace the fixed output table with a cursor, parse expressions in TurboWAT and compare emitted bytes against the C seed. That tests the step from recognizing the language to rebuilding it.
