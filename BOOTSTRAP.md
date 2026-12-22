# Recovering the compiler

The simplest thing to recover today is the frontend. The two starting points below meet at the same Wasm file.

## From a C99 compiler

From the repository root in a POSIX shell, build the readable seed and use it to compile the frontend source.

```sh
cc -std=c99 -Os front.c -o front
./front f1.wasm < module.tw
cmp f1.wasm module.wasm
```

## From a Wasm engine

The checked-in `module.wasm` can start this path even if the C compiler is unavailable. The Node host supplies the input and output buffers. To test a fresh C build instead, replace `module.wasm` in the first command with `f1.wasm`.

```sh
node twc.js module.wasm < module.tw > f2.wasm
node twc.js f2.wasm < module.tw > f3.wasm
cmp module.wasm f2.wasm
cmp f2.wasm f3.wasm
```

Successful comparisons are silent. They establish a fixed point for this source. Independent execution tests still matter because a compiler can reproduce its own mistakes.

## From DOS

Copy `TWC.EXE`, `module.tw` and `module.wasm` in binary mode. Use the DOS names `MODULE.TW` and `MODULE.WAS` for the latter two files. In a writable directory, run `TWC < MODULE.TW > NEW.WAS`. On exit status zero, compare the files with `FC /B MODULE.WAS NEW.WAS` if available.

This recovers the portable frontend. Rebuilding the DOS executable still uses the [C backend and host tools](E06.md). The DOS result has been tested under DOSBox.

## Recovery paths for the manual

A future reader starting with an assembler could build a small interpreter for the instructions used by the bootstrap compiler. Its first job would be to run the compiler long enough to produce native tools. The [opcode inventory](module-ops.txt) is a starting point. Module loading, memory, calls and I/O also need implementations.

A second path could start from a documented FPGA computer with a serial loader. The manual would need to account for synthesis tools and configuration as well as the CPU and memory map. An optional front-panel appendix could explore how few bytes someone would have to enter by hand before the serial loader takes over.

Those last two routes are design ideas. Neither has been demonstrated.
