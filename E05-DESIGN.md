# TurboWAT E05 · Whole modules and the frontend fixed point

22 December 2026

## Source accepted by module.tw

Write zero or more unexported helpers followed by exactly one exported run with one parameter. Each function takes zero to eight i32 parameters, returns one i32, and has at most 24 local slots including parameters. Names are ASCII identifiers up to 31 bytes. Parameters are mutable. Use at most 48 definitions. Resolve calls to earlier definitions only. No forward declarations, direct recursion, imports or other exports are implemented in this frontend.

```js
fn square(x: i32) -> i32 {
    return x * x
}

export fn run(n: i32) -> i32 {
    let previous = n - 1
    const difference = square(n) - square(previous)
    return difference
}
```

The E04 body grammar remains. Declare initialized let or const bindings before other statements. Optional binding annotations are i32. Use assignment, braced if with optional braced else, while, and exactly one final outer return. No semicolons. A double slash starts a line comment. See E04-DESIGN.md for control flow.

Read decimal literals through 2147483647 or hex bit patterns with 1–8 digits after 0x. Prefix operators are - ! ~. Binary groups from tight to loose are *, then + and -, signed >>, &, ^, |, then the six comparisons. Use parentheses for comparison chains. Arithmetic wraps as i32. Arguments evaluate left to right. load8 and load32 read linear memory. store8 and store32 are statements with address then value. Loads use zero offset and byte alignment. load8 zero-extends. There is no allocator.

## What changed

E04 stopped after the length-prefixed body record. E05 recognizes function names, parameter names, arities and the public entry point. A function becomes visible only after its body succeeds. A call marker has precedence zero and a payload of function index plus one. A zero payload remains an ordinary parenthesis. IDs 48 and 49 select the load intrinsics. Each pending call tracks remaining arguments beside the existing operator stack. A comma reduces operators only up to the nearest marker. Zero-argument calls are completed immediately. Store statements parse one expression up to the separating comma and another up to the closing parenthesis.

The compiler scans source in order, with local lookahead and repeated inspection of the current token. It retains a resident source slice, bounded tables and the encoded output. It builds no tree or complete token list. It writes each body into the output buffer, patching the five-byte padded length and local count. Once the last body closes, signatures are interned by arity in encounter order. Every type has only i32 inputs and one i32 result.

The prefix length in bytes is 60 plus type payload length plus function count. Type payload length is one plus the sum of 4 + arity over distinct signatures. The compiler checks capacity, shifts the body records backward from the last byte to make space, then fills the prefix. This single overlapping move costs linear time without a second body buffer. There are five sections in order, type, function, memory, export and code. The two exports are memory and run. Lengths use the seed's five-byte patch slots. The output is valid standard Wasm. The browser and command-line hosts contribute no module bytes.

## Compiler instance contract

The compiler itself exports memory and run(sourceLength). Set the first three little-endian i32 words and copy the source into memory. Call run with the number of input bytes. A positive result gives the number of complete output bytes. A negative result identifies the first reported error. Discard any partial writes on failure. Reuse an instance serially.

| Address | Role |
|---|---|
| 0, 4, 8 | Source address, output address, output capacity |
| 12, 16, 20, 24 | Current local count, positive error code, next output address, relative source cursor on return |
| 28 | Peak operator address, subtract 800 |
| 32–799 | 24 local names, length byte and up to 31 bytes of spelling |
| 800–861 | 31 two-byte operator or call markers |
| 864–887 | Const flags |
| 888–918 | 31 control frames |
| 920, 924 | Peak control address relative to base 888, completed function count. Subtract 888 from the first word |
| 928–936, 940–948 | Type index by arity and inverse map |
| 960–2495 | 48 function names in 32-byte slots |
| 2496–2543 | Per-function arity |
| 2544–2605 | Pending argument counts indexed by two-byte operator offset |
| 2624–131071 | Caller-defined disjoint input and output buffers |

