# Recovering the compiler

The simplest thing to recover today is the frontend. The two starting points below meet at the same Wasm file.

## From a C99 compiler

From the repository root in a POSIX shell, build the readable seed and use it to compile the frontend source.

```sh
mkdir -p build
cc -std=c99 -Os seed/front.c -o build/front
build/front build/f1.wasm < src/frontend/module.tw
cmp build/f1.wasm bootstrap/module.wasm
```

## From a Wasm engine

The checked-in `bootstrap/module.wasm` can start this path even if the C compiler is unavailable. The Node host supplies the input and output buffers. To test a fresh C build instead, replace `bootstrap/module.wasm` in the first Node command with `build/f1.wasm`.

```sh
mkdir -p build
node tools/twc.js bootstrap/module.wasm < src/frontend/module.tw > build/f2.wasm
node tools/twc.js build/f2.wasm < src/frontend/module.tw > build/f3.wasm
cmp bootstrap/module.wasm build/f2.wasm
cmp build/f2.wasm build/f3.wasm
```

Successful comparisons are silent. They establish a fixed point for this source. Independent execution tests still matter because a compiler can reproduce its own mistakes.

## From DOS

Copy `bootstrap/TWC.EXE`, `src/frontend/module.tw` and `bootstrap/module.wasm` in binary mode. Use the DOS names `MODULE.TW` and `MODULE.WAS` for the latter two files. In a writable directory, run `TWC < MODULE.TW > NEW.WAS`. On exit status zero, compare the files with `FC /B MODULE.WAS NEW.WAS` if available.

This recovers the portable frontend. The original dense executable uses the C backend. The [E11 baseline build](../design/E11.md) can recover all three executables on DOS from a previous generation and the three TurboWAT sources. To create the first generation on a desktop, run `node tools/build11.js` from the repository root.

For the [compact build](../design/E12.md) pass `-Os` to the build script and every DOS emission step. For the [dense build](../design/E13.md) use `-Oz` in the same places. Use the current TWP to preserve command-line support in the rebuilt tools.

## Recovery paths for the manual

A future reader starting with an assembler could build a small interpreter for the instructions used by the bootstrap compiler. Its first job would be to run the compiler long enough to produce native tools. The [opcode inventory](module-ops.txt) is a starting point. Module loading, memory, calls and I/O also need implementations.

A second path could start from a documented FPGA computer with a serial loader. The manual would need to account for synthesis tools and configuration as well as the CPU and memory map. An optional front-panel appendix could explore how few bytes someone would have to enter by hand before the serial loader takes over.

Those last two routes are design ideas. Neither has been demonstrated.
