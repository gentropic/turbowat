# TurboWAT E02.5 · Hello, yesterday!

A standalone language and compiler experiment from the GCU discussion. One source, one standard 374-byte Wasm module, four host bindings. No Auditable checkout is required.

**Start here.** Open out/TurboWAT-Hello.html offline to see the call trace and source. The other products are out/hello.wasm, out/hello-linux (x86-64 Linux ELF, dynamically linked), out/HELLO.EXE (16-bit MZ for DOS) and out/HELLO32.EXE (Windows i386 GUI PE32). The two .EXE files target different loaders. The greeting is intentionally 17 bytes without a trailing newline.

| Document | Purpose |
|---|---|
| TurboWAT-0.2.md | Updated language and toolchain design, including results and future requirements |
| DESIGN.md | Binding contract, ABI decisions, limitations and follow-up work |
| hello.tw | Example calling the host and receiving a callback |
| front.c, back.c, io.h | C99 seed and streaming native generator |
| adapters/ and build.py | Platform shims, link step, MZ/PE writers and browser packaging |
| testffi.py, smoke.py, check.py | Host suite, optional integration checks and E02 regression harness |
| *results.txt, e02-regression.txt | Recorded test results |
| SHA256SUMS | File digests excluding the checksum file itself |

## Build from source

Use x86-64 Linux with Python 3, GCC, glibc development files and GNU binutils (as, ld, size). The main build uses no third-party Python packages. Run in the extracted project directory on a trusted machine.

```sh
sha256sum -c SHA256SUMS
python3 build.py
./out/hello-linux
echo " status $?"
objdump -p out/HELLO32.EXE
```

The first command verifies the supplied files before rebuilding. Executable bytes can change across toolchain versions. If extraction removed the Linux executable bit, rebuild or use chmod +x out/hello-linux. Building replaces the five files in out/. Use a copy of the directory for experiments. The optional argument to build.py is a trusted .tw source in the same binding profile. The HTML description is specific to hello.tw.

For debugging the exchange boundary directly, build the two seed tools and capture the two native outputs together.

```sh
gcc -Os -std=c99 front.c -o front
gcc -Os -std=c99 back.c -o back
./front hello.wasm < hello.tw
./back dos body.bin < hello.wasm > guest.inc
```

The app target names are dos, linux and win. body.bin alone lacks import targets. Use build.py to assemble and link a runnable file. Raw E02 targets 64, 86 and 86c still require the E02 harness and reject imports. Prototype errors can leave partial outputs. Treat failures as invalidating the whole build.

## Tests

```sh
python3 -m venv .venv
.venv/bin/python -m pip install unicorn==2.1.4 pefile==2024.8.26
.venv/bin/python testffi.py
.venv/bin/python check.py
```

Node.js is required for both suites. The first suite compiles twelve trusted programs for V8, Linux, DOS and Windows, injects two host errors, rejects invalid bindings and compares two complete builds on one machine. It uses Unicorn for DOS and Windows with simulated services. The second checks the E02 fixture and 168 full-memory differential cases. The independent binary fixture boundary.wasm came from boundary.wat using WABT 1.0.37. No installation of WABT is required. Test harnesses run native code directly. Never use untrusted fixtures. The validator is intentionally partial and the emitted programs do not provide a security sandbox.

Optional integration tests use Chromium via Playwright and DOSBox. Set CHROMIUM and DOSBOX to their executable paths if needed. Only the temporary directory containing HELLO.EXE is mounted in DOSBox.

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python smoke.py
```

Recorded environment: GCC 14.2, GNU binutils 2.44, Node 24.24, Chromium 131, DOSBox 0.74-3 and the Python packages above. The Windows file is tested under emulation with simulated imports. No Windows installation or physical retro computer was used.

## Scope

The compiler accepts a restricted i32 subset. Parameters and let are mutable. const is immutable. Only leading initialized bindings, assignments, if/else, while and one final return. Decimal literals, bitwise AND/OR, addition, subtraction, signed ordering and equality. Byte and word memory operations. Calls to imports or earlier definitions. No recursion, general pointer types, string literal expressions, records, native annotation syntax or WASI yet.

At most 48 functions including imports, eight parameters, 24 local slots including arguments, 31-byte names and 32 levels of parse nesting. The seed requires a final exported run(i32) returning i32. E02.5 app targets admit memory, run and optional on_visit exports, two fixed pages, and only the platform imports documented in DESIGN.md. Import strings are quoted printable ASCII without escapes. The lexer written in TurboWAT from E02 still reports quotes separately. The C parser handles import string scanning.

The supplied native programs use hand-written adapters and a C seed. True self-hosting and general foreign declarations are longer-term goals. The project license and public release remain the owner's decision.
