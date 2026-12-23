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
| 512 bytes of encoded import names | The frontend streams completed imports. Five pairs of 127-byte names compile on both hosts. | Individual name lengths, shared pool and linker budgets still apply. |
| N × W locals for N array elements of width W | Two locals per array and 4 × N × W bytes of memory | 24 live scalar slots still apply. Standalone structures still flatten. |
| O(N) access and O(N²) traversal | O(1) indexed address and O(N) traversal at fixed W | Initializers still generate code per element. |
| Wasted slots after a loop | Block exit restores the previous live count. Framed programs also reclaim array storage. | Default array storage is static per declaration site. |
| Leading declarations only | Declarations after statements and inside blocks | No shadowing of visible names. |
| Mutable aggregates only | Read-only names for const arrays and structures, including field and element writes | No language-wide alias or borrow system. |
| Minimum decimal i32 rejected and spaced array length accepted | Signed minimum works. Malformed suffix rejected. | Full numeric grammar and source diagnostics still open. |
| Standalone emitters stop at 48 functions | 253 functions with both emitters | Frontend and decoder tables now agree but still stop at 253. |
| DOS emitter has 53 bytes of growth in a hand-set slot | Loader computes paragraphs from the binary and checks total process size | The loader and binary must still be rebuilt together. |

See the [boundary tests](../tests/test_toolchain.py). The optional
[frames mode](design/TYPES.md#frame-ownership) isolates raw data from arrays. Historical mixed-memory
programs remain in the [archive](DEVELOPMENT.md#historical-builds).

## Open work and evidence for closing it

These are independent lines of work. Order them by the dependencies of
the feature being built. A milestone can advance several rows.

| Area | Next evidence |
| --- | --- |
| Frame ownership and reuse | Extend the closed-module model to imports and host callbacks. Guard native stack depth separately. Test cross-unit exhaustion, reentry and adjustable memory partitions. |
| Live values and layout | Pass the 24-slot, 24-name and 12-level boundaries with spill storage or streamed layouts. Preserve independent copies for arrays inside structures and nested arrays. |
| Indexing and iteration | Evaluate a computed index once, including effects and traps. Exercise ranges, pairs, loop exits, zero lengths and array-to-view conversion. |
| Calls and structure ABI | Cross unit boundaries by value with more than eight arguments, aggregate results, multiple results and void. Show caller independence and a matching signature check at link time. |
| Function order and scope | Resolve forward and recursive calls with bounded compiler memory. Test early returns, stack exhaustion and intentional shadowing rules. |
| Methods and ergonomics | Test associated functions and ordinary function fallback on a nested receiver evaluated once. Test named and default arguments, and keep composition as the object model. |
| Scalar language | Test division, remainder, shifts, signedness, overflow, short-circuit effects, conversions and literal boundaries on each backend. Specify the traps before optimizing. |
| Type and library profiles | Track strings, generic code, floating point, SIMD, numerical arrays and wider integers in the [language draft](language/TurboWAT-0.8.md). Verify portable lowering or a precise unsupported-profile result. |
| Names and imports | Cross 31-byte identifiers, 127-byte external names and the shared 1,552-byte pool. Resolve long external names through the linker. Preserve duplicate and reserved-name diagnostics. |
| Frontend stacks | Independently exceed 31 pending expression entries and 31 open statements. Test one-byte refills and paths exceeding lookbehind. |
| Per-unit counts | Compile, link and execute function 254 and higher. Remove byte-sized call markers and map full indices through both emitters. |
| Input and output | Stream a single Wasm unit above 64 KiB, including the prefix, through the actual drivers. Check offsets, boundary patches, short reads, scratch exhaustion and partial output handling. |
| Decoder coverage | Exceed 32 control levels and 64 live operands. Accept required Wasm sections and instructions consistently across standalone and linked builds. Keep unsupported inputs explicit. |
| Project and library scale | Cross DOS and Linux symbol directory and dependency record ceilings. Replace host naming restrictions with reversible mappings. Test dependency ordering, cycles and stale tool profiles. |
| Build tooling | Make invalidation sensitive to compiler and option changes. Measure snapshot storage and warm relink cost. Verify safe recovery from interrupted writes. |
| DOS recovery | Rebuild overlay maps and gates on the small host from source and repeat the build twice. Verify full disk manifests, stack, PSP, scratch, I/O, elapsed time and an unchanged system disk. |
| Native packaging | Distinguish format and machine limits from conservative caps. Exercise segment, relocation and large ELF boundaries and an alternative to Linux scratch files requiring O_TMPFILE. |
| Memory and portability | Separate target address width from host RAM. Test Memory64 or another explicit large-data profile above 4 GiB, checked pointer arithmetic and portable host services. |
| Diagnostics | Reproduce each failure with tool, source position, exhausted resource, capacity and demand. Distinguish traps from valid process exit codes where the host interface permits it. |

A DOS image still has to fit the DOS machine that runs it. A wasm32
module still has its own address space. Record these requirements by
target, and test cross-compilation separately from execution.
