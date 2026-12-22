# TurboWAT E03 · Expression compiler

Open **TurboWAT-E03.html** in a browser with WebAssembly. Edit the expression or its three inputs. The page compiles locally, shows the raw bytes and disassembly, and runs the result. It embeds the complete parser source and module. No network, server or installation is needed.

For a first test, try `a + b * (c - 42)` with 7, −9 and 45. The result is −20. The 11 bytes are `20 00 20 01 20 02 41 2a 6b 6c 6a`.

## Read the implementation

- **expr.tw** contains the cursor, symbol lookup, integer encoder, operator stack and emitter.
- **DESIGN.md** describes the ABI, diagnostics, precedence change, memory limits and recovery goals. **TurboWAT-0.3.md** is the longer language and toolchain draft.
- **front.c**, **back.c** and **io.h** implement the extended C99 seed and native backend.
- **expr.wasm** is the compiled parser. **expr.bin** is the compact raw 8086 parser, callable with the check.py harness. It has no DOS program header.
- **results.txt**, **opcodes.txt**, **regress.log** and **ffi03.log** record the current tests. **HOST.md** and **E02.5.md** retain the previous host design and build instructions.

## Rebuild the parser and demo

Use GCC and Python 3 in this directory. The demo generator embeds expr.tw, expr.wasm and the wrapper from evaluate.js in demo.template.

```sh
gcc -std=c99 -Os front.c -o front
gcc -std=c99 -Os back.c -o back
./front expr.wasm < expr.tw
./back 86c expr.bin < expr.wasm
python3 demo.py
```

## Verify

Use x86-64 Linux with GCC, Python 3, Node.js and Unicorn 2.1.4. Test only trusted fixtures. The harness executes native code and the backend is a partial validator. Do not use it as a sandbox. Tests require Python assertions enabled.

```sh
python3 test03.py
python3 check.py
```

The E03 suite rebuilds in a temporary directory, checks the distributed binaries, compares 128 KiB of memory per case, compares emitted instructions against the C seed, evaluates in fresh Wasm modules and runs the output on emulated 8086 via roundtrip.py. The random generator has a fixed seed. The E02 suite uses the historical scanner trace. Optional checks follow.

- With pefile and GNU binutils installed, run `python3 testffi.py` for the host bindings.
- With Playwright and Chromium, run `CHROMIUM=/path/to/chromium python3 browser03.py` for the offline editor.
- With WABT 1.0.37, run `wasm-opcodecnt expr.wasm` to reproduce the instruction inventory.
- From a clean extraction, run `sha256sum -c SHA256SUMS` for file integrity.

E03 is a step toward self-hosting. The parser takes a resident source slice. Function and module construction still require host code.
