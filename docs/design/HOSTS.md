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

## Linux x86-64 compiler

The [Linux driver](../../runtime/compiler64.s) and
[bootstrap linker](../../tools/compiler64.js) produce a static ELF
named twc. There is no interpreter, dynamic loader or libc dependency.
The executable accepts a local source path and writes Wasm to stdout
or to a named destination. See [build and verification](../DEVELOPMENT.md#standalone-linux-compiler).

### Trusted inputs and shared memory

Node runs the seed and bridge to build the frontend and uses it to
compile the x86-64 emitter. The emitter translates each frontend
module in object mode. The linker checks fixed memory declarations,
import names, i32 arities and jump slots. It replaces each five-byte
stub with a jump to the matching export or one of two host services.
GNU as and ld assemble the Linux driver and resolve those jumps.
Only the trusted compiler units may use this layout. Ordinary area32
applications retain separate memories, validation and transfer gates.

The driver calls MODULE.run with the byte count. RSI points to the
shared 128 KiB workspace. R11 saves the entry stack for trap unwinding
and must be restored across service syscalls. The last parameter is
nearest the return address. The service removes its own arguments.
All state belongs to one process and is discarded on exit.

* The input snapshot supports sequential 4 KiB refills and absolute
  source rereads. Source length must fit 2^31 - 2 - 2896 bytes.
* Each of 32 [scratch columns](STORAGE.md#record-interface) grows
  independently. An absent cell reads zero. Anonymous mappings start
  at 4 KiB and grow geometrically using mremap. Source, prefix, body
  and records consume additional memory outside the guest workspace.
  This version has no explicit file-backed spill policy.
* A prefix flush copies bytes before the next section can overwrite
  them. Body writes append or patch an existing byte. After checking
  the consumed input and final lengths, the driver writes the flushed
  prefix, remaining header and body directly. No final concatenation
  is required. The native host does not run a second Wasm validator,
  so engine-specific validation failures can differ from Node.
* Named output uses an exclusive sibling with suffix `.twtmp` and
  replaces a regular destination only after successful write and
  close. It refuses aliases of the input, symlinks and nonregular
  destinations. The temporary name must fit the filesystem and be
  unused. Interrupted builds can leave it behind. Rename provides
  atomic visibility without a durability guarantee. Stdout supports
  short writes and can be partial on failure.

Compiler diagnostics preserve the status and byte position. Driver
statuses are 64 for usage, 65 for input size, 66 for input I/O, 70
for a trap or workspace error, 71 for allocation and 74 for output.

### Rebuild evidence

On zero-gravitas, the cross-build produced an 81,248-byte ELF. Ubuntu
under WSL executed it with an unusable PATH. All eight frontend units,
eight backend tools, 37 examples and one 10,000-function case matched
the reference bytes with named output and stdout. Four malformed
inputs matched the reference status and byte position. File tests
included a limit that failed a write after 64 bytes and preserved the
old output. Relinking the native-produced frontend and emitter with
the bootstrap linker and GNU tools reproduced every ELF byte.

Fresh process medians from 31 launches after one warmup, using local
temporary files and stdout to /dev/null, were 0.73 ms for points,
0.71 ms for methods, 3.08 ms for lexer.tw and 105 ms for the 334,218-byte
stress case. These include process launch from Python and cached file
reads. The earlier Windows Node measurements used a different launch
environment and included rebuilding the compiler.

## Delivery order

1. **Native compiler host.** Linux source-to-Wasm is available. Move
   compiler relocation and ELF packaging into maintained TurboWAT
   tools. Preserve the portable Wasm artifacts. Add a Windows x64
   adapter using PE, Windows file services and the Windows calling
   convention at OS boundaries. Keep the internal stack ABI private.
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
