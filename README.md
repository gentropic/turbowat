# TurboWAT

TurboWAT is a small self-hosting compiler. It translates a typed language
into WebAssembly. Two backends turn a supported subset of that Wasm into
8086 and x86-64 machine code. The compiler itself is written in TurboWAT.

## Recover from source

On Linux x86-64 with a C99 toolchain and basic shell utilities, run
`sh tools/recover-linux.sh --source recovered` in the checkout root.
Use a new directory name. This builds the Wasm seed from source, recovers
`twc` and `twmake`, then checks two further native rebuilds byte for byte.
Omit `--source` to use the frozen Wasm seed. Both paths work offline
without Node or installed TurboWAT tools. See the [recovery runbook](docs/runbooks/SEED.md).

## Try it offline

On Windows x64, start with a current `twc.exe` or make one using
Node.js 24. Use PowerShell to build the standalone `tw.exe` driver.

~~~powershell
node tw.js host windows -o twc.exe
.\tools\rebuild-windows.ps1 .\twc.exe .\tw.exe -Tw
~~~

Once built, `tw.exe` can compile, build and run a single source file
on its own. Both ways of running the example print `42`.

~~~powershell
.\tw.exe compile examples\methods.tw -o methods.wasm
.\tw.exe build examples\methods.tw -o methods.exe
.\methods.exe 20
.\tw.exe run examples\methods.tw 20
~~~

