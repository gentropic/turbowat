# Recover TurboWAT on Linux x86-64

Start in the root of a trusted checkout or extract the recovery tar
into an empty directory. Run these commands there. Each build needs
a new output directory on a writable filesystem that permits execution.
Keep all inputs stable throughout. No network, package installation,
Node, Python, standalone Wasm runtime or installed TurboWAT is required.

## Prerequisites

Use a 64-bit Linux x86-64 host with procfs, memfd_create, /bin/sh,
mkdir, chmod, cmp and a working C99 toolchain with its usual headers,
runtime, assembler and linker. The default compiler is cc. Set CC to
one executable name or path to override it. Provide temporary storage
for the C compiler and the historical frontend. The archive contains
the project inputs only. Extract the data archive on an existing Linux system.
A Linux filesystem is preferable for the extracted files.

## Two starting points

With the frozen Wasm seed, run

~~~sh
sh tools/recover-linux.sh frozen
~~~

To start entirely from project source, run

~~~sh
sh tools/recover-linux.sh --source source
~~~

The second command also works when bootstrap/module.wasm is absent.
It first compiles seed/front.c with seed/io.h and runs the resulting
historical compiler on bootstrap/module.tw to regenerate module.wasm.
The first route omits that C compiler and uses the 6,132-byte Wasm file.

Both routes compile seed/recover.c, a small interpreter for the trusted
compiler subset. It checks that the seed recompiles its own source
byte for byte, compiles bootstrap/bridge.tw and runs the bridge to
compile the sixteen frontend units in tools/twc.units. The new frontend
must reproduce all sixteen modules. It then builds the emitter, driver
and linker. The interpreter runs the TurboWAT linker to produce twc.

The script runs twc to build twmake from tools/twmake.units. These two
executables rebuild both tools twice. Every generation must match its
parent byte for byte. A failed run leaves its directory for inspection.
Use another new directory for a retry. Trust only a completed run.

## Check and use the results

If you ran both routes, compare the products.

~~~sh
cmp bootstrap/module.wasm source/module.wasm
cmp frozen/twc source/twc
cmp frozen/twmake source/twmake
~~~

Use either successful pair. For the source route, this should print 42.

~~~sh
./source/twmake --make ./parts PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
./parts 40
~~~

Only twc and twmake are needed for subsequent native builds. From this
directory, use fresh output names to rebuild the installed pair.

~~~sh
./source/twmake --make --kit ./source/twc ./new-twc tools/twc.units
./source/twmake --make --kit ./source/twc ./new-twmake tools/twmake.units
~~~

## Instructions available during recovery

The interpreter checks every function body as it loads the seed, bridge
and the units in tools/twc.units. This includes uncalled helpers. It
reports the module, zero-based function index (including imports) and
decimal opcode for an unsupported instruction. Use the manifest to map
a module such as HOST back to its source file.

| Group | Accepted Wasm instructions |
| --- | --- |
| Control | block, loop, if, else, end, br, br_if, call |
| Locals and memory | local.get, local.set, i32.load, i32.load8_u, i32.store, i32.store8, memory.size, memory.grow |
| i32 comparisons | eqz, eq, ne, lt_s, gt_s, le_s, ge_s |
| i32 values and arithmetic | const, add, sub, mul, div_s, rem_s, and, or, xor, shr_s |

Blocks have empty signatures. Branches target blocks and loops with
empty operand stacks. Signed division truncates toward zero. Both signed
division and remainder trap on a zero divisor. For the minimum signed
integer and minus one, division traps and the remainder is zero.

This subset applies only to modules executed by seed/recover.c. Once
twc is native, the subsequent TWMAKE build and application programs
use the ordinary native compiler and backend.

## Trust boundary

Both paths share the host C toolchain, interpreter and maintained sources.
Byte equality checks reproducibility. Verify provenance separately.
The interpreter assumes trusted compiler modules, i32 functions with one
result, structured compiler control flow and one shared memory. It has
no sandbox or general Wasm validation. Never run it on downloaded modules
of unknown origin. This recipe covers Linux x86-64. DOS recovery and
bootstrapping the host C toolchain are separate projects.
