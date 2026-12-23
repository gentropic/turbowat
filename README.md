# TurboWAT

Could an IBM XT compile software for a modern workstation?

TurboWAT is an experimental systems language and compiler suite built around that question. The frontend translates a small, statically typed language into standard WebAssembly. A separate backend translates Wasm into native machine code.

**The baseline DOS toolchain can rebuild itself.** On an emulated IBM XT with a single 360 KiB floppy, TurboWAT rebuilt its compiler, 8086 emitter and DOS packager from source. All three executables matched byte for byte. The rebuilt tools then packaged the packager again and compiled a working program. [Three-mode XT comparison](docs/experiments/E14.md) · [What works today](docs/HANDOFF.md) · [Where this is going](ROADMAP.md)

[The E50 recovery rehearsal](docs/experiments/E50.md) took this further. Starting with two seed programs and fixed loaders, an emulated 48 KiB IBM PC running DOS 2 rebuilt the expanded DOS tools and cross-compiled six Linux x86-64 executables. The recovered Linux compiler reproduced all eight Wasm modules from its work disk.

[E58](docs/experiments/E58.md) repeated both builds with checked byte views. The PC produced 57 verified files. On DOS and Linux the resulting programs summed four bytes across a 64 KiB boundary and trapped an out-of-view read.

[E64](docs/experiments/E64.md) recovered the [typed view compiler](docs/experiments/E63.md) on a 48 KiB PC. DOS linked two phases, rebuilt both byte for byte and ran checked programs. A separate disk pair produced six Linux x86-64 tools. Start with the [recovery runbook](docs/runbooks/RECOVERY.md) to repeat the builds, or the [86Box runbook](docs/runbooks/86BOX.md) for machine setup.

[E65](docs/experiments/E65.md) introduces local structures with independent copies. The [Point example](tests/fixtures/point65.tw) compiled and ran on the 48 KiB PC using a staged compiler. See the experiment for the Node driver and DOS tests.

[E66](docs/experiments/E66.md) reduces the DOS compiler's memory requirement from 23,296 to 20,736 bytes. The 48 KiB PC linked both compiler phases and ran Point.

[E67](docs/experiments/E67.md) adds nested local structures. The 48 KiB PC compiled and ran a [rectangle copy](tests/fixtures/rect67.tw) with the larger E65 slot.

[E68](docs/experiments/E68.md) adds fixed arrays of integers or structures, checked indexing and `for` loops. A staged overlay compiler built the [four-point example](tests/fixtures/array68.tw) on the 48 KiB PC.

[E69](docs/experiments/E69.md) gives fixed arrays constant-time indexing and linear traversal in closed modules. Both experimental standalone emitters now accept 253 functions.

[Unladen WAT](docs/UNLADEN.md) tracks the removal of implementation limits against the [E68 baseline](docs/LIMITS.md).

## Try it offline

Open [the compiler](web/TurboWAT-E05.html) from a local checkout. Choose **Rebuild compiler** to compile the embedded source twice and compare each generation with the original. Edit a program, run it and save the resulting Wasm.

Open [the inspector](web/TurboWAT-E07.html) to explore that file, the frontend or the decoder itself. The inspector reads the selected module as data.

## Compile a program

The Node frontend accepts [direct import declarations](docs/experiments/E38.md) like those in the [interactive menu](examples/menu.tw). It builds the extended compiler in memory from the saved seed. Pass `bootstrap/module.wasm` explicitly to `tools/twc.js` to run the original import-free frontend.

With Node.js and a shell that supports binary redirection, run these commands from the repository root.

```sh
mkdir -p build
node tools/twc.js < examples/sum.tw > build/sum.wasm
node -e 'const m = new WebAssembly.Module(require("fs").readFileSync("build/sum.wasm")); console.log(new WebAssembly.Instance(m).exports.run(12))'
```

[sum.tw](examples/sum.tw) adds the first 12 odd numbers and prints `144` through the host. No package installation is needed.

On Windows, use `cmd /c "if not exist build mkdir build"` followed by `cmd /c "node tools/twc.js < examples/sum.tw > build/sum.wasm"` in PowerShell. The same Node command above runs the result.

## Emit a native function

From the repository root in a POSIX shell, compile [sum.tw](examples/sum.tw) and translate it to 8086 machine code.

```sh
mkdir -p build
node tools/twc.js < examples/sum.tw | node tools/emit86.js > build/sum.bin
```

