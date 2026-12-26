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

## Linux seed recovery

The [recovery host](../../seed/recover.c) is a C99 interpreter for the
compiler's own i32 subset. It resolves imported functions against the
exports of earlier units and binds the two STREAM stubs directly. It
decodes structured branches once, uses a growable value stack and keeps
compiler records, prefix and body outside linear memory. The C call
stack tracks trusted compiler call depth. Each compilation resets the
workspace. The backend leaves share a growable workspace with LINK.
The interpreter contains no TurboWAT parser, native emitter or ELF writer.

The [runbook](../runbooks/SEED.md) documents the trusted inputs.
One route begins with the 6,132-byte frozen module. The other uses
[front.c](../../seed/front.c) and its original limits solely to rebuild
that module from source. Both reproduce the seed, compile a 7,158-byte
bridge, reproduce all sixteen frontend units and run the maintained
backend and linker to emit twc. The old C backend is unused. Only
the bootstrap needs the system C toolchain and runtime. The script
uses shell utilities to prepare directories, set permissions and compare
results. The C interpreter handles trusted compiler modules only.

On zero-gravitas under Ubuntu WSL with GCC 15.2, a source recovery from
the extracted archive took 2.29 s including both native rebuilds.
The interpreter alone took 0.41 s with 2,496 KiB peak RSS in a separate
run. These are single observations. Both routes yielded the same
135,848-byte twc and 184,032-byte TWMAKE. The compiler and the linked
example matched their Node cross-builds. The 340 KiB uncompressed tar
fits the nominal capacity of a 360 KiB disk. This measures project inputs
only. Boot media, host tools, scratch space and built outputs are separate.

## Signature policy

The low 31 bits of word 1232 carry the target's preferred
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

## Compiler diagnostics

LEX keeps the first failure in a parsing region in word 16. A site with more context calls
`issue` with the absolute source position, detail kind and two operands
(words at 1236, 1240, 1244 and 1248). Kind 0 uses the default message
and can supply an explicit byte length at 1244. Kind 2 carries the
expected and actual type IDs, kind 3 the expected field row, and kind 4
the destination type and rejected integer. MODULE resets the detail
before each run and returns the negative status. Word 24 is the
zero-based byte offset of the first error, including at EOF. When a layout
or conversion helper has no cursor, word 1336 identifies the responsible
declaration or expression. Kind 15 carries the requested and available
frame bytes. Other failures can use the parser cursor. Read failures use
the last refill boundary.

PREFIX selects the diagnostic, TYPES formats names and numbers and
resident LEX appends byte chunks. On failure only, the formatter reuses bytes 32 through 767 for the message
suffix. Word 1252 gives its byte length. The formatter walks earlier
source bytes through the existing random-read hook to count lines and
byte columns. It recovers names from source spans and walks array shapes
iteratively. This costs a linear scan on failure and no line table.
A full buffer ends in ` ...`. The input, numeric status and position are
independent of this display space.

The unnamed in-memory compiler retains the compact first error and
numeric status. Named Node inputs and native desktop drivers enable
recovery by setting word 1312 to one. After a valid signature and body
setup, MODULE records the first error in that body and skips to its
matching brace. The scan accounts for nested braces, line comments,
quoted bytes and escapes. The signature stays visible to later callers.
An unterminated body consumes the rest of the source. Invalid declarations,
failed signatures, workspace errors and I/O failures stop recovery.
A failed compilation cannot publish code or interface metadata.

Each saved diagnostic uses five words in the now unused type span column
52. Word 1316 counts those words. PREFIX renders in source order once the
parser releases the name buckets. Words 1320 through 1332 retain the byte
cursor, line, column and previous byte between records. An opted-in host
accepts each preceding record via write(-6, byteCount) from byte 16384.
The final record uses the usual buffer and length at 1260. This keeps
the rendering workspace independent of the number of errors. The return
status and offset identify the first error throughout.

CLI diagnostics go to stderr. The
default format includes the filename, line, column, code and a source
excerpt with carets. Place `--diagnostics=json` before the source or
subcommand for one JSON object per diagnostic. For example, given
`export fn run(n:i32)->i32{return unknown}` in `bad.tw`:

~~~sh
node tw.js --diagnostics=json check bad.tw
./build/twc --diagnostics=json bad.tw
~~~

~~~json
{"code":"TW0003","severity":"error","file":"bad.tw","line":1,"column":34,"offset":33,"length":7,"message":"unknown name unknown"}
~~~

The stable frontend code is `TW` plus the four-digit status. Match on
the code rather than the wording. Lines and byte columns start at one,
byte offsets start at zero, and length is in bytes. CRLF counts once.
The span normally covers a word, one punctuation byte, or zero bytes
at EOF. The parser can select a wider range for an escape, a comparison
operator, or an import name containing punctuation. Negative integer
range errors include the adjacent sign. A missing token still gets a
visible caret. Tabs are copied into the caret prefix. Display
windows keep up to 80 bytes before and 120 bytes from the cursor.
Terminal character widths can differ from byte columns. JSON retains
the full span even when the excerpt or message is shortened. A diagnostic
can include an optional JSON `hint` or a text hint before its excerpt.
For unknown local names of at least three bytes, LEX suggests a spelling
only when a single visible candidate differs by one insertion, deletion,
substitution or adjacent transposition and the spelling fits the detail
buffer. The source span is saved before local slots are reused. Other
hints cover comparisons, immutable bindings, ABI types, frames and slice
lifetimes. Hints never change the source or the status.

The host selects UTF-8 text/JSON (1/2) or UTF-16 text/JSON (3/4) at
1256. Word 1260 holds the rendered byte count at 16384. The formatter
reuses the retired input window. Node attaches the name after parsing
and calls `PREFIX.render` using the saved line, column and message start
at 1268 through 1276. Reads of the source use the original snapshot.

Once the driver recognizes the option, reported failures use one JSON
object per line on stderr. Each has a code, severity and message. Host
errors can omit the file and span. Unresolved imports identify the caller,
provider and symbol. A full link includes the declaration span when
available. When the cache planner rejects a dependency, it rereads
only the failing unit and matches its manifest before using the import
ordinal to locate the declaration. The job can still report the name
and caller file if the unit changed or disappeared. Successful builds
pay no extra read and the cache format is unchanged.
TWMAKE suppresses progress and forwards worker
diagnostics without adding a second error. Successful binary output is
unchanged.

| Driver code | Failure |
| --- | --- |
| TW0064 | Invalid command or arguments |
| TW0065 | Source exceeds the compiler offset range |
| TW0066 | Cannot read input |
| TW0070 | Internal failure or trap |
| TW0071 | Cannot grow compiler storage |
| TW0072 | Build, bundle or link failure |
| TW0073 | Cannot execute native code in memory |
| TW0074 | Output or build I/O failure |

The numeric part of a driver code matches the exit status in JSON mode.
Frontend and signature diagnostics retain their own codes and locations.

## DOS overlay traffic

The sixteen frontend units total 56,559 Wasm bytes. FOLD evaluates
constant arithmetic and selections. INIT reads and emits aggregate
constants and defaults. SLICE handles byte strings, typed slices and `for`
loops. Borrowed inputs and diagnostic changes add 973 Wasm bytes
over 4201d7c. AWC.BIN grows from 81,430 to 82,698 bytes and AWC.EXE
from 3,856 to 3,968 bytes. MODULE starts at offset 76,310.
Redistributing diagnostic code reduces the slot from 16,192 to
15,424 bytes. NUM handles numeric
intrinsics and constant expressions. PREFIX writes the early
sections once. MODULE can now handle common parameter types directly.
TYPES handles layout, symbol declarations and operator reduction. WIDE
emits two-word arithmetic. PCKD emits packed accesses. The name tree
stays resident. STMT manages scope exit. CALL emits calls and numeric
intrinsics. VALUE handles byte views. Measure traffic again when
changing these overlay boundaries. The following measurements predate the split.

| Workload | Loads before | Loads after | Bytes before | Bytes after |
| --- | ---: | ---: | ---: | ---: |
| STREAM.TW | 473 | 243 | 2,973,047 | 1,547,739 |
| One DOS generation | 46,222 | 22,041 | 281,416,818 | 137,629,007 |

