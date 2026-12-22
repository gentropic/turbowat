# TurboWAT E04 · Function bodies

Open **TurboWAT-E04.html** offline. The starting example sums the first n odd numbers. With n = 12 it returns 144. Change the body, select Run, then save the generated run.wasm. The file exports run(i32) returning i32 and memory. It has no imports.

The compiler inside the page is **body.tw** compiled by the C seed. It writes every byte of the function record. JavaScript contributes the module sections and a worker to execute the result. The compiler itself has no imports, and the native code path needs no JavaScript engine at runtime. The suite still depends on development tools for bootstrapping and testing.

## Reproduce

Use Linux x86-64, GCC, Python 3 and Node.js. Check the files before rebuilding. The parser, native images and page can be rebuilt with the following commands.

```sh
sha256sum -c SHA256SUMS
gcc -Os -std=c99 front.c -o front
gcc -Os -std=c99 back.c -o back
./front body.wasm < body.tw
./back 86c body86.bin < body.wasm
./back 86 body86plain.bin < body.wasm
./back 64 body64.bin < body.wasm
python3 demo04.py
sha256sum -c SHA256SUMS
```

The .bin files are raw callable code for the check.py test harness. They have no executable loader header. To run the saved browser output separately, place run.wasm here and use Node.

```sh
node -e 'const m=new WebAssembly.Module(require("fs").readFileSync("run.wasm")); console.log(new WebAssembly.Instance(m).exports.run(12))'
```

## Verify

Use trusted fixtures only. The native test harness executes generated machine code. Its validator is partial. Keep Python assertions enabled. Install unicorn 2.1.4 for test04.py, test03.py and check.py. Add pefile 2024.8.26 and GNU binutils for testffi.py. The browser test uses Playwright and a local Chromium executable.

```sh
python3 test04.py
python3 test03.py
python3 check.py
python3 testffi.py
CHROMIUM=/path/to/chromium python3 browser04.py
```

- **DESIGN.md** describes the calling convention, memory, error codes, tradeoffs and measurements.
- **TurboWAT-0.4.md** updates the draft specification and records E05.
- **body-results.txt** records compiler and generated-program tests. **body-ops.txt** contains the first summary from WABT 1.0.37 wasm-opcodecnt body.wasm. **browser-results.txt** records the offline UI tests.
- **E03.md**, **E03-DESIGN.md**, **E02.5.md** and **HOST.md** preserve the previous experiments. The older editor and tests remain available. Their independent snapshots keep E04 reproducible without a project checkout.
