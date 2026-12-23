# Roadmap

The [first seven experiments](docs/HISTORY.md) established a self-reproducing frontend, native x86 targets and a Wasm decoder written in TurboWAT. Keep the [48 KiB bootstrap](docs/experiments/E21.md) as a measured recovery target. Larger hosts can use more resources. Track peak RAM, disk space, I/O and elapsed time separately.

## Development plan

The [0.8 language draft](docs/language/TurboWAT-0.8.md) separates working syntax, experiments, proposals and open decisions. Its [acceptance tests](docs/language/TurboWAT-0.8.md#10-evidence-and-compatibility) guide the language branches.

**[E69](docs/experiments/E69.md) moves fixed arrays to memory and widens both standalone emitters.** [E64](docs/experiments/E64.md) remains the complete recovery baseline. Keep [E60](docs/experiments/E60.md), [E58](docs/experiments/E58.md) and both [E50](docs/experiments/E50.md) disk pairs as regression tests. See the [recovery runbook](docs/runbooks/RECOVERY.md).

| Experiment | Depends on | What demonstrates success |
| --- | --- | --- |
| [E42 · File access and linking](docs/experiments/E42.md) | E41 | Done. Both linkers read objects directly. The three-unit build took 176.20 guest seconds on the 48 KiB PC. |
| [E43 · Module interfaces](docs/experiments/E43.md) | E42 | Done. AWL resolves named functions with 0–8 arguments and reports missing names, duplicates and mismatches. |
| [E44 · Packed symbols](docs/experiments/E44.md) | E43 | Done. 126 functions in one unit on the 48 KiB PC. AWC uses 773 of 1,680 name bytes for LEFT. |
| [E45 · Larger units](docs/experiments/E45.md) | E44 | Done. Calls cross index 127 on DOS and Linux. AWC accepts 253 slots in the original DOS process budget. |
| [E46 · Linux image size](docs/experiments/E46.md) | E42 and E45 | Done. Streamed 162,362 code bytes, relocated linear memory and ran a 162,914-byte ELF. |
| [E47 · Segmented 8086 output](docs/experiments/E47.md) | E42, E43 and E45 | Done. The 48 KiB PC built a 67,584-byte MZ and the 256 KiB XT ran it. |
| [E48 · Static libraries](docs/experiments/E48.md) | E43, E46 and E47 | Done. DOS and Linux selected two precompiled members from one root and omitted a third. |
| [E49 · Incremental MKWAT](docs/experiments/E49.md) | E42 and E48 | Done. DOS and Linux reused unchanged Wasm and matched clean builds after edits. |
| [E50 · Recovery rehearsal](docs/experiments/E50.md) | E45–E49 | Done. A 48 KiB PC rebuilt the DOS tools and cross-compiled six Linux x86-64 executables. |

The language branch runs through E43–E45, native output through E46–E47, and build tooling through E48–E49. Keep the original dense distribution and the E41 link stream available as comparison points.

### E51 · Language charter and checked slices

[The charter](docs/experiments/E51.md) sets out BOOT1, Systems and Scientific profiles, value semantics, arena lifetimes and feature acceptance tests. A checked four-byte view added 117 bytes on 8086 using existing operations. The compiler syntax is unchanged.

### E52 · Compact bounds checks

[Experimental wasm32 emitters](docs/experiments/E52.md) cut a dynamic checked read from 214 to 130 bytes on 8086 and from 188 to 157 on x86-64. Keep BOOT1 unchanged while evaluating the cost of adopting the two operations.

### E53 · Bounds checks in loops

[Reusing the loop condition](docs/experiments/E53.md) cut the emulated XT byte sum from 195.67 to 147.61 ms. The lookahead case still needs its own guard to preserve the first trap and earlier writes.

### E54 · Streaming loop checks

[One index and view pair](docs/experiments/E54.md) uses two existing workspace bytes and no extra state per nested loop. The original DOS compiler with slice syntax needs a 20 KiB code slot.

### E55 · Shared 8086 local loads

[A separate dense emitter](docs/experiments/E55.md) reduced the E54 compiler to 17,783 bytes. A 48 KiB PC translated the compiler from Wasm and reproduced the 144-byte sum module. The E50 recovery baseline uses E45.

### E56 · Checked DOS applications

[The 48 KiB build](docs/experiments/E56.md) reproduced both filters from source through Wasm to MZ executables. The 256 KiB XT returned 266 for the checked sum and status 253 for an invalidated index.

### E57 · Compiler size and speed

[Two XT trials](docs/experiments/E57.md) compare the same compiler with inline and shared local loads, including a rebuild of its own Wasm.

### E58 · Checked recovery

[The new recovery kits](docs/experiments/E58.md) add checked byte views to
the DOS and Linux application compilers. Both still start with the E50
seed binaries. The multi-unit linkers retain their previous instruction sets.

### E59 · Independent byte views

[Two views](docs/experiments/E59.md) can share storage with separate
bounds. The compiler fits the existing DOS slot with 71 bytes left.
Repeat both full recovery runs before promoting the experimental profile.

### E60 · Split the compiler

[The DOS frontend](docs/experiments/E60.md) has 49 definitions across
five units. Separate compilation lifts the seed's per-unit limit for
the whole program. The linked image still has to fit in memory.

### E61 · Overlays

[One shared code window](docs/experiments/E61.md) reduces the compiler's
DOS allocation from 23,408 to 15,584 bytes. Grouping the statement and
expression parsers cuts reloads at a cost of 2,544 extra bytes. Keep the
resident build wherever it fits.

### E62 · Record storage

[One 128-byte page](docs/experiments/E62.md) brings the DOS allocation
to 14,720 bytes. Both adapters use identical compiler code and reproduce
all five modules. Measure floppy latency before choosing the recovery layout.

### E63 · Types

[Explicit view lengths](docs/experiments/E63.md) use `s.len`. Both DOS
adapters reject incompatible assignments and reproduce the compiler.
The extra 410 native bytes fit in the existing overlay window.

### E64 · Recovery

The [two-phase compiler](docs/experiments/E64.md) swaps code once after
parsing. The PC linked and reproduced both phases from source, ran typed
programs and cross-built six Linux tools. All 59 outputs matched. The
parser has 344 usable bytes left in its code slot.

### E65 · Local structures

The [Point example](docs/experiments/E65.md) compiled and ran on the
48 KiB PC with a staged compiler. Its fields occupy scalar locals.
Copies are independent and the example matches handwritten scalar code
in size on all three targets.

### E66 · Compact parser

The [near linker](docs/experiments/E66.md) reduced GEN from 19,332 to
16,670 bytes. The 48 KiB PC linked both phases and ran Point. Keep the
16,896-byte slot as a regression test. The E65 slot allows 2,785 more
bytes of parser code when the next language feature needs them.

### E67 · Nested structures

The [rectangle](tests/fixtures/rect67.tw) ran on the 48 KiB PC. The
parser uses 17,694 bytes with 1,761 usable bytes left in the E65 slot.

### E68 · Fixed local arrays

The [four-point example](tests/fixtures/array68.tw) compiled and ran on
the 48 KiB PC using paired overlays. The overlay compiler rebuilt its own
five Wasm units under guarded emulation. Packaging overlays still needs
the workstation. Keep independent recovery of this layout on the build
roadmap and measure the cost of dynamic indexing as array sizes grow.

### Unladen WAT · permanent engineering track

Track the cost and removal of implementation limits alongside every
experiment. The [open work and acceptance tests](docs/UNLADEN.md) start
from the [E68 audit](docs/LIMITS.md). Keep measuring compiler host and
application target separately.

[E69](docs/experiments/E69.md) uses checked static array frames in closed
modules, reuses slots after blocks and supports 253 functions through the
standalone native emitters. Next, define frame ownership across compilation
units before allowing multiple modules to allocate the same memory.

### Next language work

Treat a 1.44 MB development disk as a distribution goal. Preserve the two
360 KiB recovery disks and use a modern workstation for everyday development.

Use the [E68 limits inventory](docs/LIMITS.md) to track constraints by tool.
The proposed sequence puts aggregate storage ahead of the calling convention.

| Experiment | Acceptance goal |
| --- | --- |
| E69 · Memory-backed arrays | Done for closed modules. Mixed memory use, standalone structure storage and recursive frames remain on the permanent track. |
| E70 · Structure parameters and results | Specify value passing across units, test caller independence, and verify that the linkers accept the required checks. |
| E71 · Associated functions and methods | Resolve nested receivers statically and evaluate the receiver once. Keep composition as the object model. |
| E72 · Compiler capacity | Revisit the emitter slot, overlay recovery, symbol tables, local budgets and output ceilings. Measure each change on both small and modern hosts. |

Track the following [0.8 language goals](docs/language/TurboWAT-0.8.md)
individually. Check each off when the compiler and tests demonstrate it.

- [x] Nested structures. Copy a rectangle containing two points, update
  `copy.origin.x` and verify the original is unchanged.
- [x] Fixed arrays and iteration. Traverse a `[4]Point`, check independent
  copies and reject or trap an out-of-bounds index.
- [x] Memory-backed arrays. Demonstrate a local array wider than
  24 scalar leaves and measure indexing and traversal as length increases.
- [ ] Structure parameters and return values. Pass a `Point` by value
  across a compilation unit boundary, return a modified point and verify
  the caller's original is unchanged.
- [ ] Methods. Support associated functions and uniform function call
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

Keep [address width](docs/experiments/E51.md#address-width) independent of
profile and CPU. E52 stays wasm32. After fixed-width integer support, test
the same Systems and Scientific source under both memory models. Compare
results in the shared range, then exercise a byte above 4 GiB on a capable
host, checked narrowing and incompatible slice layouts at link time.
Keep the BOOT1 recovery build independent of Memory64.

### Wasm custom sections

Follow the [Wasm binary format](https://webassembly.github.io/spec/core/binary/modules.html) and the [BOOT1 contract](docs/language/TurboWAT-0.7.md#4-portable-binary-contract). Keep the default bootstrap output free of custom sections.

1. **Read and skip.** Audit decoders, emitters and linkers. Accept section ID zero at every section boundary, including repeated names. Check lengths and UTF-8 names. Seek or drain unknown payloads with bounded memory. Test truncated sections and payloads larger than available RAM. Measure disk traffic on the 48 KiB PC.
2. **Inspect and strip.** List names, offsets and sizes, extract payloads and strip custom sections while preserving standard section bytes. Start with the conventional `name` section. Compare execution before and after stripping in an independent engine and on DOS and Linux, including a failing bounds check.
3. **Describe libraries.** Try a versioned `tw.interface` with `tw.types` and `tw.docs` so a tool can import a library and display offline help without separate headers. Explore generic definitions for later specialization. Document which development operations need this information after distribution.
4. **Debug and optimize.** Try delta-encoded source locations and translate them to native addresses during emission. Evaluate alignment, aliasing and lifetime hints. Verify assumptions before using them. Discard unusable hints and preserve program behaviour without them.
5. **Preserve and distribute.** Compare minimal, release, development and archival builds. Explore embedding source, build instructions, tool versions, documentation and licensing information. Test offline extraction and rebuilding. Measure the extra bytes and read time for each profile.

Treat section names as proposals. Prefer existing conventions where they fit. Place information needed by a streaming compiler before code and bulky optional material after it. Keep execution independent of every custom payload, even when stripping one removes a development feature.

### Other branches to revisit

* **Memory safety.** Explore explicit arenas and compare them with ideas from Vale, including generational references. Start with a reference that outlives an arena reset. Test whether the compiler can reject it or the runtime can detect it after address reuse. Measure code size, memory and execution time on both targets before choosing language rules.

* **Native scripts.** Build a [single-executable runner](#native-scripts-and-the-gslib-port) for modern hosts and use it to run a TurboWAT port of Atra's GSLIB.
* **Libraries.** Continue [libwat](docs/design/WORKSTATION.md#small-libraries) after named exports with byte strings, memory operations, integer conversions, formatted I/O and application file access. Keep the existing argument iterator usable.
* **Workstation.** Build terminal controls, menus, an editor and graphics on the portable services. Track the [hardware and boot paths](#workstation-direction) separately from language releases.
* **Portability.** Keep [WASI](#long-term-goal--compile-prebuilt-wasi-programs-to-native-code), ARM, RISC-V and disk-equipped 8-bit hosts as distinct investigations. Separate running programs from hosting the compiler.
* **Distribution.** Preserve the [offline disks and printed manuals](#offline-distribution-and-manuals) alongside the recovery procedure.

## E08 · First native emitter

The first [8086 emitter](src/backend/emit86.tw) handled one straight-line i32 function. The [E08 results](docs/design/E08.md) include byte comparisons with the C backend and an emulated XT run.

## E09 · Checked memory and structured control

The [E09 emitter](docs/design/E09.md) compiled and ran the sum loop on an emulated XT. Its branch storage is bounded at eight bytes per control level. Memory tests cover both pages and traps.

## E10 · Multiple functions and direct calls

The [E10 emitter](docs/design/E10.md) translates the frontend, decoder and itself. The emulated XT reproduced the native emitter body. The baseline build uses no C backend.

## E11 · Rebuild the baseline DOS tools

The [E11 packager](docs/design/E11.md) writes complete DOS executables. The compiler, emitter and packager can rebuild all three tools from source on DOS and run the second generation.

## E12 · Selectable compact emission

The [E12 emitter](docs/design/E12.md) matches `86c` and saves 944 bytes across the E12 DOS executables. Both modes reproduce the tools under DOSBox.

## E13 · Dense emission

The [dense build](docs/design/E13.md) matches `86d` and fits all three executables in 31,808 bytes. It shares arithmetic and memory routines across functions and keeps the single-pass reader.

## E14 · Compare the complete XT bootstrap

All three modes rebuilt and ran on the [emulated XT](docs/experiments/E14.md). Dense used the least disk space and stack and finished in about 307 guest seconds. These are single-run observations.

## E15 · Memory accounting and language growth

[Access traces and guarded replays](docs/experiments/E15.md) show that the dense build stages fit within 32 KiB of guest data for the measured files when their exact sizes are known. The [resource model](docs/design/E15.md) separates file buffering from the storage needed for names, types, imported interfaces and diagnostics. Review both costs whenever the language changes. Preserve the small bootstrap subset for recovery.

## E16 · Refillable input

[Experimental Node and DOS filters](docs/design/E16.md) read known-length files through a fixed window. The frontend also retains 32 bytes of history. The three tools reproduce the resident compiler with a 31-byte input window. Output still needs a contiguous buffer.

## E17 · Output and fixups

The [file-backed Node experiment](docs/experiments/E17.md) spools frontend bodies, patches seekable machine code and packages executables sequentially. With 512-byte blocks the largest explicit workspace and buffers total 3,880 bytes. Direct patching required fewer writes to earlier positions than replaying a separate log.

## E18 · Constrained rebuild

[Six generations](docs/experiments/E18.md) reproduced the dense filters under progressively smaller data limits down to 4 KiB. The largest DOS program reserved 24,336 bytes including its code slot, loader, stack and PSP. The OS and environment require additional memory.

## E19 · Whole-machine XT rebuild

The [single-floppy experiment](docs/experiments/E19.md) passed at 176, 192 and 256 KiB. The 160 KiB guest stopped in FreeCOM before the batch. Rebuilding the tools took about ten guest minutes and the complete run left 12 KiB on the floppy.

## E20 · DOS runtime detection

[One compiler loader](docs/experiments/E20.md) uses a fresh scratch directory on DOS 2 and exclusive file creation on DOS 3 and later.

## E21 · MS-DOS 2.00

[The full rebuild](docs/experiments/E21.md) passed on a 64 KiB XT and a 48 KiB PC in 86Box. The PC used a 17 KiB compiler code slot. Both runs kept 4 KiB of data and verified nine files.

## E22 · First x86-64 emitter

[The TurboWAT emitter](docs/design/E22.md) produces raw x86-64 arithmetic functions. The 8086 cross-build fits the guarded 4 KiB data budget. Native Linux calls match Wasm.

## E23 · Rebuild the tools on x86-64

[The native frontend and emitter](docs/design/E23.md) reproduce five x86-64 tool images. The guarded 8086 cross-build generates identical frontend and emitter images with 4 KiB of data.

## E24 · Standalone Linux filters

[Three Linux x86-64 executables](docs/design/E24.md) reproduce themselves and an uppercase filter using only the previous generation and sources.

## E25 · Cross-compile from DOS to Linux

[The 48 KiB PC](docs/experiments/E25.md) built the Linux tools and example on one floppy. Those binaries rebuilt themselves on Linux.

## E26 · Time generated programs on the XT

[Four execution benchmarks](docs/experiments/E26.md) compare three TurboWAT modes with Open Watcom C and handwritten 8086. Compact won or tied among TurboWAT modes.

## E27 · Arithmetic optimization

[The new 8086 mode](docs/experiments/E27.md) folds constants and uses immediate arithmetic and repeated doubling. The dense build still reproduces on 48 KiB.

## E28 · One operand in registers

[Keeping the top result in DX:AX](docs/experiments/E28.md) and using argument slots directly reduced execution time across all four XT benchmarks. The dense DOS executables total exactly 32 KiB.

## E29 · Checked byte accesses

[Byte loads and stores](docs/experiments/E29.md) avoid saving DS and reuse DX:AX in `-O2`.

## E30 · Literal byte stores

[Direct immediate stores](docs/experiments/E30.md) remove 48,480 bytes of stack traffic per sieve run.

## E31 · Direct conditional branches

[Branching on comparison flags](docs/experiments/E31.md) saves 15 bytes per fused test.

## E32 · Arithmetic with locals

[Direct local operands](docs/experiments/E32.md) reduce code size in all four XT kernels.

## E33 · Bounds check costs

[Paired XT measurements](docs/experiments/E33.md) found a small speedup for upper-page scratch buffers and none on the original kernels. Keep the checked emitter as the default.

## E34 · Two floppy drives

The [48 KiB DOS workstation](docs/experiments/E34.md) keeps the system and seed tools on A: and rebuilds on B:. All nine outputs matched and the system disk stayed unchanged.

## E35 · Print from a precompiled Wasm program

The [application emitter and packager](docs/experiments/E35.md) bind `platform.write` on DOS. The 48 KiB PC compiled a WABT-built module without its source. The resulting EXE printed across the 64 KiB boundary on a 176 KiB XT.

## E36 · Interactive DOS programs

The [input experiment](docs/experiments/E36.md) adds `platform.read` for console and redirected input. An emulated XT ran a greeting and a [numbered menu](examples/menu.tw) that responds to repeated choices.

## E37 · Run the same interactive programs on Linux

The [Linux application tools](docs/experiments/E37.md) translate unchanged E36 GREET.WAS and MENU.WAS into standalone x86-64 executables. The menu responds over an open pipe. The native Linux filters rebuild both tools byte for byte.

## E38 · Compile applications from source

The [application frontend](docs/experiments/E38.md) compiles the menu directly on DOS and Linux. The 48 KiB PC rebuilt the compiler and used the new copy to build the menu.

## E39 · Portable command-line arguments

[libwat.args](docs/experiments/E39.md) handles long options and values. The same greeting runs on DOS, Linux x86-64 and the Node Wasm host.

## E40 · More imports

[TAG](docs/experiments/E40.md) uses `platform.arg`, `platform.read` and `platform.write` together. The frontend shares space across all external names. The resident compiler uses the available gap before its buffers. The DOS compiler keeps a 128-byte pool and rebuilt itself on the 48 KiB PC.

## E41 · Separate compilation and MKWAT

The [streaming linker](docs/experiments/E41.md) reuses the compiler's per-unit limits. A 48 KiB PC built a 65-function program from source using a batch file generated by MKWAT. It also linked and packaged 1,029 function bodies from precompiled units. Keep the 32 KiB dense distribution as a recovery milestone. Measure working RAM, disk space, execution requirements and elapsed time separately.

## E50 · Recovery rehearsal

[Two clean-disk builds](docs/experiments/E50.md) start with the streaming compiler and emitter plus fixed DOS loaders. The recovered DOS tools built the three-unit demo. The Linux tools reproduced all eight Wasm modules on the cross-build disk and passed the incremental build checks.

## E49 · Incremental MKWAT

[The planner](docs/experiments/E49.md) compares source and object bytes with a saved copy, then selects dependencies again after compilation. The 48 KiB PC built the same executable in 174 seconds cold and 81 seconds warm.

## E48 · Static libraries

[The selector](docs/experiments/E48.md) follows imports in compiled objects and emits a dependency-ordered list for AWL. E49 reruns selection after updating changed objects.

## E47 · Segmented DOS output

[The DOS linker and packager](docs/experiments/E47.md) place one function per segment and stream relocation records into the MZ header. Keep E45 for smaller programs. E48 should select library members before placement so unused code costs no paragraphs or relocations.

## E46 · Streaming Linux output

[The Linux linker and packager](docs/experiments/E46.md) use a 64 KiB output window and seekable scratch storage. The application keeps its 128 KiB memory above the executable.

## E45 · Larger units

[Variable-length indices](docs/experiments/E45.md) allow 253 functions including imports. The 48 KiB PC built a library with 130 public functions. The larger tables leave 1,392 directory bytes for public names. Revisit directory storage alongside E48, and keep E44 for projects that need more name space.

## E44 · Packed symbols

[AWC shares a name pool](docs/experiments/E44.md) between imports and functions. The 48-function chain uses 276 bytes of names. E45 needs variable-length Wasm counts and indices, a wider call marker and room for more entries in AWL. Track the smaller 1,776-byte public directory as a separate limit.

## E43 · Named exports

[The library example](docs/experiments/E43.md) built on a 48 KiB PC and ran on a 176 KiB XT and Linux x86-64. The E43 compiler reserves 32 bytes for each function name.

## E42 · Direct object input

[AWL reads each object once](docs/experiments/E42.md) on DOS and Linux. The three-unit source build is faster on both emulated machines. A preassembled E41 container remains useful on a floppy when many files are already compiled. The [development plan](#development-plan) tracks the follow-up experiments.

## Workstation direction

We want a compiler that people can recover, use for real programs and carry between architectures. A practical test of all three goals is to edit a program, rebuild the tools offline and produce an executable for another machine.

Grow [libwat, the optional standard library](docs/design/WORKSTATION.md#small-libraries), with byte strings, conversions, formatted output and file access.

Explore sizing the DOS workspace from available memory. Account for the input history, output prefix and loader buffers together. Preserve the smallest configuration and recover code space before growing the compiler further.

Explore [bootable workstations](docs/design/WORKSTATION.md#bootable-workstations) as a UEFI application under QEMU/OVMF and as a minimal Linux userspace.

For full-screen text programs, explore individual key events, cursor positioning, colored character cells and bounded updates. Try a menu with arrow keys, a highlighted selection, Enter to choose and Escape to return. Reuse the controls for dialogs, a file browser and an editor. Restore the screen and keyboard state on exit.

Explore pixel graphics separately. Start with drawing lines, rectangles, text and small bitmaps. Measure display memory and redraw costs on each target before requiring a framebuffer.

The first planned handheld is a **ClockworkPi PicoCalc upgraded to a Pico 2 (RP2350)**. The **RP2350-PiZero** is a possible desktop counterpart. Defer board-specific implementation until hardware is available. Start with a shared text editor and shell design that can adapt to different screen sizes, keyboard drivers and storage. Keep optional external RAM out of the minimum requirements. Validate the real peripherals and memory budget on each board before claiming support.

## Offline distribution and manuals

Plan a [four-disk 1.44 MB edition and three printed books](docs/design/WORKSTATION.md). Preserve the 360 KiB recovery path. Test the distribution with a USB floppy drive and verify the documented procedures offline. Start with LuaLaTeX and evaluate ConTeXt for the print edition.

## TWMAKE · Build from local and published Wasm

Use **TWMAKE** as the public name for the planned build driver. Preserve
the [MKWAT](docs/experiments/E49.md) commands on existing media and test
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

## Long-term goal · Compile prebuilt WASI programs to native code

Use Wasm as a distribution format. Given a supported precompiled module,
produce a standalone native executable without needing the original source
or a Wasm runtime on the target. Keep the small, import-free bootstrap
profile available for recovery.

Start with WASI Preview 1 commands exporting `_start`. Build on the native
output adapter to support `fd_write`, then add `fd_read` and `proc_exit`.
Track the Wasm features required by each fixture separately from the host
calls it needs. Test binaries from other toolchains against a reference
WASI runtime and publish supported features and resource limits per target.

Evaluate WASIX separately on Linux x86-64. Inventory required imports
per program, including threads, processes, sockets and filesystem access.
Reject unavailable services explicitly. Keep component-model support a
separate milestone from core WASI Preview 1 and WASIX modules.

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
| 48 KiB DOS PC | DOS 8086 MZ | [E56](docs/experiments/E56.md) built checked filters and ran them on an XT. |
| 48 KiB DOS PC | Linux x86-64 ELF | [E58](docs/experiments/E58.md) rebuilt six executables and tested checked applications on Linux. |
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