These historical counts predate NUM and cover logical overlay reads only.
Each invocation also loads resident code once. The generation includes recompiling PREFIX in the
new kit. The slot and loader together cost 192 additional RAM bytes,
leaving 144 bytes of process headroom. See the [disk benchmark](../runbooks/86BOX.md#hard-disk-timing)
for elapsed guest time.

### Rebalancing the thirteen frontend units

Keep the same source kit for both compilers. With a DOS kit built at
`f6897f0` as input, the command below compiles all thirteen frontend
sources under the current DOS compiler and checks each Wasm file
against the kit. The totals exclude the initial resident read.

```sh
uv run --locked python tools/bench_hosts.py --frontend build/baseline-kit
```

| Measurement | Before | After |
| --- | ---: | ---: |
| Resident code | 9,784 | 8,678 |
| Largest overlay (EXPR) | 6,792 | 6,309 |
| Rounded code slot | 16,576 | 14,992 |
| Loaded host including gates | 3,680 | 3,264 |
| AWC process bytes | 23,168 | 21,168 |
| Overlay loads | 73,127 | 58,665 |
| Overlay bytes read | 402,030,966 | 319,578,594 |

The parser skips a trip to the reducer when there is no pending
operator. Infix parsing, reduction and pushing the next operator now
take one visit to TYPES. Scalar capture lives alongside SHAPE's area
writer. Moving symbol checks beside type resolution also avoids a
round trip between STMT and TYPES for each declaration.

All thirteen inputs read fewer bytes. Small programs vary. The four
samples below include the resident read and use the ordinary
`tools/bench_hosts.py` run. Revisit the cost of record lookup on scene
before moving more name operations out of resident code.

| Sample | Loads before | Loads after | Bytes before | Bytes after |
| --- | ---: | ---: | ---: | ---: |
| points | 233 | 229 | 1,184,535 | 1,210,810 |
| named | 235 | 215 | 1,176,526 | 1,135,117 |
| methods | 415 | 397 | 1,995,629 | 2,040,562 |
| abi/scene | 291 | 325 | 1,398,826 | 1,670,116 |

## Foundation measurements

Before the overlay changes the eight frontend modules totaled 31,002 Wasm bytes. The DOS 2
process used 23,168 bytes including PSP and stack, leaving 336 bytes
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

After repartitioning, the same four inputs used 81, 45, 119 and 99
overlay loads respectively. Code reads including resident code fell
to 495,377, 296,684, 707,847 and 612,281 bytes. The stack, scratch
peaks and seek counts above stayed unchanged. All outputs matched Node.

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

The near emitter shares a zero-test helper and folds subtraction from
zero for constants 1 through 4 into small negative constant helpers.
Expression loops preserve suspended operands so a division can appear
inside another expression or loop condition.

The current compiler process uses 23,200 of 23,504 bytes on the 48 KiB
recovery profile. Its 16,288-byte code slot holds 8,940 resident bytes
plus the largest overlay (EXPR, 7,348 bytes), rounded to a paragraph.
The rest is a 256-byte PSP, 4,000-byte loader, 1,632 data bytes and
1,024 stack bytes. This leaves 304 bytes outside the reserved process.
Keep stack margin. These samples do not establish worst-case stack use.
Read counts include the initial resident load. They measure logical I/O,
not physical floppy revolutions or elapsed time.

## What still depends on the host

Dependencies belong to individual build paths. A native target format
alone says nothing about what built it.

| Path | Required machinery and remaining gaps |
| --- | --- |
| Installed Linux and Windows x64 | Native tools compile source, track typed interfaces and link multi-unit programs. APP64 prunes native objects. No Node, Python or external assembler is needed for ordinary compilation. Native kit rebuilds use the installed tools and unit manifests. |
| Cold Linux recovery | [Both routes](../runbooks/SEED.md) require C99 and its system toolchain for `seed/recover.c`. Starting from source also uses `seed/front.c`. The resulting compiler and TWMAKE reproduce without C. Python packages and tests the archive. |
| Cross-build and Wasm execution | Node runs the seed and compiler modules, hosts I/O and supplies a Wasm engine. [interface.js](../../compiler/interface.js) and [link.js](../../compiler/link.js) handle JSON interfaces and execution. [prune.js](../../compiler/prune.js) rewrites closed Wasm binaries. Native object pruning does not produce these reduced Wasm files. |
| Typed DOS streams | Node validates the graph, orders units, plans call records, [estimates backing](../../compiler/footprint.js) and supplies the WATIO size. NEAR emits native bodies, APP86 emits gates and STREAMS86 packages MZ. Only this cross-build currently produces the compact linked DOS workspace. |
| Offline DOS | AWC and AWS compile and package one trusted stream unit without Node. Do not infer multi-unit support from that test. The standard kit is staged by the cross-builder. Disk-based recovery has its own [milestones](../../ROADMAP.md#build-and-recovery-milestones). |
| References and measurements | Python, Unicorn, GNU binutils, browser engines and PC emulators serve specific tests. Shell and PowerShell scripts join intact files and coordinate rebuilds. A benchmark harness is separate from the measured process. |

### Named build settings

The cross-host compiler API accepts `{constants:{BufferBytes:512}}`.
[INIT](../../compiler/frontend/initializers.tw) checks each module
constant's original initializer, binds an exact i32 match, and makes the
value available to later declarations and defaults. Missing declarations
fail before function parsing. Other types fail with diagnostic 24.
The [tests](../../tests/initializers.test.js) compare against an explicit
source value and preserve the original error offset. There is no installed
driver flag yet. Keep the option out of cached builds until it is included
in the cache key.

Bit 31 of workspace word 1232 indicates pending settings. The low 31
bits retain the signature hint. Before locals are allocated, record column
zero holds the count followed by entries of name length, i32 value and
one word per identifier byte, ending in a zero length. INIT clears the
flag on the last match. A host without settings uses the existing ABI.
The table costs one record per word and is scanned per declaration until
all settings match. No additional resident table or source rewrite is needed.

### Native comparison baseline

Using the [three-phase test](../DEVELOPMENT.md#independent-checks) and
`tools/bench_compiler64.py` under Ubuntu WSL on zero-gravitas, Linux x64
reproduced 93 Wasm modules and eight diagnostics. The native compiler
was 205,945 bytes and TWMAKE was 280,190 bytes. Median native rebuild
times were 73.435 ms and 88.700 ms respectively. The linker reported
520 KiB resident high water at the blocked output sample. This sample
excludes the Python harness and does not bound other workloads. The
benchmark reads the same `tools/twc.units` manifest as the rebuild.
Report a new sample with its environment when comparing changes.

The ordinary native emitters and the [DOS](../../compiler/backend/pack86.tw)
and [Linux](../../compiler/backend/pack64.tw) filter packagers already
produce machine code in TurboWAT. Reuse them. There is no need to build a
general assembler to replace a few families of gates. Copying preassembled
blobs into a release would still leave their reconstruction unresolved.

## DOS overlay cross-build

`node tw.js dos` runs NEAR in the raw link mode. Node collects its
numeric events and passes LOADER86 a little-endian header containing
the tool selector (67 for AWC or 69 for TWE), raw byte length, unit
count and call table length in words. Unit starts, the call table and raw code follow.
All fields except the code bytes are 32-bit words. TWE has no map.
The result gives the code reservation and EXE length in two words,
then the complete EXE and BIN files. Use trusted compiler output.

The first two units stay resident. AWC reserves the resident size plus
the largest overlay, rounded to a paragraph. The cross-builder grows its
output buffer on demand. NEAR records export arity separately from file
position and keeps full helper offsets on every host.

For images through 65,535 bytes each directory entry holds a word
offset and word length. The call table lists sites in increasing order.
LOADER86 derives the low target word by adding the site, instruction
length and relative displacement modulo 65,536.

Larger AWC images append the high offset word to each directory entry.
The loader seeks with CX:DX and still reads a single overlay into its
16-bit code slot. In the call table, a negative dword immediately before
a site gives the negated high word of that target. Omit it for targets
below 65,536. The final dword is the unsigned high word for the implicit
entry call at offset 2, including zero. This keeps ordinary calls compact.
Helper sharing compares the complete target offset. Same-partition
calls stay relative. Calls back into resident code get a displacement
adjustment. Dense helpers that return through SI are copied once per
target. A gate for a normal call loads the callee and restores the
caller before returning to the instruction following that call.

Each overlay has one selection stub with two entry points. Carry set
means enter a function. Carry clear means resume the caller. MOV and JMP
preserve carry until the loader tests it. Both paths pop the gate return
IP into DI, pointing to a destination word in resident code. Entry also
replaces the original near return IP with the address just past that word.
The callee returns there after popping its arguments. The second half
of the gate selects the caller's overlay and resumes at the inline
destination. The loader preserves DX:AX through the transfer and jumps
through CS:[DI]. Calls from resident code can resume with a direct jump.

An overlay-to-overlay gate takes ten bytes instead of thirteen. The
extra four bytes per selection stub are shared across call sites.

The first pass measures code and assigns labels. The second writes
the loader, fixes displacements and installs the hook offsets. The
DOS 2 process budget includes the PSP, loaded host, code reservation,
data and stack. AWC consumes 21,168 bytes and TWE 22,464 bytes.
The DOS 2 emulator also compiles NEAR, LOADER86 and DISK86 to the
same Wasm modules as Node and native Linux. The [reference build](../../tests/dos_gnu.py)
checks all four compact files against an independent assembly implementation.
The [extended image test](../../tests/test_disk86.py) adds extra units
before MODULE. AWP and AWB reproduce the cross-built files from that
plan, then the 8086 loads MODULE above 64 KiB and recompiles STREAM.
AWL regenerates the same extended plan under DOS 2. The separate
[floppy rehearsal](../DEVELOPMENT.md#dos-recovery-rehearsal) uses five
extra source units. The earlier rehearsal used a 96,118-byte compiler with MODULE at
89,730 and a 15,424-byte code slot.

TWE opens a trusted image from its working directory or from the path
in the DOS command tail. It uses the PSP in place before switching DS
to the loader segment. The optional path adds 32 bytes to TWE.EXE
after alignment. AWB carries the loader generator.
Check all three packaging commands when changing that generator.
The floppy batch starts with the matching AWC overlay on drive B.
When the complete source disk fits by placing AWC.EXE on B as well,
the builder checks both seed files fit together and stages the launcher
as TWSEED.LDR. This adds four clusters on B during compilation. The
batch frees both inputs before running AWL. Multi-volume builds keep
the launcher with the sources. Timed builds keep the emitter image on
A and stage early source files on B, releasing them before linking. Compare
timings only after accounting for the different drive accesses.

The [volume planner](../../tools/dos-volumes.mjs) counts the generated
batch, DOS files, tools and complete sources against the 354 data
clusters and 112 root entries including the label. It prefers to split
at the frontend boundary. Only the final volume needs the linker inputs
and packaging tools. Each earlier batch closes its outputs and renames
AWC.BIN on B to an eight-hex-digit name with extension OVL. The name
depends on the kit contents and next volume index. The next batch
checks that name before writing and restores AWC.BIN. This guards
against accidental swaps without allocating another cluster. It provides
no authentication. Each source must fit alongside DOS and AWC on A.
B must hold the live inputs, scratch and outputs at every stage.

### Separating the link plan

The optional `--work` layout uses one extra writable disk and the same
two drives. After the last source batch, swap PLAN into A. Leave B
mounted. DOS runs AWL from B with its unit list on A. The linker still
opens Wasm units and creates scratch on B. DOS redirects its output
to A:C.PLN. AWP and AWB read that same file through redirected stdin
and write the two compiler files to B. This placement requires no new
8086 code, memory or file format. The plan stays on A for comparison.

The [file shim](../../tests/native/realmode.py) counts 1 KiB clusters
after each write, using the highest output offset reached so far.
It rounds each live scratch file separately, accounts for truncation
and release, and charges one cluster for the private directory. The
[rebuild test](../../tests/dos_rebuild.py) adds all files carried over
from earlier commands. While AWL runs it records both the peak of
scratch plus output and the peak of scratch alone. This avoids adding
two peaks that occurred at different times. Later commands simply
exclude the resident C.PLN from B for the split measurement.

With borrowed parameters, AWL needs 227 KiB for the simultaneous plan and scratch
peak. The 16 compiled frontend units use 62 KiB, AWL.EXE uses 20 KiB
and the remaining three backend modules occupy 26 KiB. That totals
335 KiB before probes. Adding five stress units raises this to 388 KiB
(270 + 72 + 20 + 26). Use the separate plan disk for both stress kits.

Peak B usage at e04d7be in KiB, excluding the optional memory and timing probes.
The last row gives the combined demand from the trace, beyond the 354
available clusters. Both generations reached the same peaks.

| Extra frontend units | Plan KiB | B with plan | B without plan | Peak stage without plan |
|---:|---:|---:|---:|---|
| 0 | 114 | 278 | 215 | Emit DISK.BIN |
| 5 | 145 | 327 | 230 | Link C.PLN |
| 10 | 175 | 380 | 256 | Link C.PLN |

At that revision the ten-unit stress kit produced a 92,011-byte compiler. Its 178,743-byte
plan occupies 175 clusters. In the probed rehearsal the source disk uses
324 clusters and PLAN starts at 83, leaving 96 free after linking.
Each file must still fit on one volume. A larger plan or an oversized
compiler overlay would require further changes.

### Disk-backed DOS tools

[DISK86](../../compiler/backend/disk86.tw) wraps the -Oz near linker
or loader generator with an 8086 DOS adapter. The first two functions
in each raw image are replaceable hooks. Their internal arithmetic
helper remains in place. All adapters use a 1,024-byte stack.
AWL ends its data segment at the end of the call buffer (1,840 bytes).
AWS omits that buffer and reserves 1,600 bytes including paragraph
padding. The other adapters use 2,048 bytes. The [DOS commands](../DEVELOPMENT.md#disk-backed-dos-tools)
use the same plan format as the resident build.

| Command | Input | Output | Process bytes including PSP |
| --- | --- | --- | ---: |
| AWL | unit list and Wasm units | 147,538-byte plan | 23,472 |
| AWP | plan | AWC.EXE | 23,136 |
| AWB | plan | AWC.BIN | 23,216 |
| AWE | TWE.BIN | TWE.EXE | 23,104 |
| AWX | selector and native code | one of the five recovery adapters | 22,912 |
| AWS | one unit name and its Wasm | TWBox MZ | 23,856 |

NEAR now handles nonzero branch depths for loop exits and continues,
using the same threaded exit patch as STREAM. AWL leaves 32 bytes in the
23,504-byte DOS 2 block in the 48 KiB recovery profile.

AWS is a separate application tool. It exceeds that block by 352 bytes.
DISK86 selector S combines NEAR and the [stream template](../../compiler/backend/streams86.tw).
The template contains the adapter, eight service records and a length.
Each record carries a name length, eight name bytes and a 16-bit target
relative to the guest. The DOS host binds each import during the NEAR
header pass. It then writes the MZ header, adapter, patched code and
paragraph padding. The two scratch files peaked at 24 KiB together
for TWBox with 1 KiB clusters. Including output, peak disk use was 45 KiB.
AWS checks physical Wasm arity. Unlike TWMAKE it has no TWI metadata.

AWL creates its own TW18 directory. It needs two temporary files,
TW10.$$$ for code and TW11.$$$ for records. A third scratch file
exhausted the stock DOS 2 file table when opening the next unit.
The linker releases only files it created and refuses an existing
directory. Each record has eight dwords, including one unit start.

AWL counts lines in seekable stdin to reserve 16 bytes plus four bytes
per unit at the start of stdout. It rewinds stdin for NEAR to validate
the list and stream the actual units. Call records go directly to
stdout beyond the reserved prefix. Separate 256-byte buffers hold code
and calls. Earlier code patches use a full CX:DX seek. The final pass
writes the header and unit starts into the prefix, removes the records
file, then appends code in 1 KiB blocks using the inactive helper table
as workspace. No temporary file needs a fixed boundary between regions.

The regular build produces 46,644 bytes of records, 65,171 bytes of code
and a 116,167-byte plan. Peak scratch plus plan is 181,338 logical bytes.
With 1 KiB clusters and the private directory the peak is 179 KiB,
excluding input units and other files already on the disk.

LOADER86 uses a cached prefix and separate 256-byte windows for map
entries and code. AWP streams the measured MZ header and body. AWB
copies the raw image in 512-byte blocks, then seeks back to patch calls.
AWE needs only the emitter file length. [Unicorn tests](../../tests/test_disk86.py)
compare all four outputs byte for byte, including TWE compiling itself.
TWE emits raw NEAR, LOADER86 and DISK86. AWX reads its selector from
the DOS command tail, measures stdin and supplies the first 70 bytes
to DISK86. Both hook jumps fit there. For X the embedded generator
requires neither jump. DISK86 emits the MZ header, adapter and patched
prefix. AWX copies the remaining bytes in 1 KiB chunks and pads the
last paragraph. Only the resident path keeps the whole image in memory.

The [two-generation check](../../tests/dos_rebuild.py) starts with
AWC, TWE, their BIN files and AWX. Each generation compiles sixteen
frontend units and four backends, builds the other adapters, links the
compiler and recreates TWE and AWX. The file shim counts allocations
in 1 KiB clusters and charges a cluster for the scratch directory.
The separate [boot test](../DEVELOPMENT.md#dos-recovery-rehearsal)
runs the DOS kernel and command processor. DOSBox-X reports 48 KiB
through the BIOS and DOS reports a 23,504-byte free block. Maximum
cycles and unrestricted floppy throughput make this a correctness
check. Use the IBM PC profile for timing.

## Linux x86-64 compiler

The [Linux driver emitter](../../compiler/backend/driver64.tw) and
[bootstrap driver](../../tools/compiler64.js) produce a static ELF
named twc. There is no interpreter, dynamic loader or libc dependency.
The executable accepts a local source path and writes Wasm to stdout
or to a named destination. See [build and verification](../DEVELOPMENT.md#standalone-linux-compiler).

### Trusted inputs and shared memory

The initial cross-build uses Node to run the Wasm seed and bridge.
Node instantiates EMIT, HOST and [LINK](../../compiler/backend/link64.tw)
over one memory. HOST measures the driver and records label offsets,
then emits instructions and resolves branches into the reserved extent.
The [assembly reference](../../runtime/compiler64.s) checks every byte
before the two entry jumps are patched. LINK owns
object generation, symbol resolution, relocation and ELF packaging.

An installed compiler and [shell script](../../tools/rebuild-linux.sh)
can then rebuild all sixteen frontend units, EMIT, HOST and LINK from source.
The parent generates the child's startup code and links the newly compiled
HOST into the child. A driver source change therefore affects startup
in the grandchild. The test changes the spelling of the JSON flag to verify this. This is a self-rebuild from a trusted native
compiler. The [seed recovery](#linux-seed-recovery) test also starts without an installed kit.

### Compiler link contract

The private bundle is a sequence of uppercase unit names followed by
LF and a TurboWAT Wasm module ending at section 10. A final END line
commits the stream. The producer emits it only after all compilations
succeed. This protocol is for trusted compiler builds. It assumes
the compiler's i32-only signatures and section layout. It offers
neither general Wasm validation nor application isolation.

LINK emits one object at a time into a growing workspace. It keeps
the name and section spans, function arities, offsets and native code
until it can resolve all forward and backward imports. It checks
provider names, physical arities, workspace classes and jump slots
before compacting the objects. STREAM's first two functions remain
the refill and write stubs. Their native entries jump to driver hooks.
The public application linker retains its independent memory and
area32 transfer rules.

The first 232 bytes contain the ELF header and three program headers.
Zeroed driver data starts at 0x300000, read-only executable code at
0x400000, and the stack is non-executable. The driver at file offset
232 begins with four five-byte jumps for MODULE.run, LINK.run, refill
and write, followed by the data size. Linux enters at offset 256.
The entry jumps over service slots at 258 and 263. The trusted kit
linker binds HASH.read for file snapshots and JOBS.host for process
and file services in TWMAKE. Application modules have neither hook. Rebuild the native
compiler before building TWMAKE when upgrading from an earlier driver.

The frontend uses fixed two-page memory. In link mode only, Linux
reserves a separate 4 GiB virtual wasm32 range plus a guard word page
for the growable emitter and linker. Anonymous pages are demand-backed.
LINK uses bytes above the emitter's scratch area through 1199.
HOST uses scratch from 1200 for the cursor, status and labels.
The bundle starts at 4096. Signed byte
offsets limit the combined input, objects, tables and scratch to less
than 2 GiB. The resident source snapshot consumes additional storage.
A virtual address-space limit can prevent this reservation.

### Compilation services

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
for a trap or workspace error, 71 for allocation, 72 for a rejected compiler bundle and 74 for output.

### Rebuild evidence

On zero-gravitas the cross-build produced a 136,138-byte static ELF.
Ubuntu under WSL ran the compiler with an unusable PATH. Two successive
native rebuilds were byte-identical. Reversing all twelve units changed the
layout. That executable rebuilt the original bytes in canonical order.
Ten failed bundle tests preserved the previous output. A separate
cross-host relink checked the native-produced Wasm against the tracked
checkpoints and produced the same ELF.

All nine frontend units, thirteen backend tools, 37 examples and one
10,000-function case matched Node with both named output and stdout.
Four errors matched by status and byte position. An output limit
of 64 bytes failed during writing and preserved the previous file.

The [Linux benchmark](../../tools/bench_compiler64.py) measured 31 launches after one warmup
on the Linux temporary filesystem. Cached inputs and an unusable
PATH gave medians of 0.64 ms
for points, 0.73 ms for methods, 3.10 ms for lexer.tw and 107 ms for
the 334,218-byte stress case. These used stdout to /dev/null. The full
shell rebuild, including the named executable write, took 46.9 ms.

With the 48,939-byte bundle, the link process alone reported a
392 KiB resident high-water mark including 256 KiB anonymous while
blocked writing the final ELF. Its virtual size was 4,194,796 KiB.
The shell and producing compiler processes are outside this sample.
Windows Node measurements above used a different launch environment.

## Windows x64 compiler

The [Windows driver emitter](../../compiler/backend/win64.tw) serves as
HOST in the same graph as the Linux compiler. The [Node cross-build](../../tools/compiler64.js)
runs EMIT, LINK and HOST as Wasm. An installed compiler runs their native
code. Both paths generate the driver from source. The retired C and
LLVM reference adapter remains in commit b4d4aea.

The first pass measures the driver and records label positions. The
second writes the entry jumps, STREAM services and private x64 code.
The TW64 tag in the driver data word selects Windows object emission
for growable units. After relocation LINK calls HOST with the negative
image size to move the graph, write PE32+ headers, import tables and
padding, and select the Windows entry point. The image uses relative
code, read-only import data and no C runtime. It imports KERNEL32.dll
and SHELL32.dll.

R13 points to the import address table, R14 to a zeroed state block
and R15 to the linker memory commit service. RSI holds the current
linear memory and R11 the trap stack. Callbacks align the Windows
stack and provide home space. STREAM uses the Linux selectors for
source rereads, sparse scratch columns and output spools. File identity
checks cover hard links. The compiler keeps its source open until
publication finishes.

The frontend still has two pages. Linking reserves a separate signed
offset range plus a page for the growth word. VirtualAlloc commits
the input region first. The WIN object mode calls R15 after growth,
preserving the live page count in R10 and the result on the stack.
The host exits with status 71 if Windows cannot commit the requested
memory. Ordinary application and Linux objects retain the OBJ mode.

The [native test](../../tests/test_compiler64.py) checks named output,
binary stdout, invalid inputs and two byte-identical PE generations
with an empty PATH. A separate source mutation changes the JSON option in the driver
emitter. The grandchild must recognize the edited spelling.
Windows-produced Wasm also reproduces the Linux compiler with the
reference linker. See the [rebuild commands](../DEVELOPMENT.md#standalone-windows-compiler).

## Native Windows driver

The [TW manifest](../../tools/tw.units) replaces the recovery compiler's
entry pair with a [single-source frontend](../../compiler/make/single.tw)
and [application pipeline](../../compiler/make/program.tw). A TW line
before the first unit tells the Windows driver emitter to generate
the command parser and application path. LINK checks that this variant
binds the PACK and WIN leaves and preserves the boundary between fixed and growable
units. The driver builds from source using the same compiler linker
as the recovery tool.

The frontend keeps the Wasm bytes unchanged and records the exported
entry index separately. For native output the driver joins the prefix,
tail and body in the linker workspace. EMIT produces an object and
APP64 links an import-free one-unit graph. Build passes the graph to PACK for PE32+
output. Run uses a separate zeroed data allocation, copies the graph
to writable pages, switches them to execute/read, flushes the instruction
cache and calls the same root gate. It never requests writable executable
pages. Native execution is for trusted programs only.

For `build` the frontend appends a private table and count to the spool.
The emitter sees only the original Wasm extent. A nonempty table selects
WIN's stream path. Each 16-byte record carries an eight-byte zero-padded
service name, its length and its i32 parameter count. Windows TWMAKE
constructs the same records from the checked interface in the edge slots
of a single-unit graph. Graph format 2 selects the stream adapter on
both hosts. Linux APP64 emits a syscall adapter and uses its regular ELF
writer with two fixed pages. The temporary labels occupy the future ELF
header until the import jumps and entry call are resolved.
Both paths require the platform namespace, area32 with i32 parameters
and result, a 64 KiB frame page, a fixed raw page and a direct i32 entry.

WIN mode -2 receives table, output, capacity, count, entry offset, object
and object size in words 0 through 24. It measures the adapter, resolves
the guest entry and IAT calls, patches the import jumps in declaration
order and wraps the result as PE32+. Mode -1 wraps preassembled code
for the independent reference build.

### Linked stream applications

The [graph example](../DEVELOPMENT.md#linking-platform-services) uses
the same gates as numeric programs. TWMAKE resolves named providers
before testing for built-ins. A service edge carries a negative name
length in the third word, where ordinary edges have a nonnegative
byte count. Format 3 selects a linked stream executable. The one-unit
format 2 stays unchanged. Cached plans resolve services again at link
time and the executable digest covers the adapter.

Linux APP64 emits the syscall adapter first and patches each service
jump directly to its label. The graph selects the active memory in RSI,
keeps its allocation base in R9 and uses R15 as the argument cursor.
Windows uses format 4 internally for raw graph code. WIN mode -3 adds
the PE adapter and rebases the remaining jumps. The UTF-16 scratch and
64 bytes of process state precede all unit reservations. During each
Windows service, R15 saves the current unit and RSI holds the process
base across system calls. Restoring both the unit and R9 allows nested
calls and subsequent switches. The file token and argument cursor
belong to the process.

The typed DOS cross-linker uses the same service dictionary as AWS.
STREAMS86 clears one or two fixed pages per unit and initializes the
provider segment pairs in SS. The low byte of parameter 12 counts units.
Bits 8 through 22 select one-page units. The high byte lists omitted
services in APP64 label order. The zero parameter preserves the full
offline adapter. NEAR uses separate access helpers for each page count.
A one-page access must have a zero high word and a four-byte access
must start at or below 65532. APP86 includes the startup prefix in absolute CS
addresses for gate metadata and callee entries. Relative calls retain
their offsets. A service runs with the importing unit's DS and ES.
The shared PSP cursor and argument staging buffer live in CS.

## Native TWMAKE on Windows x64

The [Windows manifest](../../tools/twmake-windows.units) selects a
trusted `MK` bundle. The compiler linker patches HASH.read and
JOBS.host to two extra driver entries. The driver converts Windows
arguments to UTF-8, supplies the executable path for the tool digest
and converts file paths back to UTF-16. The [coordinator](../../compiler/make/winjobs.tw)
uses the same planner, source contracts, object format and digest checks
as Linux. Use separate caches for each tool and project.

The coordinator starts one job at a time in its own process address
space. A frontend job gets two fresh pages and a private heap for
scratch and output. A linker job gets an independent growable virtual
reservation. The coordinator can reuse the input space when collecting
the result. Collection destroys the heap or releases the reservation.
This avoids a process launch per file while preserving fresh worker
state. The coordinator and the active worker can both hold copies of
a job's data. These are modern host memory costs.

The [PE adapter](../../compiler/make/winpack.tw) asks APP for raw
code and derives the reservation size from the last unit's base and
maximum pages. PACK writes a separate PE image before the adapter
compacts it. The [native tests](../../tests/test_compiler64.py) compare
the result with the Node link path and repeat the Linux application
cache scenarios with an empty PATH. The private stdin commands remain
Linux-specific.

### Native Windows kit rebuilds

For [kit builds](../DEVELOPMENT.md#rebuild-the-windows-kit) the driver
has two more entry slots at offsets 39 and 44 from the start of code.
Worker mode -1 calls FRONT directly for plain Wasm. Mode 0 still calls
MODULE to append the private application interface. Mode 1 calls KIT
with the completed bundle. Other positive modes go to the application
linker and planner. The coordinator assembles the bundle in memory and
publishes only the final executable.

KIT is the same compiler linker used by `twc.exe`. Its HOST import
binds to WIN, the Windows driver emitter. The application linker keeps
its HOST binding to the APP and PACK adapter. Both linkers reuse EMIT.
No installed compiler executable or intermediate Wasm files are needed.
As with other self-rebuilds, the installed builder emits the current
generation's driver. Rebuild again to exercise changes to that emitter.

## Native TWMAKE on Linux x86-64

Given an installed `twc`, a shell and this checkout, build TWMAKE and
compile two sources into a standalone executable. These commands run
from the repository root with an existing writable build directory.

~~~sh
PATH=/nonexistent /bin/sh tools/rebuild-linux.sh ./build/twc ./build/twmake --twmake
PATH=/nonexistent ./build/twmake --make ./build/parts \
    PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
./build/parts 40
~~~

The result prints 42. After installation, the application build needs
only the TWMAKE executable and local sources on a suitable Linux host.
[twmake.sh](../../tools/twmake.sh) retains the old argument order. Supply one `NAME=path` per source. Quote the argument
if it contains spaces. The first equals sign separates the logical name
from the path. Names follow the printable import grammar except for this
separator. Use unique names. Imports can refer to later units. The last
unit supplies the direct `run(i32) -> i32` entry. Keep the output separate
from the tool and sources. Use a path such as `./--link` for a file
whose name collides with the internal link switch.

### What the native kit builds

The [rebuild script](../../tools/rebuild-linux.sh) and native driver
share the [twc](../../tools/twc.units) and [twmake](../../tools/twmake.units)
manifests. Each line is an uppercase unit name, `=` and a source path
relative to the working directory. From the checkout root, a trusted
installed pair can rebuild both tools directly.

~~~sh
./build/twmake --make --kit ./build/twc ./build/new-twc tools/twc.units
./build/twmake --make --kit ./build/twc ./build/new-twmake tools/twmake.units
~~~

The [job coordinator](../../compiler/make/jobs.tw) receives NUL-separated
arguments in the growable workspace. It forks one child per job, redirects
file descriptors and calls execve with explicit arguments and an empty
environment. Application builds use /proc/self/exe. Kit builds execute
the supplied compiler path. Use a Linux host with procfs, memfd_create
and standard descriptors open. Anonymous files hold the complete clean
bundle or planner exchanges until consumed. Their storage counts toward
host memory pressure. They close on exec except for redirected descriptors.
A failed child stops the build before a partial bundle can reach the linker.
Publication uses the driver's existing temporary file and atomic rename.

For TWMAKE, the ordinary frontend becomes FRONT. [MODULE](../../compiler/make/unit.tw) calls it and
appends the binary interface to the body spool using the final body
length at byte 844. Normal `twc` output is still plain Wasm. The link
workspace holds JOBS, HASH, [LINK](../../compiler/make/link.tw), EMIT and the
[application packager](../../compiler/backend/app64.tw) in the HOST
slot. LINK resolves the graph and constructs APP64's plan. Both build
paths use the same code generator, calling adapters and ELF writer.

For a clean build, JOBS writes a name and LF, a NUL-terminated source
path, fresh Wasm and a private TWI4 trailer. A blank line commits the graph after every
compile succeeds. LINK consumes through the code section of each Wasm
and then its trailer. It rejects missing terminators, trailing data,
duplicate units, unresolved imports and mismatched calls. Named output
uses the same temporary file and rename as the compiler.

A unit calling a built-in `platform` service on either x64 host needs
`memory 2 2` and 65,536 bytes of frame space (`frames area32 auto`).
Other units in the same program can grow independently. An incompatible
layout produces `TW0072` at the importing declaration with the logical
unit, service and required layout. Before pruning, LINK checks service
names and arities with APP64's own service table. Unknown names and
invalid signatures produce the same located text or JSON diagnostic,
including on portable Wasm builds. For a recognized name the message
gives the expected area32 signature. An explicit provider named `platform`
continues to take precedence over built-in services.

### Cross-unit type diagnostics

When a resolved export disagrees with the caller, native TWMAKE prints
the importing unit, the provider and export, and the first difference.
For example, a signedness change inside an array of records produces

~~~text
MAIN -> DATA.pick argument 2 box.items[].value: expected i64, got u64
~~~

The expected type comes from the import. The actual type comes from the
export. Positions start at one. Argument names are the caller's local
labels. A result path such as `result 2.items[].value` identifies a
component of a multiple return. The linker also distinguishes convention,
parameter count, result count, record name, field count, field name and
array length differences.

TWMAKE underlines the declared parameter or result type on both sides.
For convention or arity errors it marks the function names. Nested
differences appear in the message path. Use
`twmake --diagnostics=json --make OUT DATA=data.tw MAIN=main.tw`
to receive code `TW0072` with the import location at the top level
and the export in `related[0]`. Both use the frontend coordinate system.
The source paths come from the current build plan. The declaration text
comes from the compiled interface, including on cache hits.

LINK compares canonical descriptors on both clean and cached builds.
It follows a single differing path iteratively and skips equal subtrees.
Only a failed comparison builds text in the growable workspace. Internal
status -64 gives the driver its offset and length in words at byte offsets
4 and 8. The driver writes the message to stderr and exits with status 72,
preserving the previous executable. Other bundle errors keep their
existing failure paths.

### Incremental Linux builds

Pass an existing private directory to TWMAKE. Run the second command
twice to see the difference.

~~~sh
mkdir -p build/parts-cache
PATH=/nonexistent ./build/twmake --make --cache build/parts-cache \
    ./build/parts PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
~~~

Use one writer per directory and keep sources stable during a build.
Keep the cache separate from source files, tools and output. Cache slots
follow plan order. Reordering units can cause misses. To recover from a
failed write or interrupted build, use a fresh directory or omit
`--cache`. A clean build never reads the cache.

1. For each slot, check a SHA-256 key covering the executable, logical
   unit name, source bytes, combined Wasm and TWI4 object (`.two`) and
   detached text manifest (`.twi`). Recompile missing or damaged entries.
   The Linux driver publishes individual files with temporary siblings.
2. With every provider available, compare the ordered fingerprints of
   the caller's imported exports. This works across forward references
   and callbacks. Each export key includes the calling form, byte widths,
   ordered types, parameter names and constant defaults. Child digests
   replace local type IDs, so a private function or a new unrelated type
   need not invalidate other units. A body-only edit recompiles its own
   unit. A changed public declaration also recompiles its direct callers.
   Explicit import declarations still supply the actual call-site defaults.
3. Check a separate native key covering the tool, the manifest's Wasm
   digest and the complete relocatable object (`.twn`). Run `--emit` only
   for misses. A default-only edit can preserve every native object.
   Damage to machine code alone requires no frontend compilation.
4. Compare the ordered frontend and native keys and the existing
   executable's digest with `image.key`. A hit skips linking. On a miss,
   recheck interface compatibility, lay out the graph, generate gates
   and relocate calls into a new executable. Publish only on success.

The [native planner](../../compiler/make/link.tw) matches imports to
exports, checks keys and decides which jobs to run. JOBS supplies
paths, executes the jobs and publishes keys and output. An unchanged
build needs one `--plan` invocation. When work is needed, the planner
first requests missing frontends, then affected callers and machine
code, then returns the link decision. A phase with no work is skipped.

The private plan starts with ASCII phase and executable-status digits.
NUL-terminated fields name the tool, output and image key. Each unit
supplies its logical name, previous receipt, source, .two, .twi, .twn
and .key paths. An empty name ends the stream. Receipts carry an action
and the three SHA-256 fingerprints for source, frontend and native code.
They live for one build. The planner reuses unchanged rows and checks
the source digest again for rebuilt slots. It retains manifests and key
records while reusing space for larger snapshots. Each dependency key
is the SHA-256 of the ordered imported export fingerprints. Keep these private formats local to one version of TWMAKE.

Cached link input starts with byte 1. Each name and LF is followed by
NUL-terminated paths to the .two and .twn files. TWN3 contains four
magic bytes, object length, function count, minimum and maximum pages,
32 bytes of Wasm SHA-256, a GCO object and one arity/offset pair per
function. Integers are little-endian 32-bit words. The linker checks
the Wasm digest, table bounds and entry offsets before using the code.
It never patches cached files in place.

GCO starts with the ordinary relocatable x64 code. The emitter records
direct calls from the far end of its output buffer as it emits code.
After the code come descending pairs of call opcode offset and target
function index, then a 20-byte row per function plus a sentinel, followed
by function count and code length. Each row starts with the original
offset, a memory-use flag and three scratch words. The sentinel offset is the code length.

For multi-unit numeric and stream links, APP64 plan format 5 checks the rows, call
sites and declared services before tracing from the entry point. A row
holds the cursor into the calls, its unit, a worklist link and its new
offset. Marking a row at enqueue time handles cycles without recursion.
The pass emits a compact plan in original order, relocating retained
calls and edges. The driver restores the numeric or stream format.
A frameless unit can drop its page reservation if no live body accesses
memory or queries or grows its size. The growth header remains. APP64
writes a mask of reachable services at byte 48 for the graph adapters.
Bits in ascending order represent more, close, open, readFile, read,
write, error, arg, create, putFile and fs. Both the Linux and Windows code writers consult it. Branches within a function remain unchanged.
This depends on the current direct-call subset. Indirect calls would
require additional roots. The pass reuses dead input space where
possible and otherwise reserves a second plan-sized buffer.

The text manifest uses double quotes as separators. W and T identify
the Wasm and trailer digests, I records name a provider and function,
and E records name an export and its source contract digest. This is
a Linux cache format separate from the Node JSON interface. Keep the
cache trusted. Checksums detect stale or accidentally damaged bytes.
Anyone able to replace both the files and their keys can forge a hit.
Never import external cache entries or feed untrusted bytes to `--deps`
or `--link`. Use validated artifacts for distribution.

TWMAKE's private stdin commands `--hash`, `--deps` and `--copy`
hash a snapshot, inspect a compiled unit or copy a nonempty object.
Only `--link` creates executable files. The [SHA-256 implementation](../../compiler/make/hash.tw)
uses fixed scratch for the message schedule and final blocks. The
Linux driver still holds the input in memory. The verification suite
compares hashes against Python's hashlib across padding boundaries.

### Filesystem service

[libwat.fs](../LIBWAT.md#filesystem) owns the path policy, directory
filtering and typed errors. The area32 import `platform.fs(op,a,b)`
takes and returns i32 words. File tokens work with the existing stream
operations across units. Paths are NUL-terminated bytes at raw offset
zero with length a. Rename takes the second length in b and reads its
path at a+1. Other unused inputs are zero. Negative results encode
Linux errno, Windows GetLastError or the embedded adapter's errno
mapping. Nonnegative status means success.

| op | Input a | Result |
| --- | --- | --- |
| 0 | unused | 0 for Unix syntax, 1 for native Windows, 2 for Windows syntax with errno |
| 1, 2 | path length, file token respectively | metadata at raw zero |
| 3, 4, 13 | path length | exclusive output, non-truncating output, read-only input token respectively |
| 5 | file token | rewind and truncate |
| 6 | first path length | rename with replacement |
| 7, 8, 9 | path length | unlink, make directory, remove empty directory |
| 10 | path length | directory token, plus first entry on native Windows |
| 11 | directory token | next byte count or zero at EOF |
| 12 | directory token | release cursor |
| 14 | path length | metadata without following the final link |
| 15 | path length | exclusive private read/write token |
| 16 | file token | flush writes and seek to zero |
| 17 | standard stream index 0, 1 or 2 | metadata for a borrowed stream, without opening a token |

The Linux adapter uses lstat and [exclusive open](https://man7.org/linux/man-pages/man2/open.2.html)
with mode 0600. Windows uses [CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)
with OPEN_REPARSE_POINT for no-follow queries. Private creation supplies
a self-relative protected security descriptor with one
[OWNER RIGHTS](https://learn.microsoft.com/en-us/windows/security/identity-protection/access-control/special-identities#owner-rights)
allow entry. A [volume capability check](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getvolumeinformationbyhandlew)
rejects filesystems without persistent ACLs before any scratch data is
written. The native rewind operation calls fsync or FlushFileBuffers
before seeking. The final destination has no crash durability guarantee.

Metadata is little endian. Offsets 0 and 4 are kind and mode (32 bits).
Size at 8, modification seconds at 16, volume at 32, file ID halves at
40 and 48, and access seconds at 56 each take 64 bits. Nanoseconds at
24 and 64 take 32 bits. Other bytes are unspecified. Windows uses
[handle metadata](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/ns-fileapi-by_handle_file_information)
with FileIdInfo where available. It opens with sharing enabled and
[OPEN_ALWAYS](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)
for update. Linux reads stat or fstat into private scratch.

Directory names start at raw byte 4. Windows FindFirstFileW also puts
the first byte count at zero. A conversion failure consumes the entry
and reports -1113, including in the first count. The cursor stays open.
Windows classifies character devices and pipes separately from disk files.
Wasm hosts opt into borrowed metadata with `io.standardInfo(index)`.

Linux keeps a private 8 KiB mapping per live directory that has been read.
R13 holds the list head. Each cursor drains a 4096-byte getdents64 batch
before refilling. This avoids replaying cookies through lseek on 9p.
Close unlinks and unmaps the cursor. Both open paths duplicate any file
descriptor below three above stderr and close the original. Closed standard
streams remain closed. Linux stream graphs reserve guest memory with
mmap at startup. Failure exits with status 71 before invoking guest code.
The app64 and win64 Wasm emitters grew by 1,103 and 469 bytes respectively
relative to d68f56e.
Hosts must use the matching close operation for each token kind.

### Portable Wasm projects

The installed Windows and Linux tools accept either a source entry or
an explicit unit list. Put `--wasm` after `--make` and before an optional
entry edition. This is a clean build. The native image cache and kit
rebuild modes do not apply.

~~~sh
twmake --make --wasm grep.wasm src/grep.tw
twmake --make --wasm parts.wasm PARTS=examples/abi/parts.tw MAIN=examples/abi/combine.tw
~~~

The same frontend checks sources, generates contracts and validates
cross-unit calls. The linker skips native code generation and publishes
one file only after the graph succeeds. An explicit list may end in a
library without a `run` export. Discovered projects use `MAIN` as entry.
Data-only providers used for declarations need no runtime module.

The file begins with the exact Wasm of the last unit. It remains a valid
module. A host can instantiate a standalone entry directly. Imports still
need providers, including any platform services. Each unit has its own
memory. Use the generated ABI descriptions to bridge area32 calls.

Read the following standard custom sections in order, for example with
`WebAssembly.Module.customSections` as in [the client tests](../../tests/apps09.test.js).

* Each dependency contributes a `tw.module` section with its original
  Wasm bytes and a `tw.interface` section with its UTF-8 JSON interface.
* The final `tw.interface` describes the entry. Read its original bytes
  from offset zero up to `wasmBytes`. There is no second copy.
* The interface uses `tw.interface/3.2` with a `wasmBytes` length.
  `wasmSHA256` covers precisely those original bytes. Unit-local type
  indices refer to the postorder `types` list, starting with i32 at zero.
  Project nominal types carry the owning unit prefix, including dotted
  module names. Signatures include physical function indices, calling
  conventions, parameter labels, defaults and result types.

Verify counts, unit names, lengths, hashes and physical signatures before
linking. The hash detects mismatched artifacts. It supplies no authenticity
guarantee. Stripping custom sections removes the project and interface data.

### Local project input

Both native TWMAKE hosts accept an edition default for entry-file builds.

~~~text
twmake --make --edition=0.9 --cache cache app main.tw
~~~

Place the option before the optional cache arguments. Unmarked files in
the graph use the selected edition. Each explicit source header takes
precedence, including a 0.8 provider in a 0.9 project. Without the
option, unmarked files retain 0.8. An unsupported option value is a usage
error. The kit and explicit unit-list modes keep their existing inputs.
The driver leaves source bytes and diagnostic offsets intact.

For caller-local functions, a top-level `include libwat.memory` takes
the same dotted path as a local import. This is an entry-file build
directive. The fragment inherits the consumer's edition, scope, imports
and memory. Put module imports in the consumer. Give the fragment only
declarations and optional further includes. Each logical name is appended
once per consumer in breadth-first discovery order, even through diamonds
or repeated references. Declarations must coexist in one namespace.

LINK replaces directives with spaces and appends the fragments after
the original body. Consumer offsets stay stable. Diagnostics in appended
code still refer to the combined source under the consumer's filename.
Header and compilation keys cover that same snapshot. Input protection
checks include fragment paths. Explicit unit lists and single-source
compilation do not expand includes.

In entry-file mode LINK walks imports iteratively, snapshots each source
and orders providers before consumers. The provider frontend checks its
declarations in its own scope. A header job skips bodies. Normal compilation
still validates the implementation. LINK indexes dotted references once per
consumer to select functions and includes all exported data in dependency
order. It converts the typed records to the private binding grammar,
substituting the consumer's aliases. It never copies a signature, layout
or initializer expression from the provider's source.

The private worker stream contains the original source, NUL, file and
logical owner as NUL-terminated strings, alias and owner pairs, an empty
alias, binding bytes, the original length as a little-endian u32 and
`TWI9` for compilation or `TWH9` for a header. A lowercase worker kind
(`TWi9` or `TWh9`) selects the 0.9 default before processing any explicit
source header. Both the typed header digest and the unit input digest
include this default. This footer is separate
from the TWI5 positional linker interface. Nominal TWI5 names use the
logical owner even when different clients choose different aliases.

### Compile-time exports

Native TWMAKE uses TWH9 record kind 57 for 0.9 evaluator declarations.
The provider checks a body even when unused. A second dependency walk
emits the reachable closure once in dependency order. Public data already
has typed records. The evaluator record carries a length-prefixed name
and length-prefixed declaration spans. Between spans, tag 1 inserts
the consumer's alias, tag 2 inserts a private name under that alias and
tag 3 maps a length-prefixed upstream alias through its module identity.
As for other imported types, the upstream module needs a corresponding
import in the consumer. A private capture lives only in generated binding
space. User code cannot spell it with a dollar sign.

The worker parses those bindings separately from the caller's source.
The header digest includes the body and captures. This can invalidate
a caller after a formatting edit. The executable contains neither the
binding text nor a runtime import for the evaluator. This internal
format makes no promise of interoperability with earlier workers.

### Public type visibility

Edition 0.8 providers may mark a record or enum in their data prelude
with `export`. If a public interface exposes a local type that lacks
`export`, header generation reports `TW0051` at the provider's type
declaration. This includes nested payloads and method owners. A legacy
namespace with exported functions gets one owner record (kind 53,
count zero). The private binding tail declares that qualified owner
before its functions. This preserves `io.utf8.scan` and leaves
`namespace` available as an identifier in 0.9 source.

#### Typed headers

A header contains length-prefixed exports followed by one zero byte.
Lengths and tags are little-endian 32-bit words. Each export starts with
a kind and a counted name. Records and variants carry ordered, named
members. Functions carry their calling convention, named parameters,
optional default values and ordered results. Constants carry a type and
a value. The frontend recomputes byte offsets from member types.

Type streams use signed scalar tags, 2 for a counted nominal reference,
3 for an array with its evaluated count, 4 for an option and 5 for a
Result. Tags 6 and 7 separate and close Result arguments. Tag 8 ends
the type. Compiler-local row numbers never leave the worker.

Values are preorder trees. Scalar tags precede one or two words.
Composite tag 1 precedes a child count. A zero count preserves a compact
zero array. The consumer checks each shape against its types and allocates
its own rows. Only the binding region accepts the internal dollar marker
and binary payload. Use matching trusted tools for these private records.

#### Header cache

With `--cache`, each provider path has a SHA-256-named `.thi` slot.
A hit requires a matching digest of the tool and complete worker input,
including the provider's edition, identity and selected upstream bindings.
A second digest covers the header bytes and that key. These checks detect
accidental corruption. Keep cache directories private to the builder.
TWMAKE installs new headers after a successful build. A hit bypasses
header evaluation and also skips repeated validation of data-only units.
Project plans reuse the tool digest from the header lookup.

A body-only edit still refreshes that provider's header. The consumer key
depends on the resulting bindings. A changed default invalidates the
caller. Equivalent private expressions and signature whitespace leave
the caller key intact. Every exported data declaration contributes to
the key, so unrelated data edits can also invalidate callers.

### Private interface and limits

TWI4 and TWI5 are internal pipe formats for trusted builds. Never feed downloaded
or cached objects directly to this linker. It assumes the compiler's
Wasm layout and matching descriptors. There is no independent validator
or digest on the pipe. Node's JSON `.twi` path remains the reference for
distribution. Rebuild TWMAKE from the matching compiler revision
before using its cache commands.

* Integers are little-endian 32-bit words. Four magic bytes precede
  frame bytes, import count and total function count. TWI4 identifies
  legacy source and TWI5 identifies source with an explicit 0.9 header.
  Both use the TWI4 record layout described below. The unit digest
  includes the magic. Explicit imports can cross editions when their
  signatures agree.
* Type zero is i32. Definitions appear child first with implicit IDs
  starting at one. Kind 1 carries array length and element ID. Kind 2
  carries a result count and ordered IDs. Kind 3 carries field count,
  nominal name and ordered name/ID pairs. Names are length-prefixed.
  Kind 4 carries a [scalar tag](ABI.md). Kind 5 carries a variant count,
  enum name and ordered variant name/ID pairs. A payload-free variant
  uses −1 in place of the ID. Kind zero ends the table.
* In Wasm function order, -1 marks a private function. Otherwise a
  signature holds form (0 direct, 1 area), input bytes, result bytes,
  parameter count, result ID and ordered parameter IDs. Each parameter
  then carries a name, a word count and that many default words.
  Zero means absent. A one-word scalar retains its earlier encoding.
  Wide values use low then high words. Aggregates start with their
  child count followed by the children in declaration order. An enum
  default has one child for its tag and a second when it carries data. A zero
  child count encodes a zero-filled subtree. This stream participates
  only in source dependencies. Node uses `{words:[...]}` for wide and
  nonempty aggregate defaults, retaining numbers and `[]` for the
  original cases. Function names and
  export indices come from Wasm. EMIT supplies arities and offsets.
* TWI4 follows each visible signature with a span count and four words
  per span (offset, line, column, byte length). The function name comes
  first, then parameters and results in order. The source base offset,
  byte count and one shared excerpt follow. These records are excluded
  from signature comparison and export dependency keys. LINK still
  accepts TWI2 and TWI3 objects without locations. Application graph
  selectors 2/3 identify clean/cached inputs with source paths, 4/5
  additionally request JSON. The kit bundle format is unchanged.
* MODULE walks reachable shapes iteratively using retired local rows.
  LINK substitutes canonical child references before comparing the
  descriptors byte for byte. Record and field names, array bounds,
  result order and calling form all participate. Array lengths never
  cause element expansion. Searches for matching descriptors and
  symbols are linear and can cost quadratic time over a large graph.
* Clean builds recompile every source. The Linux driver snapshots
  the input. Objects, interface tables and a packed plan share a
  growable workspace with signed byte offsets. The plan is compacted
  before ELF generation. This is a modern-host build path.

On zero-gravitas native TWMAKE rebuilt the 135,848-byte compiler in
45.0 ms and the 184,032-byte TWMAKE in 52.7 ms (31 measured launches
after one warmup). Two clean generations matched both installed ELFs
and each other across 32 plain and interface-bearing Wasm artifacts.
The two-unit example took 2.05 ms clean and 7.55 ms warm. The
10,000-function example took 129.91 ms clean and 33.69 ms warm.
The small example used named output. Its 1,999-byte executable matched the
Node-built ELF byte for byte. The [cross-host tests](../../tests/test_compiler64.py)
also cover a 10,000-function source, nested records and arrays, callbacks,
growth, traps and failed builds preserving a prior executable.

### Scheduling and hash measurements

Before native job execution, median milliseconds on zero-gravitas
over 31 launches after one warmup were as follows. The previous column
uses the parent of aa396e7 with the new timing probes.

| Operation | Previous | Native scheduling and shift optimization |
| --- | ---: | ---: |
| Empty input to `--hash` | 0.41 | 0.54 |
| Hash TWMAKE itself | 6.51 | 4.79 |
| Copy 334,218 bytes to /dev/null | 1.77 | 1.88 |
| Hash the same bytes | 13.43 | 9.28 |
| Two units, clean | 2.71 | 2.95 |
| Two units, warm | 9.49 | 7.08 |
| 10,000 functions, clean | 129.45 | 138.32 |
| 10,000 functions, warm | 47.76 | 36.26 |

The empty hash includes process startup and setup. The copy includes
reading, mapping and writing. These are controls for interpreting the hash
timings. Small builds still favor the clean path. The x86-64 emitter
recognizes a local shifted right and masked to remove sign extension.
It emits SHR, or ROR when the complementary high bits come from the
same local. The portable SHA-256 source and cache verification remain
unchanged. The compiler tests exercise both matching and near-matching
expressions, including shifts of one and 31.

## Keeping a Wasm operand in EAX

The [x64 emitter](../../compiler/backend/x86_64.tw) still counts every
Wasm operand for validation. Within a basic block it can keep the top
i32 in EAX or leave a pending comparison in the flags. A branch can
consume those flags directly. A value consumer materializes a zero or
one. A second live value, call or control boundary spills the top when
necessary. Branches still target the original stack convention. This
requires constant state per body and no pass over the machine code.

A checked local index or i32 literal immediately before a binary
operation can supply its right operand directly. Only signed-byte
immediates that reproduce the complete value use the short encoding.
The emitter still checks each memory operation. For growable memory
it compares the page containing the final byte with the current count
in R10D. A byte at offset zero needs only the high 16 address bits.
Other accesses compute the final address in 64 bits before shifting.

### Native command measurements

The [benchmark](../../tests/bench09.py) built identical sources from
`3ee1edd` with the previous and optimized TWMAKE, alternated the two
executables and checked every output. Times are medians of five runs
in milliseconds on the same Ryzen AI 9 HX 370 laptop. Linux ran under
WSL. The input for each line sort was 500,000 lines of 30 bytes plus LF.

| Workload | Windows before | Windows after | Linux before | Linux after |
| --- | ---: | ---: | ---: | ---: |
| sort shuffled | 984 | 586 | 1,139 | 605 |
| sort ordered | 537 | 253 | 528 | 238 |
| sort one long line | 349 | 171 | 342 | 120 |
| cat | 58 | 55 | 8 | 7 |
| wc | 131 | 71 | 116 | 49 |
| wc -m ASCII | 195 | 95 | 213 | 83 |
| wc -m multibyte | 709 | 257 | 720 | 267 |
| grep -c | 193 | 92 | 209 | 93 |

The ranges for cat overlap on both systems. These are whole-process
measurements including I/O. To repeat them, rebuild each TWMAKE in its
own checkout so it embeds the intended emitter, then run
`python tests/bench09.py OLD_TWMAKE NEW_TWMAKE --source TREE --runs 5`.

The emitter itself grew from 8,788 to 9,704 Wasm bytes. The Windows
compiler shrank from 416,768 to 329,728 bytes and Windows TWMAKE from
594,432 to 458,752. Linux twc shrank from 379,504 to 298,883 bytes
and Linux TWMAKE from 509,913 to 390,184.

## Delivery order

1. **Native compiler host.** Preserve Linux self-rebuild parity
   including the driver. Preserve native Windows rebuild parity
   and test both application drivers with an empty PATH.
2. **Rebuild on DOS.** Preserve GNU comparisons for the 8086
   near gates and overlay images. Measure scratch traffic and
   verify the regenerated adapters on the booted two-drive layout.
3. **Reduce incremental build overhead.** Profile digest and file costs.
   Evaluate reusing a process while preserving fresh compiler state.
   Keep checking cached output against clean builds.
4. **Preserve recovery.** Keep the two-generation native kit check and
   both Linux seed routes reproducible. Rehearse two-drive DOS recovery
   separately, checking that the system disk remains unchanged.

Keep the [limits register](../LIMITS.md) and [recovery roadmap](../../ROADMAP.md)
current. Promote each replacement only after parity, resource measurements
and a build with the retired dependency unavailable.