The 243-byte result is a callable image for the [test harness](tests/native/check.py). It needs a caller to supply the argument in DX:AX. For a multi-function example, try [calls.tw](examples/calls.tw). The [E10 guide](docs/design/E10.md) explains the calling convention.

The [x86-64 emitter](docs/design/E23.md) handles the same bootstrap programs, including its own source. It produces raw code for a System V caller. Try the 60-byte arithmetic example or the 284-byte example with calls and a loop.

```sh
node tools/twc.js < examples/affine.tw | node tools/emit64.js > build/affine64.bin
node tools/twc.js < examples/calls.tw | node tools/emit64.js > build/calls64.bin
```

## Build the Linux toolchain

Use Node to seed three [standalone Linux x86-64 filters](docs/design/E24.md) and an [ASCII uppercase example](examples/upper.tw). On Linux x86-64, try the tools directly.

```sh
node tools/build24.js
printf 'Hello, TurboWAT!\n' | build/e24/upper
```

The native `twc`, `twe64` and `twp64` programs read standard input and write standard output. Together they can reproduce their own executables without Node, GCC or a linker. Use trusted filter code only.

A [48 KiB PC running MS-DOS 2.00 in 86Box](docs/experiments/E25.md) also produced all four Linux executables from source. On Linux, the floppy-built tools reproduced every executable byte for byte.

The [Linux application tools](docs/experiments/E37.md) run the same interactive Wasm programs as DOS. After preparing the E36 examples below, run `node tools/build37.js` and try `build/e37/menu` on Linux x86-64. Enter `1`, `2`, then `q` to quit.

## Build the DOS toolchain

Run `node tools/build11.js` to turn the saved Wasm frontend and the TurboWAT sources into three DOS filters in `build/e11/`. TWC compiles source to Wasm, TWE emits 8086 code and TWP wraps a callable filter in a DOS executable. The [E11 guide](docs/design/E11.md) shows how to repeat the build entirely on DOS.

For [dense output](docs/design/E13.md), run `node tools/build11.js -Oz`. The three DOS executables in `build/e13/` total **32,768 bytes**. For [compact output](docs/design/E12.md), use `-Os` and look in `build/e12/`. Omit the flag or use `-O0` for baseline output.

To emit one dense module, use `node tools/emit86.js -Oz` on the desktop or `TWE -Oz` on DOS with redirected files. For optimized output, use `-O2` with either emitter. See [local arithmetic](docs/experiments/E32.md), [direct branches](docs/experiments/E31.md) and [literal stores](docs/experiments/E30.md). All four standard builds support all four modes.

All standard modes check memory bounds. The [E33 experiment](docs/experiments/E33.md) adds `node tools/emit86.js -O2 --unchecked` and a separate DOS emitter for trusted programs with proven in-bounds accesses. Invalid addresses can silently corrupt memory. The original XT benchmarks showed no measurable speedup.

The [experimental small DOS build](docs/experiments/E18.md) rebuilt its three dense filters with **4 KiB of data RAM**. With [DOS version detection](docs/experiments/E20.md), its largest process reserves **24,432 bytes** including code space, loader, stack and program prefix. DOS and its environment need additional memory. These loaders use separate BIN files and require a trusted working directory. On one 360 KiB floppy the rebuild passed with [176 KiB on FreeDOS](docs/experiments/E19.md) and [64 KiB on MS-DOS 2.00](docs/experiments/E21.md) in an emulated XT. A smaller compiler code reservation brought the MS-DOS 2.00 rebuild down to **48 KiB total** on an emulated IBM PC.

With [two 360 KiB drives](docs/experiments/E34.md), the same 48 KiB PC rebuilt all three tools on B: and used them to produce a DOS compiler. The system disk in A: stayed byte-identical. The work disk had **184 KiB free** after the rebuild.

The [E35 application tools](docs/experiments/E35.md) turn a precompiled Wasm module importing `platform.write` into a standalone DOS program. A 48 KiB PC built the 672-byte executable and a 176 KiB XT ran it. The [example](examples/write.wat) prints `Hello, world!` from a buffer spanning both Wasm pages.

For [interactive DOS programs](docs/experiments/E36.md), run `uv run --locked python tools/build36.py` with GNU ELF binutils and WABT configured. Try `build/e36/MENU.EXE` under DOS. Enter `1` to increment the digit, `2` to double it or `Q` to quit. The [menu](examples/menu.tw) uses the new `platform.read` service and also accepts redirected input.

