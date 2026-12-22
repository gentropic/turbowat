# TurboWAT E05 · A frontend that rebuilds itself

Open **TurboWAT-E05.html** offline. Try the function-call example with n = 12. It subtracts the squares of consecutive integers and returns 23. Click **Rebuild compiler**. The page compiles its embedded source with F1, instantiates F2, builds F3, checks both outputs against every seed byte and activates F3. Run the same program again. Save either the generated module or the active compiler.

The frontend emits a complete, import-free Wasm module with run and memory exports. The grammar in **DESIGN.md** covers this experiment. **TurboWAT-0.5.md** gives the broader draft and the updated milestones. The C backend still generates native code. A DOS-hosted frontend and its source can be copied to a retro computer separately.

## Rebuild without C using Node

From the extracted directory, use a shell with binary redirection. Keep the output filenames distinct from the inputs.

```sh
node twc.js < module.tw > f2.wasm
node twc.js f2.wasm < module.tw > f3.wasm
cmp module.wasm f2.wasm
cmp f2.wasm f3.wasm
node twc.js f3.wasm < sum.tw > sum.wasm
node -e 'const b=require("fs").readFileSync("sum.wasm");console.log(new WebAssembly.Instance(new WebAssembly.Module(b)).exports.run(12))'
```

The final command prints 144. The tiny host reads stdin, supplies memory, invokes the compiler, validates its output and writes stdout. It never constructs a Wasm section. Exit codes 1 through 18 are compiler diagnostics. See DESIGN.md for the input limits.

## On DOS

Copy TWC.EXE and MODULE.TW in binary mode or use the separate 8.3 archive. Redirect ordinary files from the DOS shell.

```bat
TWC < MODULE.TW > NEW.WAS
TWC < SUM.TW > SUM.WAS
```

NEW.WAS should match the reference MODULE.WAS byte for byte. WAS is the DOS suffix for ordinary Wasm. Use FC /B if available or compare the bytes on another machine. On an error, inspect ERRORLEVEL and discard the redirected output. Do not send binary output to the screen. The DOS filter generates Wasm. Rebuilding TWC.EXE still requires the external native backend and packaging tools.

## Rebuild the seed, native images and editor

On Linux x86-64 with GCC, Python 3, Node.js and GNU binutils, run these commands from a clean extraction.

```sh
sha256sum -c SHA256SUMS
gcc -Os -std=c99 front.c -o front
gcc -Os -std=c99 back.c -o back
./front module.wasm < module.tw
./back 86c module86c.bin < module.wasm
./back 86 module86.bin < module.wasm
./back 64 module64.bin < module.wasm
python3 dos05.py
python3 demo05.py
sha256sum -c SHA256SUMS
```

The .bin images use the private calling convention in check.py. Only TWC.EXE has a DOS header. To recover the Wasm instruction inventory run WABT 1.0.37 wasm-opcodecnt on module.wasm.

## Tests

Run only trusted fixtures. The backend is a restricted decoder and the harness executes native code. Keep Python assertions enabled. The compiler and native test suite uses unicorn 2.1.4. Browser tests need Playwright and Chromium. DOS tests need DOSBox. Override DOSBOX and CHROMIUM with executable paths if needed.

```sh
python3 test05.py
python3 testdos05.py
CHROMIUM=/path/to/chromium python3 browser05.py
```

See module-results.txt, browser-test.txt, dos-results.txt and module-ops.txt for the recorded evidence. E04.md, E03.md and E02.5.md describe the included historical snapshots. Their reports belong to those milestones. The C seed, backend and historical compiler sources are unchanged in E05.
