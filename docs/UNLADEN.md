# Unladen WAT

Unladen WAT is a permanent engineering track. The aim is to let a small
host compile any program within its target profile given sufficient
external storage and time. A small machine may need extra passes. The
same source should have the same meaning on a large host.

The [limits inventory](LIMITS.md) is the starting measurement. The rows
below track changes since that baseline. Keep the historical experiments
reproducible. Each time a limit moves, record the affected tool, the
old and new boundary, a reproducer, the resource cost and what remains.
A larger constant counts as progress on capacity. Removing the dependence
on a fixed table requires separate evidence.

## Current compiler

| Earlier constraint | Current result | Remaining constraint |
| --- | --- | --- |
| Only scalar function parameters | The regular suite checks a 130-field argument, 100 nested calls, 100 record arguments across an 8086 unit boundary and nine through the Node linker. | Default one slot per leaf, explicit cross-unit maps and one i32 result |
| Two fixed application pages | Declared initial and maximum pages, growth and checked frame partitions. A Memory64 test reads above 4 GiB. | [Target contracts](design/MEMORY.md#target-contracts) differ. Native emitters currently consume wasm32. |
| 32,768 elements and explicit initialization | 40,000 elements on all three engines with a constant-size zeroing loop | Counts are interned with the element type. Frame offsets are signed i32. |
| One 360 KiB system disk | [DOS 2 recovery](DEVELOPMENT.md#dos-recovery-rehearsal) splits sources and tools across A volumes with one work disk. | Each source must fit with its tools. B holds the compiler and live intermediates. The [link plan](design/HOSTS.md#separating-the-link-plan) can occupy its own writable disk in A. |
| 65,535-byte compiler image | [AWL and the cross-builder](design/HOSTS.md#dos-overlay-cross-build) agree on a 73,937-byte image. AWL uses 22,976 process bytes. | Seekable files, signed offsets, disk space, resident gates and largest overlay |
| 65,535 bytes of Wasm | Node and DOS agree on a unit above 64 KiB. DOS patches and copies the body with 32-bit positions. | Signed stream positions, host storage and execution engine limits |
| 64 KiB x86-64 image | Wider entry offsets, expanding workspace and relocated ELF data. A call beyond 200 KiB executes in Unicorn. | Signed offsets, resident tool memory and the byte filter I/O convention |
| Fixed symbol pool, 31-byte identifiers and 127-byte import names | Source spans, chunked prefix writing and variable-length linker names | Input must support rereads. The near linker retains DOS 8.3. System V accepts explicit local aliases. |
| 24 local slots, 8 parameters, 24 type names and 12 literal levels | Word-sized descriptors, 100 parameters, 256 locals, 100-field records and 64-level literals tested | Target stack size and scalar flattening |
| 31 pending operators or blocks, 32 native levels and 64 operands | Paged stacks and full-width indices, 100 levels and 100 arguments tested | Engine validation and machine stack |
| N × W locals for N array elements of width W | Three temporary locals per memory-backed binding and 4 × N × W bytes of memory. Nested arrays and array fields work. | Unframed records without arrays and direct aggregate call signatures still flatten. |
| O(N) access and O(N²) traversal | O(1) indexed address and O(N) traversal at fixed W | Explicit element lists generate code per element. |
| Wasted slots after a loop | Block exit restores the previous live count. Framed programs also reclaim array storage. | Default array storage is static per declaration site. |
| Leading declarations only | Declarations after statements and inside blocks | No shadowing of visible names. |
| Mutable aggregates only | Read-only names for const arrays and structures, including field and element writes | No language-wide alias or borrow system. |
| Minimum decimal i32 rejected and spaced array length accepted | Signed minimum works. Malformed suffix rejected. | Full numeric grammar and source diagnostics still open. |
| 253 functions | Both compiler hosts emit identical Wasm for 10,002 functions. Wasm and x86-64 run it. A 262-function unit runs with either 8086 emitter. | Near code segment and [scratch traffic](design/STORAGE.md#measurements) |
| DOS emitter has 53 bytes of growth in a hand-set slot | Loader computes paragraphs from the binary and checks total process size | The loader and binary must still be rebuilt together. |

See the [boundary tests](../tests/test_toolchain.py). The optional
[frames mode](design/TYPES.md#frame-ownership) isolates raw data from arrays. Historical mixed-memory
programs remain in the [archive](DEVELOPMENT.md#historical-builds).

## Open work and evidence for closing it

These are independent lines of work. Order them by the dependencies of
the feature being built. A milestone can advance several rows.

| Area | Next evidence |
| --- | --- |
| Frame ownership and reuse | Generated area calls support cross-unit exhaustion and reentry on Node and both native targets. Guard native stack depth separately. |
| Live values and layout | Independent nested copies and staged replacements are covered. Reduce scratch space when a replacement cannot read its destination. |
| Indexing and iteration | Evaluate a computed index once, including effects and traps. Exercise ranges, pairs, loop exits, zero lengths and array-to-view conversion. |
| Calls and structure ABI | [Generated interfaces](design/ABI.md#generated-direct32-interfaces) check direct calls on Node and before 8086 linking. [Generated area32 calls](design/ABI.md#generated-cross-unit-area32) handle 3,301 input words across independent memories on Wasm, 8086 and x86-64. Move more verification and relocation work onto the small host. Track argument bytes, stack and engine signature costs separately. |
| Function order and scope | Resolve forward and recursive calls with bounded compiler memory. Test early returns, stack exhaustion and intentional shadowing rules. |
| Methods and ergonomics | Preserve static resolution, ordinary function fallback, single evaluation and ordered arguments. Extend receiver syntax to more expressions while retaining composition. |
| Scalar language | Keep [i32 operations](language/TurboWAT-0.8.md#i32-operations) consistent in constants and across emitters. Extend the tests to typed signedness, checked conversions, short-circuit effects and wider literal boundaries. |
| Type and library profiles | Track strings, generic code, floating point, SIMD, numerical arrays and wider integers in the [language draft](language/TurboWAT-0.8.md). Verify portable lowering or a precise unsupported-profile result. |
| Table storage | Keep measuring [indexed local and field lookup](design/STORAGE.md#indexed-names). Profile array interning and import duplication next. Reduce disk seeks and scratch space for wide units. Compare compact column pages, more cache on larger hosts, and sorted lookups. Keep the full DOS scale comparison. |
| Input and output | Extend large spool coverage to disk exhaustion, short I/O, partial output recovery and the next LEB width transition. |
| Decoder coverage | Accept required Wasm sections and instructions consistently across standalone and linked builds. Keep unsupported inputs explicit. |
| Project and library scale | Cross DOS and Linux symbol directory and dependency record ceilings. Replace host naming restrictions with reversible mappings. Test dependency ordering, cycles and stale tool profiles. |
| Build tooling | Make invalidation sensitive to compiler and option changes. Measure snapshot storage and warm relink cost. Verify safe recovery from interrupted writes. |
| DOS recovery | Rebuild overlay maps and gates on the small host from source and repeat the build twice. Verify full disk manifests, stack, PSP, scratch, I/O, elapsed time and an unchanged system disk. |
| Native packaging | Distinguish format and machine limits from conservative caps. Exercise segment, relocation and large ELF boundaries and an alternative to Linux scratch files requiring O_TMPFILE. |
| Memory and portability | Add wide source types, checked pointer operations, native Memory64, portable host services and checked lifetime enforcement. |
| Diagnostics | Reproduce each failure with tool, source position, exhausted resource, capacity and demand. Distinguish traps from valid process exit codes where the host interface permits it. |

A DOS image still has to fit the DOS machine that runs it. A wasm32
module still has its own address space. Record these requirements by
target, and test cross-compilation separately from execution.