Gaps are reserved. The common Node and browser layout places source at 4096 and output at 65536. It permits 61,440 input bytes and 65,536 output bytes. DOS reserves the final input byte for overflow detection and caps output at 65,535 bytes. The compiler reads neither paths nor clocks. The runtime still reserves two 64 KiB pages even for tiny inputs. Stream refills and disk spooling remain future work.

| Error | Meaning |
|---:|---|
| 1, 2, 3 | Missing operand, invalid continuation or grouping, unknown name |
| 4, 5, 6 | Bad integer, operator stack full, output full |
| 7, 8, 9 | Comparison chain, invalid buffer layout, missing delimiter or type |
| 10, 11, 12 | Bad or duplicate name, too many local slots, assignment to const |
| 13, 14, 15 | Invalid statement or return, block stack full, trailing input |
| 16, 17, 18 | Function or parameter limit, argument mismatch, invalid or absent final export |

The cursor is a byte position, sometimes after the token that caused the error. A missing argument can produce an operand or delimiter diagnostic first. The native backend also limits its operand stack to 64 values. Pathological nested calls can exceed that target limit even for valid Wasm.

## Evidence

| Measurement | E04 | E05 |
|---|---:|---:|
| Source bytes | 13,634 | 20,666 |
| Wasm bytes | 4,035 | 6,132 |
| Static instruction occurrences | 1,989 | 3,046 |
| Distinct instructions | 28 | 28 |
| Raw x86-64 bytes | 13,242 | 20,660 |
| Raw 8086 bytes | 20,351 | 31,359 |
| Compact 8086 bytes | 20,063 | 30,807 |
| Fixed workspace before buffers | 928 | 2,624 |
| Deepest observed native stack write below entry SP | 280 | 404 |

The compact parser rebuilding itself used 14 operator bytes and eight control bytes. The measured 404 bytes come from the raw 16-bit Unicorn harness. This excludes DOS, the adapter and guest memory. It is an observed low point rather than a proof of maximum stack usage. The unchanged opcode set helps bound an interpreter effort. Its module loader, validation, calls and memory model still need separate accounting.

F1 is front.c applied to module.tw. F2 is F1 applied to the same source. F3 is F2 applied to it again. All three matched byte for byte. A modified 6,135-byte frontend also reproduced the original from the original source. The C backend regenerated all three raw native images from F2. The 37 positive fixtures matched full seed modules. All 72 compiler cases including 35 failures matched return values and 128 KiB of memory across F1, F2, F3, native Linux and two emulated 8086 modes. For 155 generated calls, V8 and compact 8086 agreed on results and memory, with a Python result oracle.

## DOS host and limits

The DOS filter uses INT 21h handle reads and writes in chunks of up to 8192 bytes. Use redirected files. It loops on short transfers, rejects a full 61,440-byte input and exits before writing on compiler error. Success is exit 0. Compiler errors use the positive diagnostic. Oversize input exits 254 and I/O failure exits 255. A failed write can leave a partial file. The DOS shell truncates the destination before invocation.

The 31,008-byte MZ contains a 32-byte header and 30,976 aligned load bytes. The loader requests 128 KiB for guest memory and 16 KiB for stack beyond the load image. This totals 178,432 bytes before the PSP, DOS and shell. The current writer permits 32,767 text bytes, leaving 1,776 additional aligned bytes. This is a tool limit. A full 64 KiB real-mode code segment has a larger address space. Test branch fixups and image layout before depending on that space.

DOSBox 0.74-3 with cycles max ran TWC.EXE on the module, lexer, expression and body compiler sources. It reproduced each reference module plus the expected errors for unknown name and oversized input. The elapsed time includes emulator startup. It says nothing about original XT performance. Physical hardware, minimum DOS version and a 256 KiB configuration remain unverified.

## Next gate

The frontend subset reached a fixed point early. The suite as a whole still needs a TurboWAT-written native backend, runtime and image writer. Keep a separate gate for a refillable Tool interface. The next practical experiment should measure the per-function cost of checked memory and frames, test the near-branch limit and preserve the 28-opcode inventory where practical. A compiler that generates itself as Wasm on DOS cannot yet regenerate its own DOS executable there.
