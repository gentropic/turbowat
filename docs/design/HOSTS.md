# Compiler hosts and independent recovery

The goal is to install TurboWAT, compile and link local programs, and
rebuild the toolchain offline without Node, GNU binutils or Python on
the required path. Keep them available for independent verification.
Track three claims separately.

| Claim | Evidence required |
| --- | --- |
| Use an installed toolchain | In a clean environment compile source to Wasm, emit native code, link separate units and run the result with only the installed kit and OS services. |
| Rebuild from a native kit | Rebuild the frontend, emitters, linker, adapters, packagers and driver from maintained sources twice. Compare the two generations. Record every binary input. |
| Recover from the small seed | Start with the declared seed and a documented way to execute it. Reconstruct the kit without a hidden host tool, cached compiler, generated gate or network access. Rehearse the DOS path separately. |

## Signature policy

Word 1232 in the initial shared workspace carries the target's preferred
maximum direct parameter count. Zero selects the portable default of
1,000. The Node compile adapter accepts `{directLimit}` as its sixth
argument. SHAPE includes the trailing frame base in the comparison.
Only automatic private calls may switch to area32, and only if the
tuple fits the frame. The hint never rejects source or overrides an
explicit ABI. It does not change what the validating engine accepts.

On failure the adapter requests the engine's compile diagnostic. A
recognized V8 parameter rejection becomes `TW_HOST_SIGNATURE` with
logical and physical counts and the first matching function. Other
failures retain the engine reason. No unvalidated output is published.
An independent validator is still needed for targets beyond V8.

## Foundation measurements

