# Developing TurboWAT

Name work after the behavior it changes. Start with a small valid program,
a diagnostic or trap case and an observable result. Keep each change
reviewable. Update limits, design decisions and measurements with the code.

Implement parsing, language semantics, optimization and link decisions
in TurboWAT first. Use other languages for host I/O, bootstrap adapters,
independent references and tests. Identify any proposed cross-only
exception and its native acceptance test before implementation.

A feature is complete on a supported host when the self-hosted tools can
build and exercise it there. Test the installed tools with an empty PATH
and compare with an independent implementation where practical. Keep
cross-build prototypes and remaining dependencies explicit in the roadmap.

Derive capacities from the target format, available storage or a caller's
explicit budget. A starting buffer size is a tuning choice. Grow, stream
or spill when it fills. Keep bootstrap workspace sizes out of application
semantics. For a real boundary, name the resource, show the calculation
and test the last valid case and the first failure. Track any temporary
implementation restriction in [Unladen WAT](UNLADEN.md).

Include a limits review with each compiler change. Report what stopped
being a limit, any new or remaining restriction the change touches and
the host cost. Keep a case beyond the old boundary in the routine suite.
For calls, exercise source argument count, lowered slot count and nesting
independently. A test size is evidence of capacity, never a language rule.

## Source and bootstrap

Edit the [frontend](../compiler/frontend) and [backend](../compiler/backend)
directly. A build must never patch TurboWAT source text. Keep orchestration,
file access and platform adapters outside the language implementation.

