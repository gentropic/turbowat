# TurboWAT / E01 — the same loop on two x86s

December 22, 2026 · Independent experiment · Specification text in TurboWAT.md

**Question.** How much of a single-pass compiler needs to stay resident because a function is long? Can standard Wasm be the only handoff between two compilers, even when the code generator targets the 8086?

**Finding.** For this restricted language the live compiler state depends on locals and nesting. Straight-line repetition only increases I/O. A 16-bit instruction set can implement these Wasm operations exactly. The first practical obstacle we hit was code size. A repeated increment costs 32 bytes on the baseline 8086 backend and 8 bytes in the optional compact mode.

## Reproduce

Use x86-64 Linux, GCC with GNU assembler, Node.js, Python 3 and Unicorn 2.1.4. Only the test harness needs Unicorn. No dependencies on Auditable or external libraries in the two compilers beyond C99 stdio and libc. From this directory, with Python assertions enabled, run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install unicorn==2.1.4
.venv/bin/python check.py
```

The harness builds everything in a new temporary directory. It runs native code emitted from its own fixed test programs. Read it before running it. Do not substitute untrusted fixtures. The compiler prototypes are development tools without sandboxing. The native code lacks stack/resource guards. The Wasm recognizer only understands the experiment's binary grammar.

For manual inspection use fresh output names. A failed CLI run can leave a partial output file. The test driver discards failures.

```sh
gcc -std=c99 -Os front.c -o front
gcc -std=c99 -Os back.c -o back
./front sum.wasm <sum.tw
./back 86 sum86.bin <sum.wasm
./back 86c sum86c.bin <sum.wasm
./back 64 sum64.bin <sum.wasm
objdump -D -b binary -m i8086 -M intel sum86.bin
objdump -D -b binary -m i386:x86-64 -M intel sum64.bin
node -e 'console.log(new WebAssembly.Instance(new WebAssembly.Module(require("fs").readFileSync("sum.wasm"))).exports.run(11))'
```

Expect 121. All three .bin files are callable function bodies. They lack an OS loader header. Both 8086 versions use DX:AX for argument and result, a near return, BP preserved and AX/BX/CX/DX/flags volatile. The 64-bit function uses System V AMD64, EDI in and EAX out. Both use a separate stack slot for each local. Disassemble the output to audit the instruction set. Unicorn checks 16-bit behavior, without simulating an XT's timing, DOS or an exact 8086 CPU.

## Scope

- One exported run function, one i32 parameter, zero to 23 extra i32 locals initialized in a leading sequence of let statements, assignments, nested while loops, one final return. Decimal literals 0 through 2147483647, parentheses, binary + and - with wrap, and signed < returning i32 zero or one. Only // comments. ASCII tokens, 31 bytes per identifier. See sum.tw. The parser counts expression and block nesting together, with a limit of 32. E01 accepts a few extra spellings such as chained comparisons. Follow the draft for new programs.
- The binary starts with the precise fixed header in back.c through the code section ID. It has one body and one i32 local group, even at count zero. The frontend uses five-byte unsigned LEB for section length, body length and local count. Body opcodes are local.get/set, i32.const/add/sub/lt_s and the exact loop expansion in the draft. The backend checks this subset including stack effects, lengths and label pattern. No general validation claim. Maximum 64 live operands and 32 loop levels. The backend supports signed i32.const. Length fields and indices can use other legal u32 encodings where decoded by leb().
- Both programs use stdin once. Neither asks for its length. Output patching uses ftell and fseek. The compiler uses fixed globals, automatic storage and libc file buffers. The harness itself deliberately buffers fixtures and outputs. Use a modern host for this experiment. The compilers have not been ported to a 16-bit C implementation.
- The 8086 generator deliberately rejects near branches outside a signed 16-bit displacement and functions above 65,535 bytes, even where alternate encodings could work. Code is loaded at offset 0100h for small tests. There are no far calls, arrays, floating point, memory operations, imports, general branches or function calls. No WASI, self-build or hardware performance result is implied.

## Results

See results.txt for machine-readable counts, generated Wasm digests, build versions, static image sizes and GCC per-function stack estimates. Stack estimates exclude callees and libc. The following table measures output bytes.

| Test | Source | Wasm | AMD64 | 8086 |
|---|---:|---:|---:|---:|
| Sum of odds | 211 | 95 | 143 | 231 |
| 1 increment | 47 | 58 | 38 | 60 |
| 1,000 increments | 6,041 | 7,051 | 18,020 | 32,028 |
| 200,000 increments | 1,200,041 | 1,400,051 | 3,600,020 | rejected |

Scaling checks validate the Wasm and exercise code generation. Every compact scaling output that fits is also run on 12 boundary inputs in Unicorn. Each has one parameter, parser depth 3, operand depth 2 and no loop. Over this family the exact output lengths are 51 + 7N, 20 + 18N and 28 + 32N respectively, until target limits intervene. Even a 2,048-increment straight-line function overruns this 8086 code budget. The 86c variant holds up to three pending instructions until a fourth confirms the local index. A mismatch flushes the prefix in order. The emitted ADD/ADC pair changes the slope to 8 bytes per increment. At 2,048 increments the baseline is rejected and the compact version runs in 16,412 bytes. These savings apply to that one pattern.

The nine executable fixtures cover 662 input/program pairs. Each native result is compared with V8 Wasm and Python integer arithmetic reduced modulo 2^32. Tests cover long branches, nested loops, signed overflow in comparisons, word carries, borrows and negative inputs. Each executable fixture is compiled twice for reproducibility. There are five negative source cases and five negative Wasm cases per backend mode. The two source files are experimental C bootstraps. No authorship, licensing or release decision for a future GCU repository is implied.