## Try command-line arguments

With Node and GNU ELF binutils configured, run `uv run --locked python tools/build39.py` and then `node tools/write35.js build/e39/GREET.WAS --name "Ada Lovelace"`. The [first libwat example](docs/experiments/E39.md) also runs as `build/e39/linux/greet` on Linux x86-64 and `GREET.EXE` on DOS.

## Combine arguments and redirected input

[TAG](examples/tag.tw) uses all three native services. Run `uv run --locked python tools/build40.py` to build the DOS and Linux versions. On Linux, try `printf 'hello\n' | build/e40/linux/tag "Build log"` to print `Build log> hello`. See [E40](docs/experiments/E40.md) for the DOS commands and import limits.

## Link a library

Run `uv run --locked python tools/build43.py` to stage the [three-unit example](examples/exports/). The [E43 guide](docs/experiments/E43.md) shows how to call named functions across units on DOS and Linux and interpret linker errors.

## Rebuild changed sources

Run `uv run --locked python tools/build49.py` to stage [incremental MKWAT](docs/experiments/E49.md) on DOS and Linux. Regenerate the script before each build. MKWAT compares source and Wasm bytes with saved copies, skips unchanged compilations and always resolves imports again.

## Use precompiled libraries

Run `uv run --locked python tools/build48.py` to stage [E48](docs/experiments/E48.md). List just `MAIN` in PROJECT.LST. The selector follows imports through precompiled Wasm files and writes the required modules to LINK.LST for DOS or Linux.

## Build a large Linux application

Run `uv run --locked python tools/build46.py` to stage [E46](docs/experiments/E46.md). On Linux x86-64, the streaming linker and packager produce a 162,914-byte executable that prints `A`. The linker uses an unnamed scratch file in `/tmp`.

## Build a large DOS application

Run `uv run --locked python tools/build47.py` to stage [E47](docs/experiments/E47.md). A 48 KiB DOS 2 PC can build the 67,584-byte executable. Use a larger machine to run it. The 256 KiB XT prints `A`.

## Working on the compiler

Run `uv run --locked python tools/build45.py` to stage a library that calls functions 127 and 128. [E45](docs/experiments/E45.md) supports 253 functions per unit including imports. The [E44 profile](docs/experiments/E44.md) retains a larger name pool for units of up to 126 functions.

For multi-unit stress tests, run `uv run --locked python tools/build42.py` to stage the 65-function demo and a 1,029-function project. The [E42 linker](docs/experiments/E42.md) reads individual Wasm files on DOS and Linux. [E41](docs/experiments/E41.md) remains available for preassembled link streams.

Start at [module.tw](src/frontend/module.tw) for the frontend or [decode.tw](src/backend/decode.tw) for the decoder. The [C seed](seed/) and [bootstrap binaries](bootstrap/) give independent starting points. Platform adapters live in [src/adapters/](src/adapters/).

With Node and uv installed, run `uv run --locked pytest -q -rs` from the repository root. See the [development guide](docs/DEVELOPMENT.md) for optional tools, test groups and build outputs.

## Find your way around

| Question | Start here |
|---|---|
| Can I compile files larger than 64 KiB? | [Experimental refillable input and output limits](docs/design/E16.md) |
| How much RAM do the tools use? | [DOS reservations](docs/experiments/E18.md), [resident layouts](docs/experiments/E15.md) and [language resource model](docs/design/E15.md) |
| How do I rebuild from source? | [Bootstrap](docs/bootstrap/BOOTSTRAP.md) |
| What can I write today? | [Current baseline and experiments](docs/language/TurboWAT-0.8.md#2-baseline-and-experiments) and [implemented grammar](docs/design/E05-DESIGN.md) |
| Where is the language going? | [Language design draft 0.8](docs/language/TurboWAT-0.8.md) and [bootstrap draft 0.7](docs/language/TurboWAT-0.7.md) |
| How fast are generated 8086 programs? | [XT execution benchmarks](docs/experiments/E26.md) |
| How does the 8086 backend work? | [Native code and segmentation](docs/design/E06-DESIGN.md) |
| How do I build and test the decoder? | [Development guide](docs/DEVELOPMENT.md) and [decoder design](docs/design/DESIGN.md) |
| How did we get here? | [Release history](docs/HISTORY.md) |

The native test harness executes machine code. Use trusted fixtures. The decoder accepts a restricted Wasm profile.

A Geoscientific Chaos Union project. The license is still undecided.