Use trusted source with `run`. It executes native code in the same
process. See the [Windows command guide](docs/DEVELOPMENT.md#native-windows-driver)
and [compiler rebuild instructions](docs/DEVELOPMENT.md#standalone-windows-compiler).

For [multi-file Windows builds](docs/DEVELOPMENT.md#native-windows-twmake),
build `twmake.exe` once. It can then work from local sources alone.

```powershell
.\tools\rebuild-windows.ps1 .\twc.exe .\twmake.exe -TwMake
.\twmake.exe sum.exe PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
.\sum.exe 40
```

This prints 42. Add `--cache DIR` before `sum.exe` to reuse work across
builds. Choose an existing directory dedicated to this project.

A [two-unit example](docs/DEVELOPMENT.md#linking-platform-services)
reads one argument in the main program and the next in a library. Both
keep their text at offset zero. The program prints `second` then `first`.

~~~powershell
.\twmake.exe reverse.exe PRINT=examples/streams/print.tw MAIN=examples/streams/main.tw
.\reverse.exe first second
~~~

With a current `twmake.exe`, [rebuild all three Windows tools](docs/DEVELOPMENT.md#rebuild-the-windows-kit)
directly from source. Run from the checkout root.

```console
.\twmake.exe --kit next-twc.exe tools\twc-windows.units
.\twmake.exe --kit next-tw.exe tools\tw.units
.\twmake.exe --kit next-twmake.exe tools\twmake-windows.units
```

On Linux x86-64, a standalone `twc` compiles source to Wasm. For a cross-build
from another host, use Node.js 24. The resulting executable needs only Linux at runtime.
Once installed, it can recompile and link itself with a POSIX shell.

~~~sh
mkdir -p build
node tw.js host linux -o build/twc
build/twc examples/points.tw -o build/points.wasm
build/twc examples/methods.tw > build/methods.wasm
sh tools/rebuild-linux.sh ./build/twc ./build/next-twc
cmp build/twc build/next-twc
~~~

The rebuild uses twelve TurboWAT source files, including the
[Linux system-call driver emitter](compiler/backend/driver64.tw).
The comparison is a separate check.

Use `-o` when replacing an existing file. The compiler stages output
before renaming it. Shell redirection truncates its destination first.
See [native compiler verification](docs/DEVELOPMENT.md#standalone-linux-compiler)
for cross-building and checking a rebuild.

For [source diagnostics](docs/design/HOSTS.md#compiler-diagnostics) in
JSON, use `./build/twc --diagnostics=json source.tw -o output.wasm` or
`node tw.js --diagnostics=json check source.tw`. Diagnostics go to stderr.
Read one JSON object per line. A failed function body can be followed
by diagnostics from later functions. The first error sets the exit code.
JSON mode also covers usage errors, file failures and unresolved imports.
See [driver codes and source locations](docs/design/HOSTS.md#compiler-diagnostics).
TWMAKE accepts the same flag before `--make` and includes both declarations
when imported and exported signatures disagree.

With an installed Linux compiler, build [TWMAKE](docs/design/HOSTS.md#native-twmake-on-linux-x86-64)
once with a shell. The resulting tool can build applications and drive
both kit rebuilds directly.

~~~sh
sh tools/rebuild-linux.sh ./build/twc ./build/twmake --twmake
./build/twmake --make ./build/parts PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
./build/parts 40
~~~

This prints 42. The last unit supplies the entry point. TWMAKE checks
the interfaces before publishing the executable. Clean builds are the
default. For larger projects, pass [`--cache DIR`](docs/design/HOSTS.md#incremental-linux-builds)
after `--make` to reuse verified local units and machine code. Use an existing
private directory with a single writer.

To produce [portable Wasm with generated interfaces](docs/design/HOSTS.md#portable-wasm-projects)
on Windows or Linux, use a clean build.

~~~sh
./build/twmake --make --wasm ./build/grep.wasm src/grep.tw
~~~

The file is the entry module. Its custom sections carry the other modules
and each unit’s interface. The host supplies imports and connects the units.
See the [working loader](tests/apps09.test.js) for a complete example.

To rebuild [both installed tools](docs/DEVELOPMENT.md#rebuilding-from-an-installed-compiler)
without a shell script, run these from the checkout root.

~~~sh
./build/twmake --make --kit ./build/twc ./build/next-twc tools/twc.units
./build/twmake --make --kit ./build/twc ./build/next-twmake tools/twmake.units
~~~

For the full toolchain with Node.js (tested with 24), run from the repository root.

~~~sh
node tw.js build
node tw.js dos
node tw.js run examples/sum.tw 12
node tw.js run examples/points.tw 0
node tw.js run examples/enums.tw 1
node tw.js run examples/cleanup.tw 0
node tw.js run examples/scoped.tw 41
node tw.js run examples/frames.tw 5
node tw.js run examples/arguments.tw 1
node tw.js run examples/polygons.tw 7
node tw.js run examples/returns.tw 20
node tw.js run examples/abi/scene.tw 5
node tw.js compile examples/points.tw -o build/points.wasm
node tw.js emit i8086 build/points.wasm -o build/points.bin -Oz
node tw.js filter dos examples/upper.tw -o build/upper.exe
node tw.js filter linux examples/upper.tw -o build/upper
node --test tests/compiler.test.js tests/memory.test.js
~~~

The ten runs print 144, 129, -2, 4221, 42, 29, 24, 47, 42 and 2442.
[text.tw](examples/text.tw) demonstrates qualified functions and UTF-8
literals. Run `node tw.js run examples/text.tw 0` for nine scalars or
use argument 1 for eighteen bytes.
[scoped.tw](examples/scoped.tw) translates an error with `match`, uses
`try` in arithmetic and reports a failed close in a cleanup block.
[scene.tw](examples/abi/scene.tw) passes a 100-polygon scene by value
with [two offsets](docs/design/ABI.md#generated-private-area32-calls)
and returns a modified vertex.
Run `node examples/abi/area.js` to repeat it across two separately
compiled Wasm modules with [independent memories](docs/design/ABI.md#generated-cross-unit-area32).
The [native graph example](docs/design/ABI.md#native-area32-linking)
links separately compiled units for 8086 and System V x86-64. It can
also produce a standalone Linux executable with `--elf64`. Two
result words land on opposite sides of a 64 KiB page boundary.
Run `node tw.js run examples/abi/mixed.tw 5` to pass the scene through
an area call and the individual points through [direct helpers](docs/design/ABI.md#mixed-private-calls).
Both examples print 2442.
Try `node tw.js run examples/abi/auto.tw 20` for [automatic private
calls](docs/design/ABI.md#automatic-private-calls). It prints 68.
[methods.tw](examples/methods.tw) calls `Point.new`, then chains
`line.start.shift(dx = 2).total()`. Try `node tw.js run examples/methods.tw 20` for 42.
[integers.tw](examples/integers.tw) extracts the alpha channel of a u32 pixel
and returns a checked u8. Try `node tw.js run examples/integers.tw 704643072` for 42.
[packed.tw](examples/packed.tw) passes a seven-byte record by value and
unpacks three typed results. Try `node tw.js run examples/packed.tw 1`.

[fields.tw](examples/fields.tw) finds a colon-delimited field in a byte
string and parses the selected slice. Try `node tw.js run examples/fields.tw 1`
for 42. [borrow.tw](examples/borrow.tw) passes progressively shorter
slices down a recursive call without copying the array. Try
`node tw.js run examples/borrow.tw 1` for 42.

[words.tw](examples/words.tw) counts words across input chunks.
Pipe text to `node examples/words.js` to try it with the stdin/stdout adapter.

[wide.tw](examples/wide.tw) returns the high 32 bits of an unsigned square.
Try `node tw.js run examples/wide.tw 65536` for 1. [Wide locals](docs/language/TurboWAT-0.8.md#wide-integer-locals)
work on all three backends, including the 8086. Use `i64` or `u64`
before the operation that needs the extra precision.

[measure.tw](examples/measure.tw) divides a packed 64-bit value and
returns both quotient and remainder from a private helper. Try
`node tw.js run examples/measure.tw 40` for 42. For a Windows example
crossing a [typed area32 boundary](docs/design/ABI.md#integer-interfaces-version-3),
build `twmake scaled.exe DATA=examples/abi/readings.tw MAIN=examples/abi/scaled.tw`
and run `scaled.exe 40` for 42.

[fixed.tw](examples/fixed.tw) imports [libwat fixed-point math](src/libwat/fixed.tw).
Build it on Windows with
`twmake half.exe FIXED=src/libwat/fixed.tw MAIN=examples/fixed.tw`.
Running `half.exe 84` gives 42. The example computes the square root of
one quarter in Q2.30 and multiplies by that factor. Negative products
round down, so `half.exe -3` gives −2.

For Q16.16 use shift 16, for Q2.30 use 30. `mulsh` retains the low
32 bits after shifting the full signed product. `divsh` truncates
toward zero and clamps to ±2147483647, including division by zero
except that 0/0 returns 0. Both accept shifts 0 through 31.
`isqrt32` treats the input as unsigned. `fracSqrt` takes a signed
Q2.30 input and returns zero for nonpositive inputs. Both roots round
down. For a signed running sum, update `a.hi = accAddHi(a,x)` before
`a.lo = a.lo+x`. `accDiv(a,n)` divides the two-word sum by a signed
word, returns zero for n=0 and traps on signed quotient overflow.
[numbers.tw](examples/numbers.tw) uses [integer operations](docs/language/TurboWAT-0.8.md#i32-operations)
to extract a byte. Try `node tw.js run examples/numbers.tw 2752512` for 42.
[named.tw](examples/named.tw) mixes positional and named arguments and
omits defaulted parameters. Try `node tw.js run examples/named.tw 20` for 42.
[labels.tw](examples/labels.tw) calls a method with reversed labels and
skips an optional parameter before a required one. Run
`node tw.js run examples/labels.tw 20` for 42.
[results.tw](examples/results.tw) returns an integer, a point and an array
in one call. Try `node tw.js run examples/results.tw 20` for 42.
[returns.tw](examples/returns.tw) returns an array of points and swaps
one point's coordinates while preserving the original copy.
[polygons.tw](examples/polygons.tw)
updates a vertex in a copy of one polygon from a 100-polygon scene.
[arguments.tw](examples/arguments.tw)
passes nested records and array elements [by value](docs/design/TYPES.md#record-parameters).
[frames.tw](examples/frames.tw)
mixes a recursive array calculation with raw bytes and a checked view.
It opts into [separate memory pages](docs/design/TYPES.md#frame-ownership).
Declare `memory 1 8` to start with one page and grow to eight.
[Memory and value calls](docs/design/MEMORY.md) covers target support,
Memory64, arenas and the example in `node examples/geometry/link.js`.
The [ABI v1 draft](docs/design/ABI.md) includes a handwritten wide call.
Run `node examples/abi/link.js` to pass a scene and retrieve two coordinates.
Run `node examples/direct/link.js` to compile and link two units with
[generated interfaces](docs/design/ABI.md#generated-direct32-interfaces).
The caller passes a `Pair` by value and prints 42.

Use `node tw.js dos [directory]` to cross-build the DOS compiler and
streaming emitter with Node alone. Keep AWC.EXE with AWC.BIN and
TWE.EXE with TWE.BIN. The [DOS loader](compiler/backend/loader86.tw)
emits the overlay gates, fixes calls and writes both MZ headers.
The build also produces AWX, AWL, AWP, AWB and AWE for
[linking and packaging on DOS](docs/DEVELOPMENT.md#disk-backed-dos-tools).
The [two-generation recovery test](docs/DEVELOPMENT.md#dos-recovery-rehearsal)
reproduces all nine files under DOS 2.0 with 48 KiB of conventional
memory and two 360 KiB drives. Larger source kits swap disks in A while B
holds the build. See [DOS verification](docs/DEVELOPMENT.md#verification) for host requirements.

Use `check FILE` for compilation without
writing a file. `run` expects a closed module exporting `run(i32) -> i32`.
`emit` writes raw code for a host adapter. `filter` makes a DOS MZ or
Linux x86-64 ELF executable for a program following the resident byte
filter convention in [upper.tw](examples/upper.tw). It expects the input
and output addresses at offsets 0 and 4, capacity at 8 and the input
length as the argument. Return the output length or a negative error.

Use trusted compiler output with the native tools. They consume a restricted
Wasm profile, and provide no sandbox for arbitrary third-party modules.

## Run TWBox

[TWBox](docs/TWBOX.md) builds seven file and stream commands from the
same TurboWAT sources for Wasm, DOS, Linux x86-64 and Windows x64. Try the Wasm
build with Node alone.

```sh
node tools/twbox.js build/twbox --wasm
node runtime/streams.js build/twbox/twbox.wasm echo Hello
node runtime/streams.js build/twbox/twbox.wasm wc -l README.md ROADMAP.md
```

Use [libwat](docs/LIBWAT.md) as a separately compiled standard library.
On Windows x64, join the applets and link the application against WATIO
with native TWMAKE. The same library serves the much smaller
[double example](examples/streams/double.tw).

~~~powershell
.\tools\join-twbox.ps1 twbox.tw -Linked
.\twmake.exe twbox.exe WATIO=src/libwat/stdio.tw MAIN=twbox.tw
.\twbox.exe wc -l README.md
~~~

Linux TWMAKE and the DOS compiler kit can also [build TWBox natively](docs/TWBOX.md#try-it).
The Node cross-builder writes Wasm, Linux x86-64 and Windows x64 by
default. `--all` adds every standalone command. Use
[`--target`](docs/TWBOX.md#cross-build-targets) to select native formats,
including the optional DOS backend. On Windows use the executables in
the `windows` subdirectory.

```powershell
node tools/twbox.js build/twbox --all
.\build\twbox\windows\twbox.exe wc -l README.md ROADMAP.md
```

## Work on the compiler

- [Development and tests](docs/DEVELOPMENT.md) cover the seed, source tree,
  DOS overlays, independent checks, benchmarks and historical builds.
- [Language 0.9](docs/language/0.9/README.md) describes the proposed edition.
  See [compiler coverage](docs/language/0.9/GAPS.md) and the
  [implementation programme](docs/language/0.9/IMPLEMENTATION.md).
- [Type system](docs/design/TYPES.md) and [Language 0.8](docs/language/TurboWAT-0.8.md)
  document earlier design and existing behaviour.
- [Current limits](docs/LIMITS.md) and [Unladen WAT](docs/UNLADEN.md)
  track implementation constraints separately from language semantics.
- [Compiler storage](docs/design/STORAGE.md) explains how Node and DOS
  compile the same 10,002-function program and what that costs on disk.
- The [roadmap](ROADMAP.md) covers longer-term goals.

The historical experiments through commit `19c4baa` have a separate
[recovery procedure](docs/DEVELOPMENT.md#historical-builds). The active
build needs neither that checkout nor previously generated files.
