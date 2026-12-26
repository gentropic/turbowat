# TurboWAT roadmap

Develop named capabilities. The [development guide](docs/DEVELOPMENT.md)
explains the compiler build and how to reproduce earlier experiments.

## Compiler and language

The [type model](docs/design/TYPES.md) now provides shared queries for
integer scalars, byte views, named records and fixed arrays. Array identity includes
element type and count. Checked layout separates local slots from byte
sizes, field offsets and strides. [Frame ownership](docs/design/TYPES.md#frame-ownership)
supports mixed memory, recursive private calls and framed area32 imports.
[Memory and value calls](docs/design/MEMORY.md) covers configurable
pages, growth, Memory64, checked arenas and an explicit Node/Wasm value ABI.
Records and fixed arrays compose and pass by value. [Nested aggregates](docs/design/TYPES.md#fixed-arrays)
use three temporary locals per memory binding. The [ABI v1 draft](docs/design/ABI.md)
and handwritten scene probe cover call layout and ownership.
[Generated direct32 interfaces](docs/design/ABI.md#generated-direct32-interfaces)
check nominal types on the Node host before Wasm instantiation and
8086 linking. [Generated private area32 calls](docs/design/ABI.md#generated-private-area32-calls)
carry wide arguments and results within a framed wasm32 module.
[Cross-unit area32](docs/design/ABI.md#generated-cross-unit-area32) now
transfers records and arrays between independent Wasm memories on Node.
[Direct and area measurements](docs/design/ABI-BENCH.md) cover small
and wide values. [Mixed private calls](docs/design/ABI.md#mixed-private-calls)
let small and wide helpers coexist. [Automatic selection](docs/design/ABI.md#automatic-private-calls)
is opt-in for framed wasm32. Measure real programs with repeated call
sites and nested frame pressure before changing defaults. Preserve
explicit overrides and published signatures.
[Multiple results](docs/design/TYPES.md#multiple-results) now work in private
calls and across Node, 8086 and x86-64 area32 links. [Named arguments and defaults](examples/named.tw)
support [reordered labels](examples/labels.tw), folded integer expressions and nested record and
array defaults. [Module constants](examples/constants.tw) work in dimensions,
static indices and function bodies. Extend evaluation to future scalar types. Native TWMAKE tracks default values when invalidating dependent builds.
[i32 arithmetic](docs/language/TurboWAT-0.8.md#i32-operations) includes
signed and unsigned division, remainder, comparisons, masked shifts and
explicit bit truncation and extension. [Typed integers](examples/integers.tw)
carry signedness through constants, bindings and private calls. Checked
narrowing and explicit truncation are separate. [Packed fields and arrays](examples/packed.tw)
now use exact byte widths. Private calls support typed result lists.
[Wide integers](examples/measure.tw) cover signed and unsigned division,
remainder, packed storage, private calls and multiple results.
[Versioned public area32 interfaces](docs/design/ABI.md#integer-interfaces-version-3)
preserve widths and signedness. Keep i32 layouts stable.

The [modern cross-builder and DOS tools](docs/design/HOSTS.md#dos-overlay-cross-build)
can link, package and run overlays above 64 KiB. The compact plan stays
byte-identical. [Rebalancing the frontend and sharing gate code](docs/design/HOSTS.md#rebalancing-the-thirteen-frontend-units)
saved 2,000 process bytes. [Multi-volume recovery](docs/DEVELOPMENT.md#dos-recovery-rehearsal)
splits sources and tools across bootable A disks. A [separate plan
disk](docs/design/HOSTS.md#separating-the-link-plan) relieves pressure
on B during linking and packaging. With ten extra units the peak falls
from 380 to 256 KiB. Next use the measured peaks to
guide scratch placement and larger compiler overlays. Preserve two
generations on 48 KiB and recheck overlay traffic on record-heavy programs.
[Wide module expressions and defaults](examples/wide-defaults.tw) now
support inferred integer constants, checked conversions and explicit
truncation. Measure nested division code size alongside the next changes.

### Writing TurboWAT

Keep small programs small. Make ordinary code easy for humans and language
models to write, read and repair using local context. Test the design with
complete programs before committing to new syntax. Use a three-line file
utility, a numerical kernel, an interactive application, a device driver
and a compiler routine. For each, compare the source, diagnostics for a
plausible mistake, and how much unrelated code a correction touches.
Keep runnable examples and machine-readable diagnostics in sync.

Use the [five aspirational programs](docs/language/0.9/aspirations/README.md)
as design clients. Keep experimental syntax and proposed APIs distinguishable
from examples that build with the current compiler.

These are design experiments. The [language draft](docs/language/0.9/README.md)
defines the current proposals.

- Try top-level statements in the entry module of a [script](#native-scripts-and-the-gslib-port).
  Compare with an explicit entry function. Define error reporting, exit
  status, cleanup and allocation policy. Imports must never run a script.
- Compare an alias, a single-field record and a nominal scalar using units
  and handles. Prefer `type Meters = f64` if a separate form earns its keep.
  Keep it open until examples settle construction, conversions, arithmetic,
  public identity and representation. Test both a swapped handle and an
  invalid raw handle. Distinguishing handles alone cannot prove liveness.
- Try `@` for matrix products alongside elementwise `*` and scalar scaling.
  Use multiplication precedence and left association. Compare a STAR93
  transform and a numerical kernel with named calls. Test dimensions,
  evaluation order, temporaries and diagnostics for an unsupported pair.
  Require one statically resolved operation per exact operand pair, a clear
  owning module and a visible named target. Avoid conversion search.
  Check that imports cannot silently redirect an existing expression.
- Start reflection with typed, read-only field inspection at compile time.
  Try command-line parsing and serialization using ordinary library code.
  Preserve field order, visibility and source locations. Measure compiler
  work and generated size before expanding the mechanism. Keep iteration
  deterministic and report errors at both the field and the generating code.

### Code navigation for people and agents

Make an unfamiliar project easy to explore from a terminal, an editor or
a coding agent. Share the compiler's resolution and diagnostic machinery.
Keep ordinary offline builds independent of a running server.

1. Expose definitions, references, inferred types, argument binding, borrow
   origins and resolved call targets through small, scriptable compiler
   queries. Provide readable text and versioned JSON with source spans,
   related declarations and suggested fixes. Generate API documentation
   from the same declarations and comments.
2. Add an optional Language Server Protocol (LSP) adapter for navigation,
   hover, completion, signature help, diagnostics and code actions. Handle
   unsaved buffers, position encodings and edition-aware invalidation.
   Keep a command-line path for clients without LSP support.
3. Ask a new reader and an agent to trace a cross-module call, explain a
   rejected borrow and repair a small program. Check that the CLI, editor
   and build agree on locations and types for the same source snapshot.
   Measure query latency, data returned, files read and successful repairs.

### Compilation speed

Aim to make TurboWAT one of the fastest compiled languages to build and
iterate with. Publish reproducible comparisons before claiming a ranking.

Measure clean builds, warm no-op builds, a one-function body edit and an
exported signature change separately. Include the compiler rebuilding
itself, TWBox and a repeatable project scaling to a million source lines.
Report real and generated workloads separately. Check output against a
clean rebuild and record which units were actually rebuilt.

Track wall time from invocation through linking, time to first diagnostic,
source bytes and lines per second, peak resident memory, scratch traffic
and output size. Break out startup, compilation and linking. Publish the
source revision, hardware, target, optimization settings, cache state,
parallelism and spread across repeated runs. Compare equivalent work and
report executable performance alongside compiler speed.

### Language development sequence

Use the [0.9 draft](docs/language/0.9/README.md), [compiler gap analysis](docs/language/0.9/GAPS.md)
and [implementation programme](docs/language/0.9/IMPLEMENTATION.md) for current
priorities. Start with explicit edition selection and source boundaries.
The inventory below records existing behaviour and longer-term clients.

Use one small library routine and a real application as clients of each
new capability. Keep canonical Wasm, explicit costs, fast builds and
small-host recovery as acceptance criteria. Track compiler size, peak
working storage and diagnostics alongside the language tests. Keep
resource limits out of source semantics. Establish speed and safety
claims through reproducible tests.

1. **Consistent initialization.** [Nested constants and defaults](examples/initializers.tw)
   work with direct and area calls, local copies, methods and returns.
   [Compiler diagnostics](docs/design/HOSTS.md#compiler-diagnostics)
   include source excerpts, carets and stable codes in text and JSON.
   Parser diagnostics cover declarations, literals, folded operators,
   control flow and missing delimiters. Clean and cached links locate
   unresolved imports. JSON also covers driver errors. Missing, duplicate
   and unknown arguments report names. Type, borrow and layout errors
   identify the relevant use or declaration. Desktop hosts recover at
   function boundaries and offer spelling and repair hints. Explore
   recovery within a body where local scope and types can be restored
   reliably. Extend resource accounting beyond frame reservations.
   [Computed paths](examples/paths.tw) now support checked index expressions,
   returned fields, grouped method receivers and scalar compound assignments.
   [Inferred literals](examples/inferred.tw) cover nested arrays, contextual
   record constructors and field shorthand in local and constant values.
   [Named calls](docs/design/TYPES.md#named-arguments) preserve source order
   and allow required parameters after defaults. Keep public types explicit.
   [Result lists](examples/unpack.tw) support typed bindings, explicit discards
   and simultaneous reassignment. Native TWMAKE now reports both sides of
   [cross-unit type mismatches](docs/design/HOSTS.md#cross-unit-type-diagnostics)
   down to individual fields and array elements, with both declaration locations.
2. **Everyday programs.** [Local byte strings and typed slices](examples/fields.tw),
   range and indexed iteration and a [streaming word counter](examples/words.tw)
   work today. [Borrowed inputs](examples/borrow.tw) support private
   framed calls and [libwat byte comparisons](src/libwat/bytes.tw).
   [TWBox](docs/TWBOX.md) uses borrowed command names and buffered I/O.
   [Tagged enums and exhaustive matching](examples/enums.tw) now carry
   values across independently built units. [Options, results, propagation
   and cleanup](examples/cleanup.tw) are implemented. [TWBox cat](src/twbox/cat.tw)
   uses them with separately compiled libwat. [Scoped cleanup](examples/scoped.tw)
   covers void results, nested blocks, expression propagation and explicit
   error conversion. [UTF-8 services](docs/LIBWAT.md#utf-8-services),
   [namespaced functions](examples/text.tw) and explicit private visibility
   work across units. TWBox wc counts scalars across buffer boundaries.
   Extend typed errors to more utilities. Migrate to qualified module imports,
   exported types and constants, and validated text views. [Match dispatch](docs/design/TYPES.md#tagged-enum-storage-and-dispatch)
   uses jump tables for larger enums. Consider match operands in general
   expressions and extending the table shape to additional backends.
3. **Memory safety.** Keep read-only slices scoped to their owner.
   Specify cross-unit contracts and exclusive access before adding
   imported, returned or mutable borrows. Test arena resets, ownership transfer,
   scoped borrowing and stale generational handles. Isolate unsafe
   operations explicitly. Remove runtime checks only with evidence
   that the checked cases are impossible.
4. **Abstraction.** Explore parametric generics, structural constraints,
   compile-time functions and reflection, callbacks, explicit captures
   and iterators. Prototype disk-backed specialization and deduplication
   on the compiler and libwat. Measure code growth and incremental builds.
5. **Numerics and systems.** Use GSLIB and STAR93 to drive floating and
   fixed point, vectors and SIMD. Include systems SIMD, address-sized
   types, Memory64, atomics, FFI, volatile operations and target
   intrinsics. Define size aliases for Memory64 separately. Exercise
   hardware access on PicoCalc and Unkernel.

Prioritize the first two groups and the safety foundations. Keep
composition and predictable allocation central. Use the compiler,
TWBox, libwat and embedded Wasm hosts to test portability throughout.

**STAR93** joins TWBox and GSLIB as a full application port goal. The first
[libwat fixed-point routines](src/libwat/fixed.tw) cover Q16.16 and
Q2.30 scaling, wide products, scaled division, integer and fractional
roots and two-word accumulation. Continue differential testing against
the original as we add CORDIC, logarithms and exponentials. Evaluate
software decimal64 separately. Port projection and statistics, file I/O,
then interactive rendering, help and printing. Compare known scenes and
numerical output before expanding adapters across DOS, Win32s, modern
Windows, Linux, browsers and PicoCalc. Keep reusable math in libwat.

[Loop jumps](examples/loops.tw) and nested returns work across Wasm and
native emitters. Wasm and x86-64 share function cleanup code across
early returns. Measure sharing on propagation paths and revisit final-return analysis.
[Associated functions and uniform calls](examples/methods.tw) now work on
nested receivers and call results. [Native area32 linking](docs/design/ABI.md#native-area32-linking)
now produces raw 8086 and System V x86-64 images without a host assembler.
The [compiler review](docs/design/REVIEW.md) led to indexed names,
explicit host diagnostics and [workspace services](docs/design/STORAGE.md#host-services). Track executable packaging and small-host linking separately.
Keep checking the DOS process budget at each step.
Follow the [interface decisions](docs/design/ABI.md#interface-decisions-for-area32)
and keep the [running component example](docs/design/ABI.md#one-function-two-boundaries)
as a comparison for generated adapters.
Keep small-host interface verification on the [implementation plan](docs/design/ABI.md#implementation-gates).

Keep [Unladen WAT](docs/UNLADEN.md) running across all features. Track
[resource limits](docs/LIMITS.md), spill strategies and actionable errors.
Run the same language cases through both host paths. Measure bootstrap
size, compilation cost and output size on the modern workstation.
Track 48 KiB recovery separately. Keep the known working kit reproducible
and report its memory budget independently of general language acceptance.
The current recovery packager still enforces its 23,504-byte ceiling.

## Toolchain and recovery

### Remaining cross-build work

Use the [host inventory](docs/design/HOSTS.md#what-still-depends-on-the-host)
and [native parity procedure](docs/DEVELOPMENT.md#independent-checks).
Track each missing path independently.

- [ ] Expose named build settings in installed tools. INIT binds declared
  i32 constants today. Only the Node adapter supplies settings. Test a
  non-default WATIO size and an unknown setting, including cache invalidation.
- [ ] Read and prune closed Wasm graphs in TurboWAT. Compare the surviving
  imports, exports, calls, traps and effects with the JavaScript reference.
  Native x64 object pruning already works independently.
- [ ] Move the DOS graph planner and memory analysis into TurboWAT. Build
  linked TWBox from sources with no Node and compare its layout, bounds,
  short reads, bad arguments and file handling with the cross-build.
- [ ] Separate DOS loader capacity from the recovery image budget. Keep
  a reproducible small kit and exercise a larger tool on a larger host.
  Do not change a size assertion without checking the emitted loader.

### Build and recovery milestones

Follow the [compiler host review](docs/design/HOSTS.md). Measure fresh
and warm builds separately. Keep the Node and GNU paths as references
while removing them and Python from required builds.

- [x] Index visible local names, then record fields. Measure both scratch and overlay reads.
- [x] Separate logical unit names from DOS filenames and report host signature limits precisely.
- [x] Run the shared-workspace compiler units in a [native Linux host](docs/design/HOSTS.md#linux-x86-64-compiler).
- [x] Emit the compiler host ELF and its import relocations in [TurboWAT](compiler/backend/link64.tw).
- [x] [Rebuild the Linux compiler](tools/rebuild-linux.sh) twice with only an installed compiler and a POSIX shell.
- [x] Generate the [Linux syscall driver](compiler/backend/driver64.tw) from maintained source without copying installed code or invoking GNU tools.
- [x] Run the [Windows x64 compiler adapter](docs/design/HOSTS.md#windows-x64-compiler) and compare its Wasm and diagnostics with Linux.
- [x] Emit [Windows x64 PE32+ applications](docs/DEVELOPMENT.md#windows-x64-applications) in TurboWAT and exercise the checked multi-unit graph.
- [x] Emit the [Windows driver](compiler/backend/win64.tw), link trusted bundles natively and [reproduce twc.exe twice](docs/DEVELOPMENT.md#standalone-windows-compiler) without Node or LLVM.
- [x] Build the [standalone Windows driver](docs/DEVELOPMENT.md#native-windows-driver) for single-source `tw compile`, `tw build` and `tw run` without Node. Keep `twc.exe` independent for recovery.
- [x] Port [TWMAKE job and file services to Windows](docs/design/HOSTS.md#native-twmake-on-windows-x64) and compare clean and incremental builds.
- [x] [Rebuild all three Windows tools](docs/DEVELOPMENT.md#rebuild-the-windows-kit) from manifests with TWMAKE alone and verify two byte-identical generations.
- [x] Bind [TWBox platform services](docs/TWBOX.md) from one Windows unit in native TW and TWMAKE. Check clean and cached builds against the assembled adapter.
- [x] Emit Linux and DOS streams in TurboWAT, compare against the GNU references and [measure the DOS linker separately](docs/design/HOSTS.md#disk-backed-dos-tools). Build TWBox with Linux TWMAKE and DOS AWC plus AWS.
- [ ] Reproduce AWS and its runtime template on DOS from source. Carry source-level service signatures into the DOS link and measure the complete rebuild on disk.
- [x] [Link platform services across units](docs/DEVELOPMENT.md#linking-platform-services) with private memories and shared process services in native Linux and Windows TWMAKE, the Wasm host and typed DOS cross-builds. Resolve explicit providers first.
- [ ] Bring the typed graph and service records to the standalone DOS linker. Preserve single-unit AWS and measure the extra memory and scratch space needed to check interfaces and assign pages.
- [x] Emit [x86-64 application gates and standalone Linux ELF images](compiler/backend/app64.tw) and compare with GNU gates and Wasm.
- [x] Emit [8086 graph gates](compiler/backend/app86.tw) and relocate near calls in TurboWAT. Compare the full images to GNU output and the results and memory to Wasm.
- [x] [Emit DOS overlay calls and loader fixups](compiler/backend/loader86.tw) in TurboWAT and reproduce all four DOS files without Python or GNU binutils.
- [x] Build a [local Linux application](docs/design/HOSTS.md#native-twmake-on-linux-x86-64) with native TWMAKE and shell builtins.
- [x] Add [incremental Linux builds](docs/design/HOSTS.md#incremental-linux-builds), per-export source dependencies and digest-checked local manifests to TWMAKE.
- [x] Batch verification in TWMAKE and reuse relocatable native objects across links.
- [x] Schedule dependency rebuilds in native TWMAKE and profile digest costs against copy and startup controls.
- [x] Launch jobs and publish outputs in [native Linux TWMAKE](compiler/make/jobs.tw).
- [x] Rebuild the full Linux kit twice from clean sources with the installed tools. Compare Wasm, interfaces and native images.
- [ ] Validate external Wasm and interfaces independently before native linking.
- [x] [Recover the Linux kit](docs/runbooks/SEED.md) from the frozen Wasm seed or entirely from project source with C99. Verify two native rebuilds and an application from the extracted archive.
- [x] [Link and package on the 8086](docs/design/HOSTS.md#disk-backed-dos-tools) with disk scratch and reproduce all four DOS files under the emulator's 23,504-byte process budget.
- [x] Regenerate the five DOS adapters including AWX itself under 8086 emulation. Check all nine kit files across [two generations](docs/DEVELOPMENT.md#dos-recovery-rehearsal).
- [x] Boot DOS 2.0 twice with 48 KiB of conventional memory in DOSBox-X. Rebuild on two 360 KiB drives, compare all nine outputs and verify the system disk remains unchanged.

- Bring the archived incremental builder, library selection, segmented
  DOS and streaming ELF paths onto directly maintained sources. Compare
  clean and incremental builds, including a dependency change.
- Repeat the booted recovery on an IBM PC profile with 48 KiB installed
  in 86Box. Measure 8088 execution and floppy time with BIOS ticks.
- [x] [Reduce compiler overlay traffic](docs/design/HOSTS.md#dos-overlay-traffic)
  and time the same source on an XT hard disk.
- [x] [Compare 386 and 486 IDE profiles with the XT](docs/runbooks/86BOX.md#hard-disk-timing) using verified Wasm and
  guest ticks. Keep short compilations separate from full recovery.
- [x] [Time a full DOS generation](docs/runbooks/86BOX.md#full-hard-disk-self-rebuild)
  on all three hard disks. Load TWE.BIN locally, preserve explicit floppy
  paths and verify all intermediate Wasm modules and nine final files.
- Keep portable programs in Wasm throughout. Define feature requirements
  for Bootstrap, Systems and Scientific. Exercise SIMD in both Systems
  and Scientific where the target supports it. Test portable fallbacks.
- Track the 1.44 MB edition as a distribution goal. Measure the compiler
  process, distribution media and target executable separately.

## Language acceptance

Use the [0.9 case register](docs/language/0.9/F-cases.md) for new edition work.
Track the following [0.8 language goals](docs/language/TurboWAT-0.8.md)
individually. Check each off when the compiler and tests demonstrate it.

- [x] Nested structures. Copy a rectangle containing two points, update
  `copy.origin.x` and verify the original is unchanged.
- [x] Fixed arrays and iteration. Traverse a `[4]Point`, check independent
  copies and reject or trap an out-of-bounds index.
- [x] Memory-backed arrays. Demonstrate a local array wider than
  24 scalar leaves and measure indexing and traversal as length increases.
- [x] Nested arrays and array fields. Update a vertex in a copied polygon,
  swap matrix rows and check each dimension independently.
- [x] Pass records and fixed arrays by value. Check shape and copy independence.
- [x] Return records and fixed arrays by value within a unit.
- [x] Return a modified point across units and verify
  the caller's original is unchanged.
- [x] Methods. Support associated functions and uniform function call
  syntax. Test that `p.shift(2, 3)` resolves to `Point.shift(p, 2, 3)`,
  a matching free function works as a fallback and the receiver runs once.

Keep the minimum-host goal
separate from the current implementation limits.

### Windows GUI reference

Target Windows for Workgroups 3.11 with Win32s 1.30c. Skip a separate Win16
backend. Follow StarStereo 93 (`auditable/tools/starstereo/build.mjs` and
`win/`) for an i386 PE32 GUI executable with subsystem version 3.10 and
base relocations. Check imports against Win32s exports and separately flag
known stubs. Keep an ANSI path and enable newer APIs only on systems that
implement them.

Test the same executable on Win32s in QEMU and on modern Windows. Start
with a window, repaint, menu command and clean exit. Later try STAR93's
dual DOS/Windows layout. Keep the PE header near the start and place the
DOS load image after the PE so a large DOS program still works with Win32s.

### Memory64

Keep address width independent of
profile and CPU. The bootstrap stays wasm32. After fixed-width integer support, test
the same Systems and Scientific source under both memory models. Compare
results in the shared range, then exercise a byte above 4 GiB on a capable
host, checked narrowing and incompatible slice layouts at link time.
Keep the BOOT1 recovery build independent of Memory64.

### Arithmetic auditing

Edition 0.9 [wide arithmetic](docs/design/TYPES.md#wide-scalar-lowering)
uses Wasm and x64 multiplication, division and remainder with the same
pair ABI as 0.8. Keep comparing the [checked loops](tests/benchwide.js)
and [application workloads](tests/bench09.py), including decimal
formatting in `grep -n` and `uniq -c`. Look for redundant pair packing
and repeated quotient/remainder work in hot loops.

Follow the [0.9 integer rules](docs/language/0.9/07-expressions.md). Offer
optional static diagnostics for suspicious narrowing and wrapping, especially
before allocation, pointer arithmetic and indexing. Instrument selected builds
to report actual overflow with source spans and machine-readable operands,
width, signedness and result. Preserve ordinary modular results. Report
which checks and masks the backend eliminated and which native widths it used.

### Wasm custom sections

Follow the [Wasm binary format](https://webassembly.github.io/spec/core/binary/modules.html) and the [BOOT1 contract](docs/language/TurboWAT-0.7.md#4-portable-binary-contract). Keep the default bootstrap output free of custom sections.

1. **Read and skip.** Audit decoders, emitters and linkers. Accept section ID zero at every section boundary, including repeated names. Check lengths and UTF-8 names. Seek or drain unknown payloads with bounded memory. Test truncated sections and payloads larger than available RAM. Measure disk traffic on the 48 KiB PC.
2. **Inspect and strip.** List names, offsets and sizes, extract payloads and strip custom sections while preserving standard section bytes. Start with the conventional `name` section. Compare execution before and after stripping in an independent engine and on DOS and Linux, including a failing bounds check.
3. **Describe libraries.** Try a versioned `tw.interface` with `tw.types` and `tw.docs` so a tool can import a library and display offline help without separate headers. Explore generic definitions for later specialization. Document which development operations need this information after distribution.
4. **Debug and optimize.** Try delta-encoded source locations and translate them to native addresses during emission. Evaluate integer widths, signedness, modular operations, alignment, aliasing and lifetime hints. Compare native narrow operations with equivalent masked Wasm, including stripped modules and misleading hints. Verify assumptions before using them. Discard unusable hints and preserve program behaviour without them.
5. **Preserve and distribute.** Compare minimal, release, development and archival builds. Explore embedding source, build instructions, tool versions, documentation and licensing information. Test offline extraction and rebuilding. Measure the extra bytes and read time for each profile.

Treat section names as proposals. Prefer existing conventions where they fit. Place information needed by a streaming compiler before code and bulky optional material after it. Keep execution independent of every custom payload, even when stripping one removes a development feature.

### Other branches to revisit

* **Memory safety.** Explore explicit arenas and compare them with ideas from Vale, including generational references. Start with a reference that outlives an arena reset. Test whether the compiler can reject it or the runtime can detect it after address reuse. Measure code size, memory and execution time on both targets before choosing language rules.

* **Native scripts.** Build a [single-executable runner](#native-scripts-and-the-gslib-port) for modern hosts and use it to run a TurboWAT port of Atra's GSLIB.
* **Libraries.** [libwat](docs/LIBWAT.md) now has independent WATIO and FIXED units. TWBox links WATIO for arguments, files, scanning and decimal I/O. Add bulk byte transfers across private memories, reduce unused code and page costs, and extend formatting and file access. Keep the existing argument iterator usable.
* **Workstation.** Build terminal controls, menus, an editor and graphics on the portable services. Track the [hardware and boot paths](#workstation-direction) separately from language releases.
* **Portability.** Keep [WASI](#long-term-goal--compile-prebuilt-wasi-programs-to-native-code), ARM, RISC-V and disk-equipped 8-bit hosts as distinct investigations. Separate running programs from hosting the compiler.
* **Distribution.** Preserve the [offline disks and printed manuals](#offline-distribution-and-manuals) alongside the recovery procedure.

## libwat ambitions

Aim to ship **more batteries included than Python**. Judge breadth by
the tasks people can complete from an offline installation. Keep a
catalog of small, runnable examples showing which targets support each
task, which host services it needs and what it costs.

Start with [TWBox](#twbox) and the [workstation libraries](docs/design/WORKSTATION.md#small-libraries).
Grow toward Unicode text processing, CSV and JSON, archives and compression,
networking, databases, testing and numerical tools. Include facilities
for building a workstation itself, from bitmap fonts to menus and device
I/O. Let a full installation carry the catalog while recovery disks
carry just the dependencies needed to rebuild offline.

[The first size tests](docs/LIBWAT.md#cost-and-scope) compare newline,
double and TWBox. The Wasm cross-builder and typed DOS stream linker
prune closed graphs. Native x64 application links trace numeric and
stream graphs across units. The newline Wasm test uses only stdout.
Clients can use one frame page, and [the optional heap](src/libwat/heap.tw)
tracks live and peak block storage. Keep comparing resource reports.

Next derive frame sizes from call paths, handle recursion explicitly,
and investigate sub-page native reservations without weakening bounds
checks. Measure compiler scratch and peak physical RAM separately.
Extend pruning to offline single-unit tools, integrate host allocator
callbacks and evaluate disk-backed scratch for constrained applications.
Preserve the full reusable Wasm and independent recovery tests.

## Workstation direction

We want a compiler that people can recover, use for real programs and carry between architectures. A practical test of all three goals is to edit a program, rebuild the tools offline and produce an executable for another machine.

Use the [libwat examples](#libwat-ambitions) to check what each workstation can do out of the box.

Explore sizing the DOS workspace from available memory. Account for the input history, output prefix and loader buffers together. Preserve the smallest configuration and recover code space before growing the compiler further.

Explore [bootable workstations](docs/design/WORKSTATION.md#bootable-workstations) as a UEFI application under QEMU/OVMF and as a minimal Linux userspace.

For full-screen text programs, explore individual key events, cursor positioning, colored character cells and bounded updates. Try a menu with arrow keys, a highlighted selection, Enter to choose and Escape to return. Reuse the controls for dialogs, a file browser and an editor. Restore the screen and keyboard state on exit.

Explore pixel graphics separately. Start with drawing lines, rectangles, text and small bitmaps. Measure display memory and redraw costs on each target before requiring a framebuffer.

The first planned handheld is a **ClockworkPi PicoCalc upgraded to a Pico 2 (RP2350)**. The **RP2350-PiZero** is a possible desktop counterpart. Defer board-specific implementation until hardware is available. Start with a shared text editor and shell design that can adapt to different screen sizes, keyboard drivers and storage. Keep optional external RAM out of the minimum requirements. Validate the real peripherals and memory budget on each board before claiming support.

### Self-contained browser workstation

Edit, check, compile and run a small project locally in a browser, including
VS Code for the Web. Share the same TurboWAT services with desktop editors,
an independent playground and the [command line](#code-navigation-for-people-and-agents).
No remote build service or native tool installation should be required.

1. Package a TurboWAT-written language server as Wasm. Run it in a worker.
   Limit the extension glue to editor integration, message transport and
   host services. Feed it unsaved buffers and workspace URIs through
   `vscode.workspace.fs`. Snapshot inputs before synchronous compiler reads.
   Check diagnostics and navigation across two modules, including edits
   during an outstanding query. Drop stale responses and support cancellation.
2. Bundle the compiler, build driver, formatter, libwat sources and offline
   help. Give workers bounded scratch and explicit workspace permissions.
   Rebuild a modified dependency locally. Compare the Wasm with a desktop
   build using the same revision, edition, input bytes and target.
3. Run guest Wasm only on request in a separate, terminable worker with
   explicit imports, resource budgets and captured standard streams.
   Test denial of workspace and network access. Cross-compile a native
   artifact for download and verify it separately on its target.
4. Test desktop VS Code, vscode.dev and github.dev separately. Package a
   standalone playground for offline use after provisioning. Measure bundle
   size, cold start, edit latency, scratch space and peak memory. Verify a
   disconnected edit/build/run cycle independently of hosted editor access.

Start with the [bitmap editor and simulated display](docs/language/0.9/aspirations/README.md#an-eight-byte-integration-test)
as a portable input/output test. Keep the [independent recovery route](docs/runbooks/SEED.md)
available without a browser.

## TWBOX

[TWBox](docs/TWBOX.md) exercises the Systems profile and libwat with a
[Toybox-inspired](https://github.com/landley/toybox) suite. The first
standard-stream milestone builds `true`, `false`, `echo`, `yes`, `cat`,
`head` and `wc` together and separately for DOS, Linux, Windows x64 and Wasm.
[Reference comparisons](tests/twbox_reference.py) cover both invocation styles on Linux and Windows.
[File handles](src/libwat/files.tw) let `cat`, `head` and `wc` mix named
files and borrowed stdin. Standalone [tee](src/tee.tw) uses create,
truncate and append on modern hosts. It shares [caller-local memory
helpers](docs/LIBWAT.md#caller-local-growth-and-block-transfers) with
`sort`, `grep`, `tail` and standalone [cp](src/cp.tw). [libwat.fs](docs/LIBWAT.md#filesystem)
now supplies open-file identity, metadata, host-aware paths, directory
iteration and mutation on Windows x64, Linux x64 and opt-in Wasm hosts.
[sort -o and uniq output](docs/TWBOX.md#named-output-in-sort-and-uniq)
use private scratch and handle-based copying to preserve destination
links and permissions. [ls](src/ls.tw) exercises directory enumeration,
no-follow metadata and block transfers. [find](src/find.tw) walks trees
without following links. Both use the 0.9 wide memory operations. Exercise
directory creation with `mkdir`. For safe mutation in changing trees,
investigate handle-relative traversal and removal.

Priorities from testing the standalone programs on modern hosts

* Drain the entire Linux directory batch before refilling. Verify every name
  exactly once on a WSL-mounted Windows directory as well as a Linux volume.
  Return entry kind when available, with an explicit unknown fallback.
* Prevent reopened files from inheriting the role of closed standard
  descriptors. Test all three streams closed individually and in combination.
  Expose metadata for redirected streams so tools can reject self-appending
  input before copying bytes.
* Distinguish an unrepresentable Windows name from a failed directory read.
  Permit iteration past that entry and preserve an error exit in the client.
  Test extended path separators, long names and trailing-dot identity.
* Check Windows device handles and creation versus truncation of hidden
  files. Add local time conversion and compare against host fixtures.

| Next commands | What they exercise |
| --- | --- |
| `mkdir`, `find` | File handles, paths, directory iteration, metadata and error reporting |
| `grep`, `sed`, `sort`, `uniq` | Pattern matching, text processing and external merge sorting with bounded RAM |
| `tar`, `gzip` | Binary formats, streaming compression and large file offsets |
| `sh`, `ps`, networking tools | Processes, pipes, signals and sockets on hosts that provide them |

Use [Toybox's tests](https://github.com/landley/toybox/tree/master/tests)
and a pinned reference build to compare stdout, stderr, exit status and
filesystem effects for supported cases. Record executable size, peak RAM,
scratch space and elapsed time. Extend the [command matrix](docs/TWBOX.md)
before porting the suite to WASI and PicoCalc.

On the 48 KiB PC, compare standalone tools with a resident dispatcher
that loads one command at a time. Measure floppy reads and command
startup time. Keep the ability to build a command separate from the
memory needed to run it.

## Offline distribution and manuals

Plan a [four-disk 1.44 MB edition and three printed books](docs/design/WORKSTATION.md). Preserve the 360 KiB recovery path. Test the distribution with a USB floppy drive and verify the documented procedures offline. Start with LuaLaTeX and evaluate ConTeXt for the print edition.

## Multi-target builds

- [ ] Let one TWMAKE invocation request several targets. Partition frontend
  work by address width, layout, compile-time settings, capabilities and
  imports. Share canonical Wasm and interfaces only within compatible groups.
  Include edition, input and dependency digests, tool revisions and the
  relevant target contract in cache keys. Isolate packaging changes.
- [ ] Compare Linux x86-64 and Windows x64 outputs against their separate
  clean builds. Repeat after body and interface edits. Measure shared work,
  time, peak memory, temporary space and failures per target. Preserve
  successful artifacts without declaring a partial release complete.
  Support sequential hosts and bounded parallelism on larger ones.
- [ ] Explore retained portable artifacts and trusted home-lab workers once
  reproducible local builds establish the interface and capability checks.

## TWMAKE Â· Build from local and published Wasm

The [native TWMAKE driver](compiler/make/jobs.tw) builds local source graphs
on Linux x86-64 and [Windows x64](compiler/make/winjobs.tw). It checks
cached source contracts and resolves imports in
TurboWAT. Keep local cache formats separate from external artifacts.
Preserve
the archived MKWAT commands on existing media and test
compatibility with generated batch files before migrating. Keep local
projects and offline builds usable without a registry or network client.

On modern hosts, let the same build accept a local Wasm file, an HTTPS
asset such as a GitHub Release download, or an OCI reference such as a
package in GitHub Container Registry. Start with a local file. Separate
retrieval from compilation so the compiler always consumes verified local
bytes. Record the resolved artifact digest, target, toolchain and adapter
versions. Test an offline rebuild from the cache after the remote tag moves.
Building a downloaded program must never implicitly execute it.

Inspect the artifact before choosing a backend. Distinguish a core module
from a component or an interface package. Report missing Wasm operations,
entry points and host services by name. Compare the same supported input
from disk, HTTPS and the registry for identical native output. Explore
[wkg registry discovery](https://github.com/bytecodealliance/wasm-pkg-tools/blob/main/docs/registry-metadata.md)
for named packages after direct references work.

## Porting TurboWAT and its libraries together

Make a port useful one capability at a time. Start with an import-free
library such as [shift](examples/abi/shift.tw). Verify identical values
on core Wasm and the new backend. Then provide a target adapter for
console output and run a shared program unchanged. Publish the supported
Wasm features, memory budget and host imports alongside the port.
Add files, clocks, networking and other services independently. Report
missing requirements before execution wherever the link can establish them.

- [x] Run a handwritten area32 operation through a synchronous component
  export and check the same arithmetic on Wasm, 8086 and x86-64.
- [x] Generate private area32 entries from logical signatures and verify the
  physical layout against the handwritten examples.
- [ ] Round-trip the point interface through WIT, generate both adapter
  directions and verify them with an independent component runtime.
  Keep component tools outside the small-host bootstrap.
- [ ] Test a library with allocated results, cleanup, failure and reentry
  before expanding to resources or asynchronous interfaces.

## Embedded hosts and interpreter bootstrap

Share one portable execution core between [scripting](#native-scripts-and-the-gslib-port)
and bringing up a new machine. Keep canonical Wasm as the interchange format.

### Embedding API

- [ ] Prototype a C host library, provisionally `libturbowat`. Keep
  `libwat` as the guest standard library. Create independent instances,
  register typed imports and capabilities, load Wasm, call exports,
  collect results, diagnostics and traps, then release resources.
- [ ] Accept host buffers, arenas, scratch storage and I/O callbacks.
  Make source compilation from memory optional. Support plugin hosts
  without a filesystem, OS, threads, GC or executable memory.
- [ ] Run the same plugin on an existing engine and the small interpreter.
  Compare results, host effects, errors and peak memory. Exercise denied
  imports, invalid modules, isolation and execution and memory budgets
  before accepting untrusted plugins.
- [ ] Offer native execution for trusted code where permitted. Explore
  on-demand in-memory compilation and caching, or loading AOT artifacts
  under platform rules. Native execution alone provides no sandbox.

### Interpreter first on a new machine

- [x] [Port the TW0 workstation to a twelve-operation CPU](experiments/tw0/PORTING.md),
  compare the diagnostic with the 386 and reproduce all three guest tools twice.
- [x] Compare [four and sixteen operations](experiments/tw0/PORTING.md#four-and-sixteen-operations)
  on the same TW0 diagnostic, rebuilds and interactive program.

- [x] [Measure TW0](experiments/tw0/README.md) as an alternative to direct
  interpretation. Reproduce the Wasm seed, generate the bridge and
  compile the nine maintained frontend units under a sub-256-byte 386 core.
- [x] [Host the bootstrap development environment on TW0](experiments/tw0/CONSOLE.md).
  Edit source, compile to Wasm, translate and execute inside the guest.
  Rebuild the compiler, translator and monitor twice with the 229-byte
  interpreter and verify each image against its parent.
- [ ] Compare total bootstrap size including translation, memory, host
  setup and I/O with direct interpretation in seed/recover.c. Measure
  actual high-water marks and retain the independent C99 recovery path.

- [ ] Document the exact core Wasm subset the bootstrap uses. Reject
  unsupported features explicitly. Port a direct interpreter and minimal
  host adapter and compare a small program with an independent engine.
  Keep any predecoded branches, immediates or internal bytecode private.
- [ ] Bind the compiler modules and tools with shared workspace, source
  rereads, scratch records and output hooks. Rebuild the compiler Wasm
  byte for byte against the independent host.
- [ ] Develop the target backend in TurboWAT and run it interpreted to
  produce a native executable. Measure interpreter size, compiler and
  guest memory, stack, scratch I/O and elapsed time separately. Investigate
  whether the combined workspace can serve the 48 KiB recovery path.

## Long-term goal Â· Compile prebuilt WASI programs to native code

Use Wasm as a distribution format. Given a supported precompiled module,
produce a standalone native executable without needing the original source
or a Wasm runtime on the target. Keep the small, import-free bootstrap
profile available for recovery.

Start with WASI Preview 1 commands exporting `_start`. Build on the native
output adapter to support `fd_write`, then add `fd_read` and `proc_exit`.
Consider Preview 1 as a long-term compatibility target in both directions,
emitting WASI modules and compiling existing binaries to native code.
Track Preview 2, Preview 3, async support and future revisions. Explore
WIT import and export plus Canonical ABI adapters at generated interface
boundaries so the small host can remain independent of the Component Model.
Track the Wasm features required by each fixture separately from the host
calls it needs. Test binaries from other toolchains against a reference
WASI runtime and publish supported features and resource limits per target.

Evaluate WASIX separately on Linux x86-64. Inventory required imports
per program, including threads, processes, sockets and filesystem access.
Reject unavailable services explicitly. Keep component-model support a
separate milestone from core WASI Preview 1 and WASIX modules.

### WASIX to native Windows

After the native toolchain and Windows x64 adapter are in place, compile
prebuilt WASIX modules to standalone PE32+ executables. Start with a
third-party command that uses a WASIX-specific import. Run it on Windows
without WSL or a separately installed Wasm runtime. Compare output, exit
status and filesystem effects with the same module running under Wasmer.

Link only the adapters each program needs. Map file and terminal operations
to Windows APIs and sockets to Winsock. Preserve capability restrictions
and test path handling, threads, process creation and signals separately.
Treat fork semantics as a distinct compatibility problem. Report unsupported
imports at link time and publish the supported subset per Windows target.

## Native scripts and the GSLIB port

Start on Linux x86-64 with one `turbowat` executable. Make
`turbowat hello.tw` and an executable script beginning with
`#!/usr/bin/env turbowat` behave alike. Preserve source line numbers,
arguments, standard streams and exit status. Compile on demand through
Wasm to native code, link the required library members and run the ELF
without leaving build artifacts. Try an anonymous executable file with
`memfd_create` and `fexecve`. Keep the streaming tools for small hosts.

Compare the same source as a script and a standalone executable.
Measure cold and warm time to first output, peak memory and scratch
space against the separate tools. Also explore source from stdin,
running supported Wasm directly through the native backend, and saving
Wasm or native output with the same driver.

Use the Atra implementation in Auditable's `ext/gslib/gslib.atra` as
the reference for a GSLIB port. Start with the 13-word integer state
of `acorni`. Compare every update for fixed seeds before adding its
normalized `f64` result. Then add double-precision arithmetic, array
access and the math functions needed by the next routines. Preserve
accumulation order and document numerical tolerances.

Work toward a runnable `./kb2d.tw` kriging example. Read a small data
set, compare estimates and variances with Atra, then repeat with the
standalone build. Grow the port one tested routine at a time.

## Cross-compilation

Track each host and target pair separately. Record what the host can build
offline, its peak RAM and disk use, any external tools required, and where
the resulting program actually ran. Count a new compiler host separately
from a new output format.

| Build host | Target | Evidence or next test |
| --- | --- | --- |
| 48 KiB DOS PC | DOS 8086 MZ | The archived DOS build built checked filters and ran them on an XT. |
| 48 KiB DOS PC | Linux x86-64 ELF | The archived cross-build rebuilt six executables and tested checked applications on Linux. |
| Workstation, then DOS PC | macOS arm64 Mach-O | Proposed. Start with an exit status, then a filter with observable output. |

For Apple Silicon, separate AArch64 code generation from the Apple ABI,
Mach-O packaging and OS services. First compare a workstation build with
Wasm on an M-series Mac. Then carry the DOS-built executable over on
floppy, compare bytes before signing and repeat the execution test.
Document any signing or other preparation required on the Mac. Hosting
TurboWAT on macOS is a separate goal.

## Longer-term experiments

- **Native backend.** Explore segmented linking in TurboWAT.
- **Cross-compilation.** Explore ARM and RISC-V hosts and targets.
- **8-bit hosts.** Explore a disk-equipped 8-bit machine in emulation. First map code, data, stack, OS and file buffers into its address space. Try compiling a small program to Wasm there before attempting a self-rebuild. Running the compiler on that CPU and generating code for it are separate milestones.
- **Recovery.** Document the bootstrap chain in a printable manual and test reconstruction without network services.

These are possible experiments. Their order depends on what the measurements tell us.