The following steps describe the Node cross-build. For an independent
Linux x86-64 bootstrap with C99, see [recovering the kit](#recovering-the-kit).

1. Node instantiates the frozen [seed](../bootstrap/module.wasm) to compile
   [bridge.tw](../bootstrap/bridge.tw). Keep both bootstrap sources stable.
   The seed source is [module.tw](../bootstrap/module.tw). The original
   C sources in seed/ remain available for independent investigation.
2. The bridge compiles sixteen files individually. STREAM handles buffered
   input and patchable output. LEX contains token, symbol, type and address
   operations. WIDE emits wide arithmetic. TYPES handles layout, symbol
   declarations, operator reduction and conversions. FOLD evaluates constant arithmetic. NUM handles numeric
   intrinsics, byte literals and constant expressions. PCKD interns
   dimensions, reads declarations and emits narrow accesses. SHAPE
   resolves paths and passes borrowed base and count pairs. INIT checks
   and emits aggregate constants and defaults.
   CALL resolves receiver chains, plans calls and emits them.
   EXPR parses expressions. VALUE handles aggregates and byte views.
   SLICE builds local slices, decodes strings and opens iteration loops.
   STMT handles bindings, assignment and control. PREFIX writes the Wasm header
   and early sections. MODULE reads declarations and drives emission.
3. [host.js](../compiler/host.js) binds refill and write hooks and imports a
   shared memory in the in-memory Wasm instances. The stored modules stay
   unchanged. The current compiler rebuilds all sixteen and checks byte equality.
   Keep the compiler sources within the bridge language until a deliberate
   bootstrap upgrade. Some imported symbol names still carry numeric suffixes
   for binary compatibility.
4. The resulting frontend compiles the backends, linker and packagers.
   [tw.js](../tw.js) rebuilds from source on each invocation. The default
   output directory for `build` is build/compiler. Use an empty output
   directory for isolation. Generated files are disposable.

## Recovering the kit

Follow the [standalone instructions](runbooks/SEED.md) to recover the kit
directly from this tree. To make a deterministic uncompressed ustar archive,
use a new output path in an existing directory.

~~~sh
python tools/pack_recovery.py build/twseed.tar
~~~

Extract with `tar xf twseed.tar` in an empty directory on Linux.
The [packer](../tools/pack_recovery.py) follows both unit manifests and
adds the two seed routes, the recovery scripts, instructions and a
two-unit application. Python is only used for packaging and testing.

On Linux x86-64 with a C99 compiler, run the interpreter checks and
both recovery routes directly from the checkout. The test creates a
fresh archive under a temporary directory.

~~~sh
python3 tests/test_recovery.py --checkout
~~~

To test an existing trusted archive directly, use

~~~sh
python3 tests/test_recovery.py build/twseed.tar
~~~

Append the prepared [cross-build directory](#standalone-linux-compiler)
as a second argument to compare the compiler and example ELF against
Node. The test extracts into two separate temporary roots. The frozen
route excludes the historical C frontend and its header. The source
route excludes every Wasm binary. It checks all three generations, compares
the two kits, runs the example, and verifies rejection of a truncated
seed and a mismatch between seed and source. Use trusted archives only.

## Verification

For each compiler change, name the host, tool and artifact under test.
Compare one working case and one failure against an independent path.
Use the [native parity procedure](#independent-checks) for x64 claims.
Record unavailable hosts explicitly. A successful cross-build establishes
image generation only. A matching default build cannot establish support
for a new option.

For ordinary language work, run the focused suite below and the
[standalone compiler checks](#independent-checks). Several suites mix
frontend and platform checks, so select the relevant cases explicitly.

~~~sh
node --test --test-skip-pattern='8086|nested returns, loop jumps|DOS|extended overlays|resident filter packaging|wide function indices|rebuild (dos|near|[a-z]+86$)' tests/compiler.test.js tests/initializers.test.js tests/memory.test.js tests/borrow.test.js tests/wide.test.js tests/slices.test.js tests/fixed.test.js tests/enums.test.js tests/cleanup.test.js tests/prune.test.js tests/twbox.test.js tests/edition09.test.js tests/arithmetic.test.js tests/recovery09.test.js tests/reuse09.test.js
~~~

Run `python -m pytest tests/test_compiler64.py tests/test_x64_codegen.py tests/test_twbox.py -k "not dos" -m "not binutils"`
for the full x64 compiler and TWBox checks without DOS or a reference
assembler. The [TWBox tests](../tests/test_twbox.py) also build from a
copy with the DOS tools absent and check the exit status and remaining
outputs when a requested backend is unavailable.

Keep DOS recovery testing for work specifically targeting that platform.
The optional command is `python -m pytest -m recovery48 tests/test_toolchain.py tests/test_twbox.py`.
An unfiltered pytest run includes recovery and other platform checks.
The [host inventory](design/HOSTS.md#what-still-depends-on-the-host)
distinguishes their requirements from language support.

### Broader toolchain checks

The [compiler review](design/REVIEW.md) covers architecture, measured
scaling, generated code and readiness for language changes. Run
`node tools/bench_review.js` and `uv run --locked python tools/bench_review.py`
to repeat its probes.

For [enum dispatch](design/TYPES.md#tagged-enum-storage-and-dispatch),
run `node tools/bench_match.js build/match` to generate Linux x86-64
programs and print the mode, variant count, Wasm bytes and native code
bytes. Run `python3 tools/bench_match.py build/match` on Linux to check
the results and report median nanoseconds per iteration. Supply a second
build directory to interleave comparisons. Each process cycles through
all tags over 1,048,576 iterations. Timings include startup, indexing,
subject copying, the chosen arm and accumulation. They are descriptive
measurements, never test thresholds.

The [compiler host review](design/HOSTS.md) records the dependency
inventory and native migration tests. With the DOS prerequisites below,
run `uv run --locked python tools/bench_hosts.py` to measure fresh CLI
launches, warm compilation, peak process RSS and overlay traffic.

~~~sh
node tw.js build
node --test tests/*.test.js
node tools/bench.js
node tw.js dos
uv sync --locked
uv run --locked python -m pytest -p no:faulthandler -q
~~~

The first four commands require only Node. Benchmarks report medians of
21 warmed in-process runs and byte counts. They exclude process startup
and disk emulation. Record the machine and runtime when comparing changes.

For [calling convention measurements](design/ABI-BENCH.md), run
`node tools/bench-abi.js` on an idle machine. Separately, run
`uv run --locked python tools/bench_abi.py` with the DOS prerequisites
below to compare native code, stack writes and compiler I/O. Both print
JSON. The test suite checks the fixture results without timing thresholds.
Use `node tools/bench-abi.js --selection` to compare automatic lowering
against both explicit forms across 240 signatures and call patterns.

The Node 8086 and DOS emit commands accept `-O0`, `-Os`, `-Oz` and `-O2`.

Run `node tw.js dos` to cross-build in build/dos, or pass an output
directory. Node runs the Wasm tools and forwards the near linker's
unit and call events to [LOADER86](../compiler/backend/loader86.tw).
TurboWAT partitions the overlay image, emits the host code and gates,
patches calls and packages both MZ loaders. The command prints the
overlay bounds and code slot as JSON. The [Python adapter](../tools/dos.py)
keeps benchmarks and the emulator harness on the same production path.

### Disk-backed DOS tools

`node tw.js dos` also builds five recovery commands and the separate [AWS application linker](TWBOX.md#try-it). To relink
from trusted compiler units, work in a fresh writable directory with
`UNITS.LST` and its sixteen `.WAS` files. Keep the original tools and
outputs separate. Run each line only if the previous command succeeded.
Use ordinary seekable files for redirection. Discard partial outputs on
error. The compiler link needs room for both the plan and scratch.

```bat
AWL < UNITS.LST > C.PLN
AWP < C.PLN > AWC.EXE
AWB < C.PLN > AWC.BIN
```

TWE opens `TWE.BIN` in the working directory by default. Supply a
single unquoted path to load the matching image from elsewhere. The
loader trims leading and trailing spaces and tabs. Only use trusted
images. DOS truncates redirected output before loading an executable,
so always write a replacement to a different file from the input image.

To reproduce the emitter with the seed on A, copy the backend `stream.wasm`
to `EMIT.WAS` in the work directory. The frontend unit `STREAM.WAS`
is a different module.

```bat
A:\TWE A:\TWE.BIN < EMIT.WAS > TWE.BIN
AWE < TWE.BIN > TWE.EXE
```

AWX wraps raw -Oz code produced by TWE. Select L for NEAR, P, B or E
for LOADER86, or X for DISK86 itself. For example, with the seed on
A and a copy of its AWC.BIN in the current directory on B, rebuild
the wrapper from source as follows.

```bat
A:\AWC < A:\DISK.TW > DISK.WAS
A:\TWE A:\TWE.BIN < DISK.WAS > DISK.BIN
A:\AWX X < DISK.BIN > AWX.EXE
```

Run `python -m pytest tests/test_disk86.py` with Unicorn to compare
the plan and files with Node, exercise short transfers and check
scratch cleanup. See [storage measurements](design/HOSTS.md#disk-backed-dos-tools).
This check uses an emulated DOS file interface. Booting DOS with
two bounded disk images is a separate test.

### DOS recovery rehearsal

Run `python tests/dos_rebuild.py` from the checkout with Node and
Unicorn installed. Node prepares the seed and expected files. Python
supplies DOS services and schedules commands. The 8086 programs
produce the new Wasm, raw code and executable files. The harness checks
the seed inputs, compares nine files per generation and starts a fresh
work directory for generation two. The shim resolves the default image
against the seed directory for each generation. Pass `--extended` for
five extra units or `--work` for ten. Both stress kits need a separate
plan disk. The harness measures live 1 KiB
clusters on B for both placements of C.PLN. These figures exclude
probe files. The ten-unit test requires the combined peak to exceed
354 clusters and the split peak to fit in each generation.

To prepare **local** 360 KiB images, set STARSTEREO to the directory
containing `release/fat12.mjs`. Use the [archived setup](runbooks/86BOX.md)
for BOOT.BIN, IO.SYS, MSDOS.SYS and COMMAND.COM in build. Choose a new
destination directory. Keep the DOS files and images outside Git.

```sh
node tw.js dos build/dos-native
node tools/dos-floppies.mjs build/dos-native build build/dos-media
```

Keep each generated set together. With the local DOS 2 files the
standard kit uses two bootable source volumes (237 and 198 of 354
data clusters, or 238 and 199 with the memory probe). B starts with
the matching compiler overlay (81 clusters). Its filename tracks
volume order. The launcher stays on A unless moving it to B as
TWSEED.LDR saves a disk. Boot a write-protected copy of A.img with
a fresh writable copy of B.img. Run `A:RECOVER` from the root.
The batch restores AWC.BIN and, when present, AWC.EXE on B and
removes these seed files from B before linking. Use a fresh set
for each generation. The batch passes `A:\TWE.BIN` explicitly
so TWE can run from A while writing its replacement on B.

The `--timed` layout keeps one uninterrupted boot (348 clusters on A).
TWE.BIN stays on A to leave room for the linker on B. The builder stages
the first sources on B, currently STREAM.TW, LEX.TW, WIDE.TW, TYPES.TW and FOLD.TW.
The batch deletes each staged copy after successfully compiling it.

When the kit outgrows A.img, the builder writes A2.img, A3.img and so
on. Each is bootable and carries its own batch file. Keep B mounted
and writable throughout. Wait for the batch to finish and return to the
DOS prompt before changing A. Insert the indicated volume and run
`A:RECOVER` again. Only the last volume links and packages the tools.
A wrong volume reports an order error. Retry with the requested disk.
After a failed or interrupted compilation start over with a fresh B.

For a separate writable link disk, append `--work` to the image builder.
The source volumes remain write-protected. After the final compilation
keep B in place, insert a fresh **writable** copy of PLAN.img in A and
run `A:RECOVER`. The batch leaves C.PLN on that disk for inspection.
Use a fresh PLAN and B for each attempt. A used PLAN with C.PLN still
present is refused before the batch changes B. The standard layout
keeps the plan on B and needs no writable disk in A.

For an unattended rehearsal, also provide build/MEM2.COM and set
DOSBOX to the DOSBox-X executable. Run from the checkout with a
new output directory. On zero-gravitas load the settings above.

```sh
node tools/boot-dos.mjs build/dos-native build build/dos-proof
```

To exercise both volume changes and 32-bit file positions, generate a
[stress kit](../tests/extended-dos.js). Five small source units move
MODULE to offset 89,730. With the memory probe and a separate link plan,
A uses 336 clusters, A2 uses 68 and PLAN starts with 82.
Run from the repository root with fresh output paths.

```sh
node tests/extended-dos.js build/extended-kit
node tools/boot-dos.mjs build/extended-kit build build/extended-proof 165 --work
```

To test a build that outgrows a single work disk, use the larger kit
and the separate plan layout together. The runner boots PLAN last and
compares its C.PLN with the Node linker's output. Each original file on
PLAN must survive intact.

```sh
node tests/extended-dos.js build/large-kit --work
node tools/boot-dos.mjs build/large-kit build build/large-proof 165 --work
```

The runner generates private images with `--probe`. For the regular kit this replaces
RECOVER.BAT with AUTOEXEC.BAT and adds MEM.COM on each boot volume.
Timing requires one uninterrupted boot per generation. The builder
rejects multi-volume kits in `--timed` mode.
DOSBox-X boots silently at maximum cycles. It holds the images open
until exit. Allow 120 seconds per boot or append a different positive
limit in seconds. If the guest runs out of time, retry in a new
directory with a larger limit. Keep the run directories for inspection.

Each boot must report 48 KiB through the BIOS, DOS 2.x and a
23,504-byte free block. The runner boots each A volume in order with
the same B. Between boots it checks the compiler overlay and every
completed Wasm file against the cross-build. The verifier compares
every source volume byte for byte, checks both FAT copies on B, follows
the cluster chains and compares all nine outputs against the original
kit. The second generation uses seed binaries
extracted from the first work disk, unchanged sources and a fresh B.
DOS timestamps can differ between work disks. The conventional memory
limit leaves extended memory configured in DOSBox-X. For hardware
timing and an installed RAM limit use [86Box](runbooks/86BOX.md).

### Reference tools

The full tests use Python 3.11+, Unicorn and GNU ELF binutils supporting
i386 for [reference builds](../tests/dos_gnu.py). Set AS, LD and NM
to the tool paths when necessary. On zero-gravitas, load the local
settings with `. ./build/zero-gravitas.ps1` in PowerShell.

AWC and TWE use [paged records](design/STORAGE.md).
Redirect stdin from an ordinary file and keep the working directory
writable. The storage notes include the full DOS stress test command.
The tests emulate the loaders with guarded memory and DOS file services.
Compare status, result, traps and memory with Node and both native targets.

[Native area32 linking](design/ABI.md#native-area32-linking) emits
gates in TurboWAT for both targets. Pass `--gnu-reference` after
`--typed` for the 8086 comparison or after `--x86-64` for System V.
GNU tools remain necessary for the independent reference comparisons. Run
`uv run --locked python -m pytest -q -k "typed_near or native_area"`
to compare the original Wasm graph with both native images in Unicorn.
The test harness supplies separate page mappings and checks memory as
well as results. The 8086 bootstrap continues to use the raw link path.

[Checkpoint hashes](../tests/checkpoint.json) are SHA-256 of reference
outputs. The original baseline is 19c4baa. The nested copy fixture comes
from 378013b. The frontend, native emitters, near linker and DOS tools
reflect [frame ownership](design/TYPES.md#measurements), the
[memory changes](design/MEMORY.md#resource-evidence) and
[growable tables and aggregate overlays](design/STORAGE.md#measurements). The frozen
bootstrap decoder still recognizes only its earlier call subset.
Investigate differences before updating individual
entries. Explain intentional code changes with a semantic regression test,
the size delta and the applicable host budget. Never regenerate the
reference automatically in a normal build.

## Historical builds

The local branch `codex/experiments` preserves the complete tree at
`19c4baaecace0b69f1dd8e16adcaf7a09d677fd1`. Git history also retains this
ancestor. To work on the historical suite without changing your checkout,
use a separate directory.

~~~sh
git worktree add --detach ../turbowat-history 19c4baa
~~~

Follow that checkout's docs/DEVELOPMENT.md and docs/runbooks/RECOVERY.md
for full floppy rebuilds, platform demos, browser tools, the incremental
build driver, segmented linking and cross-host experiments. Private ROMs,
system disks and machine settings are separate. See the [86Box notes](runbooks/86BOX.md).
The active host and guarded tests establish compiler and binary parity.
A full small-machine recovery claim still requires the boot and disk tests.

## Native Windows driver

Build the driver with a [current compiler](#standalone-windows-compiler)
from this checkout. The script selects the [application units](../tools/tw.units)
and uses only PowerShell and `twc.exe`. An older compiler from before
the TW bundle format needs to be updated first.

~~~powershell
.\tools\rebuild-windows.ps1 .\twc.exe .\tw.exe -Tw
.\tw.exe compile examples\methods.tw -o methods.wasm
.\tw.exe build examples\methods.tw -o methods.exe
.\methods.exe 20
.\tw.exe run examples\methods.tw 20
~~~

Both runs print 42. You can copy `tw.exe` alone to another Windows x64
machine. Keep `twc.exe` for rebuilding the tools.

- `compile` writes the normal Wasm module. Omit `-o` for binary stdout.
- `build` requires a named output. It emits a PE32+ console program.
- `run` accepts an optional decimal argument and defaults to zero. It
  compiles through Wasm to native code in memory and prints the result.
  No temporary module or application is written. Only use trusted source.
  Code runs inside the driver with its process permissions.

The native driver handles one wasm32 source with a direct exported
`run(i32) -> i32`. In-memory `run` requires an import-free program.
`build` also supports the [Windows stream services](TWBOX.md#try-it)
used by TWBox. Windows TWMAKE can build that same unit with or without
its cache. Other imports require explicit providers in a TWMAKE graph.
Invalid application inputs return 72. In-memory execution requires
permission to make code executable. Failure to do so returns 73.
The same argument bounds, trap status and memory costs apply as for
the [standalone program](#windows-x64-applications).

## Linking platform services

[MAIN](../examples/streams/main.tw) imports a function from
[PRINT](../examples/streams/print.tw). Both import argument and output
services. Pass the entry unit last. The result prints `second` and then
`first`, one per line.

~~~sh
./twmake --make reverse PRINT=examples/streams/print.tw MAIN=examples/streams/main.tw
./reverse first second
~~~

~~~powershell
.\twmake.exe reverse.exe PRINT=examples/streams/print.tw MAIN=examples/streams/main.tw
.\reverse.exe first second
~~~

Each unit calling a built-in service needs the [TWBox layout](TWBOX.md#memory-and-interfaces)
and exact area32 signature. Other units can use their normal layouts.
Only the final unit needs a direct `run(i32) -> i32`. A library alone
can bring in the stream runtime. The entry receives zero and returns
the process exit code. An explicit provider named `platform` handles the
whole namespace, including errors for missing exports. Without any
built-in imports the usual numeric program interface still applies.

An offset always names bytes in the unit making the service call. Pass
a value or a file handle across a unit boundary. Passing an integer offset
does not transfer the buffer it refers to. In the Wasm host, use
`require('./runtime/streams').units({PRINT,MAIN},args,io)` with the
results of `compileUnit`. Plain linking supplies no host services.

For a typed DOS cross-build, run these commands in a POSIX shell from
the checkout. Keep the generated Wasm files together with their .twi
interfaces. The same plan works with `x86_64.wasm --elf64` or
`x86_64.wasm --pe64` in place of `near.wasm 256 --dos-streams`.

~~~sh
node tw.js build build/reverse
node tw.js compile examples/streams/print.tw -o build/reverse/PRINT.WAS --unit PRINT
node tw.js compile examples/streams/main.tw -o build/reverse/MAIN.WAS --unit MAIN
(cd build/reverse && printf 'PRINT\nMAIN\n' | node ../../tools/link.js near.wasm 256 --dos-streams > REV.EXE)
~~~

The DOS stream cross-linker prunes from `run` and allocates one or two
fixed pages per surviving unit and a shared stack. Platform imports
require two pages. A client with only frame storage can use one.
Use `--prune` with `tools/link.js` for a closed typed raw graph when
the caller does not depend on a stable unit layout.
Both the linked code and the adapter must fit one 64 KiB code segment.
The standalone DOS AWS linker still consumes one raw Wasm unit.

## Local modules on Windows and Linux

Give native TWMAKE one entry file in place of a list of named units.
For example, with a matching tool built as described below, run

```powershell
New-Item -ItemType Directory -Force build\echo-cache | Out-Null
.\twmake.exe --make --cache build\echo-cache build\echo.exe src/echo.tw
.\build\echo.exe hello "two words"
```

```sh
mkdir -p build/echo-cache
./twmake --make --cache build/echo-cache build/echo src/echo.tw
./build/echo hello 'two words'
```

Both print `hello two words`. Omit the cache option to build cleanly.
The cache also holds [typed provider headers](design/HOSTS.md#header-cache)
in `.thi` files. TWMAKE regenerates missing, stale or damaged headers.
In the 0.9 declaration region before functions, types and constants may
refer to later declarations. TW0050 identifies the reference closing a cycle.
The entry directory is the root for the entire graph. In a 0.9 file,
place local imports after memory and frame declarations and before data
declarations and quoted host imports. For example, `import geometry.point`
opens `geometry/point.tw` relative to the root and binds `point`.
Use `import geometry.point as vec` to write `vec.Point` or `vec.add(p)`.
Export each public declaration explicitly. Import a module directly when
its types occur in a signature you consume, even if another module already
imports it. Local imports require TWMAKE. Existing explicit unit lists
remain available for projects with hand-written interfaces.

## Native Windows TWMAKE

Start with a current [standalone compiler](#standalone-windows-compiler).
The PowerShell script assembles the trusted tool bundle. After that,
`twmake.exe` needs only Windows and the project sources.

```powershell
.\tools\rebuild-windows.ps1 .\twc.exe .\twmake.exe -TwMake
New-Item -ItemType Directory -Force build\sum-cache | Out-Null
.\twmake.exe --cache build\sum-cache build\sum.exe PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
.\build\sum.exe 40
```

The result is 42. Repeat the build to see `up to date`. Omit
`--cache build\sum-cache` for a clean build. An optional leading
`--make` matches the Linux application command. Quote an entire
`NAME=path` argument if it contains spaces. The last unit provides
`run(i32) -> i32`.

Use trusted sources, a stable tree and a private cache directory per
project. Keep sources, the tool and the output outside the cache.
Allow one writer per cache and leave the sibling `.twtmp` names free.
An unsuccessful build can update individual cache files. The next
build verifies them again. See the [host design](design/HOSTS.md#native-twmake-on-windows-x64).

## Rebuild the Windows kit

A current native Windows TWMAKE and a trusted source checkout suffice.
Run these commands from the checkout root, using new output names so
the current tools remain available. The commands work with an empty
PATH and require no script interpreter.

```console
.\twmake.exe --kit next-twc.exe tools\twc-windows.units
.\twmake.exe --kit next-tw.exe tools\tw.units
.\twmake.exe --kit next-twmake.exe tools\twmake-windows.units
.\next-twmake.exe --kit third-twmake.exe tools\twmake-windows.units
```

For the same sources and tool revision the two TWMAKE images should
match byte for byte. The [native test](../tests/test_compiler64.py)
does this for all three tools. Windows TWMAKE includes its own compiler
linker, so omit the separate compiler argument used on Linux.

Each kit build is a clean build. Paths in the manifest are relative
to the working directory. Use one `NAME=source` row per unit, with LF
or CRLF endings. A leading `TW` or `MK` line selects the application
driver or builder. The compiler manifest starts directly with units.
Only use trusted manifests and sources with this private linker.

If upgrading from a builder without `--kit`, first obtain a current
[standalone compiler](#standalone-windows-compiler), then bootstrap
TWMAKE once with `rebuild-windows.ps1 -TwMake`. Older compiler linkers
lack the extra entry points needed by the current builder.

## Windows x64 applications

With Node.js 24 and the checkout, build a single unit that exports
a direct `run(n:i32) -> i32`. The command can cross-build on other
hosts. It uses neither LLVM nor a Windows SDK.

~~~powershell
node tw.js build windows examples/methods.tw -o methods.exe
.\methods.exe 20
~~~

The console program accepts an optional decimal argument (default 0),
interprets values from −2147483648 through 4294967295 as i32 bits and
writes the signed result followed by LF. The example prints 42.
Exit codes are 0 for success, 64 for invalid arguments, 70 for a guest
trap, 71 for allocation failure and 74 for output failure.

A unit importing the [TWBox platform services](TWBOX.md#memory-and-interfaces)
instead receives the Windows stream adapter. It requires `frames area32 auto`
or equivalent area32 imports, two fixed memory pages and a direct
`run(i32) -> i32`. The driver passes zero and exits with the return value.
The Node CLI, native `tw.exe build` and Windows TWMAKE all use the
[TurboWAT adapter](../compiler/backend/win64.tw). The native tools
require only Windows. The reference build separately assembles the Windows
adapter with GNU ELF AS and LD for byte comparison. Select that path
with `node tools/twbox.js DIR --all --target windows --reference`.

~~~powershell
node tools/twbox.js build/twbox --wasm
node tw.js build windows build/twbox/twbox.tw -o build/twbox-win64.exe
.\build\twbox-win64.exe wc -l README.md
~~~

For multiple typed units, pass the same checked unit plan and emitter
to `tools/link.js` as for `--elf64`, selecting `--pe64` instead. The
[PE writer](../compiler/backend/pe64.tw) consumes the combined memory
size as an eight-byte little-endian integer followed by the trusted
position-independent [APP64 graph](../compiler/backend/app64.tw).
It emits read-only import data and executable, read-only text. The
entry code obtains the Unicode argument vector, allocates zeroed
read/write memory and calls the root gate. VirtualAlloc commits the
sum of all declared memory maxima plus eight bytes per unit. A large
declared maximum can exhaust the Windows commit budget even when
the program touches very little memory.

The [native tests](../tests/test_compiler64.py) run the two-unit
area32 example, signed and unsigned argument boundaries, invalid
arguments, a trap and the methods example. The application and compiler use different
entry conventions. The compiler carries its own PE writer and driver.

## Standalone Windows compiler

From the checkout root, use Node.js 24 to make the first Windows x64
compiler on any supported build host. Skip this command if you already
have a trusted `twc.exe` for this version.

~~~powershell
node tw.js host windows -o twc.exe
~~~

On Windows, compile a source file and rebuild two generations with
PowerShell. The script needs the source tree, a writable temporary
directory and an existing destination directory. Use distinct paths.

~~~powershell
.\twc.exe examples\methods.tw -o methods.wasm
.\tools\rebuild-windows.ps1 .\twc.exe .\second.exe
.\tools\rebuild-windows.ps1 .\second.exe .\third.exe
Get-FileHash .\twc.exe, .\second.exe, .\third.exe
~~~

The three hashes should match. Only the original cross-build uses Node.
These commands require no C compiler, LLVM, Windows SDK or installed Wasm
runtime. This is a rebuild from an installed compiler. For recovery
starting with source alone, see the [Linux workflow](runbooks/SEED.md).

The [bootstrap script](../tools/rebuild-windows.ps1) uses the same
[Windows compiler manifest](../tools/twc-windows.units) as TWMAKE. It assembles a temporary binary
bundle of unit names and Wasm and passes it to `twc --link bundle -o
child.exe`. Use only trusted compiler bundles. The internal linker
expects the compiler graph and its private ABI. Use `-Tw` to build the [native driver](#native-windows-driver).
Use `-TwMake` to build [Windows TWMAKE](#native-windows-twmake).

Omit `-o` for binary stdout. Prefer `-o` in PowerShell to avoid text
conversion in older shells. The compiler accepts Unicode paths, stages
named output in an exclusively created sibling `.twtmp` file and
replaces the destination only after success. An occupied temporary
name aborts publication without changing either file.

Run `python -m pytest tests/test_compiler64.py` to check the
[Windows driver](design/HOSTS.md#windows-x64-compiler), native rebuilds
and agreement with the reference corpus.

## Standalone Linux compiler

Use `node tw.js host linux -o build/twc` with a writable build directory.
The [bootstrap driver](../tools/compiler64.js) needs only Node and
the checkout, including for a Windows cross-build. Copy twc to
Linux x86-64 and give it execute permission if the transfer loses
the mode. Run `./twc source.tw -o output.wasm`, or omit `-o` for stdout.

### Rebuilding from an installed compiler

From a clean source tree on Linux x86-64, with `twc` in the current
directory, the only programs needed for these two builds are the shell
and the compiler. The script uses shell builtins and a pipe.

~~~sh
PATH=/nonexistent /bin/sh tools/rebuild-linux.sh ./twc ./second
PATH=/nonexistent /bin/sh tools/rebuild-linux.sh ./second ./third
cmp twc second
cmp second third
~~~

A matching source revision should reproduce the same bytes.
The [linker](../compiler/backend/link64.tw) regenerates the ELF, code
and jumps. After editing [driver64.tw](../compiler/backend/driver64.tw),
rebuild once to install the new emitter and again to use it for the
startup code. Compare the second and third generations. The GNU
reference in runtime/compiler64.s is used only by tests. The internal `--link` mode is for trusted
compiler modules only. Use fresh output paths for rebuild tests.

To build and test a local application with the installed compiler,
follow the [native TWMAKE runbook](design/HOSTS.md#native-twmake-on-linux-x86-64).
Once both tools are installed, the two [compiler](../tools/twc.units)
and [TWMAKE](../tools/twmake.units) manifests are enough to select the
kit graphs. Use a matching trusted compiler and source tree. The output
names must be separate from the installed tools.

~~~sh
./twmake --make --kit ./twc ./second tools/twc.units
./twmake --make --kit ./twc ./second-make tools/twmake.units
./second-make --make --kit ./second ./third tools/twc.units
./second-make --make --kit ./second ./third-make tools/twmake.units
cmp second third
cmp second-make third-make
~~~

The verification step below also runs these two generations in separate
directories containing only sources and manifests. Python sets up the
directories, starts each build and compares the results. Each build
runs only the installed native tools. The test compares both executables
to their parents, then compares all 16 source units as plain Wasm and
as Wasm with TWI4 across generations. It runs application and cache
tests with the last TWMAKE and checks application output against Node.

### Independent checks

[Instruction selection tests](../tests/test_x64_codegen.py) send the same
Wasm to V8 and the TurboWAT x64 emitter. Unicorn executes the native
image. Check the result, trap and guest bytes, then count actual stack
writes on a short arithmetic and branch example.

The [cross-host test](../tests/test_compiler64.py) has three phases.
Use an isolated directory for its generated files. The full `prepare`
builds modern TWBox fixtures and tests the x64 backends and decoder.
Use `prepare-all-backends` instead to include every backend source in
the Wasm comparison corpus without changing the TWBox targets.
Run prepare and
relink in the same build environment. Run verify with Python 3 on
Linux x86-64. It copies the executable to a temporary directory and
runs two native rebuilds and a reordered graph with an unusable PATH.
It also checks failed links against a pre-existing output file. No Node installation or
shared libraries are required by the compiler.

For a frontend change, the focused route also builds native TWMAKE,
compiles [inferred.tw](../examples/inferred.tw),
[labels.tw](../examples/labels.tw) and [unpack.tw](../examples/unpack.tw),
and runs each with three inputs. It also checks [cross-unit diagnostics](design/HOSTS.md#cross-unit-type-diagnostics)
on clean and cached builds in text and JSON, including preservation of a previous executable.
It runs linked TWBox cat and wc, without building the entire application matrix.

~~~sh
python tests/test_compiler64.py prepare-language build/language
python3 tests/test_compiler64.py verify-language build/language
python tests/test_compiler64.py relink build/language
~~~

On Linux x86-64, `verify-language` also runs the checkout recovery test
and compares the recovered twc byte for byte with the prepared compiler.
Use the same source revision for both commands. If CC (default cc) is
unavailable, verification reports a skip and the native checks alone
cannot establish recovery. Run the explicit checkout test on a C99 host
before claiming recovery. Changes to the [interpreter subset](runbooks/SEED.md#instructions-available-during-recovery)
must cover decoding, execution and the relevant traps.

For Windows language parity, choose a fresh directory. The verifier uses
an empty PATH for the standalone tools, compares two native rebuilds,
checks the isolated `tw` driver and invokes TWMAKE on the cleanup and
UTF-8 examples and linked wc. It also verifies that a private import fails
without replacing the working application.

~~~powershell
python tests/test_compiler64.py prepare-language build/language-win
python tests/test_compiler64.py verify-windows-language build/language-win
~~~

Use the full integration route for application and build-system work.

~~~sh
python tests/test_compiler64.py prepare build/native-reference
python3 tests/test_compiler64.py verify build/native-reference
python tests/test_compiler64.py relink build/native-reference
~~~

On zero-gravitas prefix the middle command with
`wsl.exe -d Ubuntu --exec` from the repository root. Alternatively
transfer the prepared directory to the lab and bring it back after
verification. The final command checks the rebuilt Wasm against
tracked checkpoints before executing the rebuilt emitter and linker and comparing
the entire ELF. It also supplies a build setting to the native-produced
frontend modules and checks their output against an explicitly declared
value compiled by the installed driver. Pytest runs all three phases on Linux x86-64 and
the cross-build and ELF checks elsewhere.

For timings and a Linux /proc snapshot during linking, run
`python3 tools/bench_compiler64.py build/native-reference` on Linux
after prepare. This measures fresh processes using cached input files.

Installed `twc` compiles source to Wasm and rebuilds the compiler.
Use installed `twmake` for typed native application links. The Node path
still supplies JSON `.twi` sidecars and standalone Wasm pruning. See the [host contract](design/HOSTS.md#linux-x86-64-compiler).

## Native upgrade check

Use the last published native compiler to build the edited source on
each host. Repeat with the resulting compiler. Compare both compiler
images and both TWMAKE images byte for byte. The separate seed check
can pass even when the previous compiler cannot make the transition.

On Linux, from the checkout with an existing build directory and the
prior compiler at `build/prior`, run

```sh
sh tools/rebuild-linux.sh build/prior build/next
sh tools/rebuild-linux.sh build/prior build/next-make --twmake
sh tools/rebuild-linux.sh build/next build/check
sh tools/rebuild-linux.sh build/next build/check-make --twmake
cmp build/next build/check
cmp build/next-make build/check-make
sh tests/audit09/all.sh build/next build/next-make
```

On Windows use `tools/rebuild-windows.ps1` with equivalent paths ending
in `.exe`, the switch `-TwMake` and `Get-FileHash` to compare each pair.

**Upgrading from df31f1d.** Its prefix writer can emit an invalid Wasm
section count for the larger frontend at `4d9cf58` while reporting
success. Rebuild the old source with just `compiler/frontend/prefix.tw`
from `4d9cf58` first, or rebuild from the seed. Use that working
compiler to cross the transition. A compiler already built from
`4d9cf58` can upgrade directly.