The eight frontend modules now total 30,994 Wasm bytes. The DOS 2
process uses 23,168 bytes including PSP and stack, leaving 336 bytes
under the recovery budget. Its 17,568-byte code slot holds 10,062
resident bytes and a 7,494-byte maximum overlay, rounded to a paragraph.
The [workspace measurements](STORAGE.md#indexed-names) cover wide
units. The small examples below still use the same number of overlay
loads as the baseline. All four emitted identical Wasm to Node.

| Input | Stack bytes written | Scratch peak | Scratch seeks | Overlay loads | Code bytes read |
| --- | ---: | ---: | ---: | ---: | ---: |
| points.tw | 572 | 2,304 | 186 | 89 | 559,384 |
| named.tw | 472 | 1,792 | 151 | 99 | 660,806 |
| methods.tw | 606 | 4,096 | 402 | 177 | 1,125,963 |
| abi/scene.tw | 614 | 2,560 | 308 | 119 | 761,412 |

The larger resident code and changed overlays increase code traffic.
Scene adds eight seeks while the three other examples save seeks.
Measure code and scratch separately when batching work across overlays.

## Baseline at 6562e4d

Run `uv run --locked python tools/bench_hosts.py` with the
[development prerequisites](../DEVELOPMENT.md). It builds in a temporary
directory and compares DOS output byte for byte with Node. Measure again
before and after each change. Timing figures describe one run on
zero-gravitas, Ryzen AI 9 HX 370, Windows x64, Node v24.15.0.

| Workstation operation | Median ms |
| --- | ---: |
| Fresh process, `node tw.js check examples/points.tw` | 103.016 |
| Warm seed and bridge build of the frontend | 10.815 |
| Warm self-rebuild of all eight frontend units | 23.014 |
| Warm compilation of points.tw with the frontend available | 0.718 |
| Warm emission of that Wasm for 8086 / x86-64 | 0.161 / 0.036 |

Each time is a median of 21 runs. Fresh launches include process startup,
file access and the frontend build. The other rows are separate in-process
measurements from [bench.js](../../tools/bench.js). They cannot be
subtracted to isolate runtime overhead. Five separate fresh checks gave a
median peak process RSS of 52,536 KiB, including Node. The frontend modules
total 30,251 Wasm bytes. Neither figure measures live compiler data alone.
Add allocation counters for source, records, output, copies, code and stack
before deciding on workstation buffer sizes.

| Emulated DOS 2 input | Stack bytes written | Scratch peak | Scratch seeks | Overlay loads | Code bytes read | Wasm bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| points.tw | 536 | 2,304 | 228 | 89 | 555,615 | 314 |
| named.tw | 476 | 1,792 | 155 | 99 | 654,043 | 285 |
| methods.tw | 610 | 4,096 | 432 | 177 | 1,116,394 | 588 |
| abi/scene.tw | 584 | 2,560 | 300 | 119 | 754,553 | 477 |

The compiler process uses 22,352 of 23,504 bytes on the 48 KiB recovery
profile. Its 16,736-byte code slot holds 9,232 resident bytes plus the
largest overlay (EXPR, 7,495 bytes), rounded to a paragraph. The rest is
a 256-byte PSP, 2,704-byte loader, 1,632 data bytes and 1,024 stack bytes.
Keep stack margin. These samples do not establish worst-case stack use.
Read counts include the initial resident load. They measure logical I/O,
not physical floppy revolutions or elapsed time.

**First DOS experiment.** In methods.tw, MODULE and SHAPE alternate 46
times, accounting for 313,927 bytes read. The same pair accounts for
34 transitions in named.tw. In points.tw the busiest pair is VALUE and
EXPR. Trace the specific call sites, then try parsing a whole parameter
declaration in a single overlay visit. Compare total reads, scratch seeks,
stack and largest overlay on all four inputs and a full self-rebuild.
Combining MODULE and SHAPE wholesale would require 13,649 overlay bytes
where only 7,504 fit today. Keep the existing partition until measured
results justify changing it. Never cap program size to improve a benchmark.

## What still depends on the host

| Job today | Replacement and verification |
| --- | --- |
| [tw.js](../../tw.js) rebuilds from the seed on every invocation. [host.js](../../compiler/host.js) binds hooks, shares memory, pages records, patches output and validates Wasm. | Install the verified frontend once. Supply native file and record services. Compare output, diagnostics, short reads, failed writes and workspace reuse against the Wasm implementation. |
| [interface.js](../../compiler/interface.js) serializes source metadata and verifies typed graphs. [link.js](../../compiler/link.js) executes independent Wasm instances. | Implement graph checks and interface reading and writing in TurboWAT. Retain source names and defaults for rebuilds, and preserve digest checks, nominal type comparison, calling forms and ordered results. Keep the Wasm engine as a reference. |
| [Native link driver](../../tools/link.js) plans relocations. [assemble.js](../../tools/assemble.js) invokes GNU as and ld for graph gates. | Emit the specific entry, transfer and return sequences and their fixups in TurboWAT. Compare instruction bytes where deterministic, then execute both versions on identical inputs. |
| [dos.py](../../tools/dos.py) partitions overlays, patches calls, assembles the loader and gates, reads symbols with nm and packages MZ files. | Generate the overlay map and gates from typed relocation records. Emit the loader and MZ header from maintained sources. Compare gate targets, segment sizes, disk behavior and recovery. |
| Tests and benchmarks use Node, Python, Unicorn and other host tools. | Keep independent oracles. A release build and a recovery drill must succeed with those tools absent. |

The ordinary native emitters and the [DOS](../../compiler/backend/pack86.tw)
and [Linux](../../compiler/backend/pack64.tw) filter packagers already
produce machine code in TurboWAT. Reuse them. There is no need to build a
general assembler to replace a few families of gates. Copying preassembled
blobs into a release would still leave their reconstruction unresolved.

## Delivery order

The [compiler review](REVIEW.md) adds lookup and host-contract work
before committing to the first host ABI. The order below covers the
dependency migration itself.

1. **First native compiler host.** Start with a Linux x86-64 command taking
   a local source file and producing Wasm. Bootstrap this first image using
   the existing tools and record that dependency. Reuse the x86-64 object
   emitter and give the eight trusted frontend units one shared workspace.
   Bind STREAM's refill and write hooks explicitly, including random source
   reads, paged metadata, prefix flushes and body patches. Invoke MODULE.run
   with the source length. The public area32 graph linker gives each unit
   its own memory, which would break this internal contract. Keep the two
   paths distinct. Test points, methods, errors with byte positions and all
   eight self-rebuilt units with Node unavailable at runtime. Keep the
   portable Wasm artifacts. Plan a Windows x64 adapter for zero-gravitas
   using its actual executable format and calling convention.
2. **Own the native gates.** In parallel with the host, emit position-independent
   x86-64 import jumps and 8086 gates from checked layouts. Eliminate as and
   ld first for the split-result example, then for mixed graphs, callbacks,
   traps and crossed pages. Preserve the existing frame and memory contracts.
   Port the DOS overlay patcher and loader separately to remove nm and the
   remaining assembler jobs. Running the graphs still requires a host adapter.
3. **Make TWMAKE drive a local build.** Port plan parsing, dependency tracking,
   checked interfaces and relocation to TurboWAT. Package native graphs with
   the appropriate memory setup. Rebuild just the affected callers after a
   default changes, even when the provider Wasm stays identical. Test clean
   and incremental outputs, stale manifests and missing tools offline.
4. **Close the bootstrap.** Use the native kit to rebuild itself twice from
   clean directories with no fallback to Node, Python, as, ld or nm. Compare
   Wasm, interfaces and deterministic native images and investigate differences.
   List the trusted inputs, including any native stage-zero executable.
   The frozen Wasm seed alone cannot execute itself. Separately prove a
   minimal seed execution path and the two-drive DOS recovery procedure,
   checking the system disk remains unchanged.

Keep the [limits register](../LIMITS.md) and [recovery roadmap](../../ROADMAP.md)
current. Promote each replacement only after parity, resource measurements
and a build with the retired dependency unavailable.
