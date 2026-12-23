# Type system and layout

The [LEX module](../../compiler/frontend/lexer.tw) owns the current type
tables and checked layout queries. The next step is frame ownership.
Storage and emission still share code with path resolution.

## Implemented queries

Each unit starts with `resetTypes`. ID 0 means i32 and 2 means a byte
view. A view is introduced by the view binding syntax. ID 1 is reserved.
The parser normalizes its const marker before binding a type. Mutability
is recorded on the name. `localType` and `bindType` map local slots to IDs.

`resolveType` recognizes i32 and completed record names. Record IDs are
header positions in the 24-entry descriptor table, numbered 3 through 26.
Each header stores a field count followed by entries carrying a type ID
and a final-field flag. The parallel layout table holds the record size
or a field's offset in bytes. Names grow downward in the shared name pool.
Committing a declaration after its fields keeps forward references and
self references out of scope. No extra descriptor storage is allocated.

`lookupName` returns an absolute descriptor ID or -1. It skips fields
when searching headers and limits member searches to the chosen owner.
Literals iterate fields in order using `matches`, `fieldType` and
`lastField`. A path yields `pathType` and `pathSlot` until the next path
is resolved. Record copies compare IDs before using `localSlots` to copy
leaves. Two records with identical layouts remain distinct.

### Fixed arrays

`arrayType` encodes a nonempty fixed array as `32 * count + element`.
The low five bits hold the unit-local i32 or nominal record ID. Counts
range from 1 to 32,768. This gives each supported shape one canonical ID
without allocating a lookup table. A copy checks ID equality even when
the source and destination occupy different frames. Equal byte sizes alone
do not imply compatible types.

The single-byte local and path tags use 32 as an array marker. The hidden
local name record stores the full ID at offset 4 and the frame base at
offset 8. A whole-array path recovers its ID from the binding. Indexing
and iteration recover the element ID. Array IDs cannot serve as five-bit
element IDs. Nested arrays need a more general encoding.

### Checked bootstrap layout

| Value | Local slots | Layout in bytes |
| --- | --- | --- |
| i32 | 1 | 4 |
| Byte view | 2 | 8 for the descriptor, excluding the referenced bytes |
| Record | One per scalar leaf | Sum of field sizes, at most 96 |
| Fixed array | 2 temporaries | Count times element stride in a separate frame |

`localSlots` answers the binding question. `layoutBytes` gives the size
of the value in bytes. All current leaves are four-byte aligned, so
`arrayStride` equals the element size. `appendField` checks alignment
and remaining record space before adding a field. Path resolution
converts the byte offset to an i32 leaf index for the existing emitter.
Different field alignments will require padding and new lowering rules.

Before multiplication the compiler bounds count at 32,768 and stride at
96 bytes. Their product fits in i32. `reserveFrame` checks the remaining
space before advancing the aligned cursor. Literal replacements use
the same allocator for scratch space. `useRawMemory` records the current
mutual exclusion between compiler frames and host buffers or raw memory.
The final i32 fits at offset 131,068. A further word fails with error 27.

## Measurements

Relative to d546d35, checked layout grew frontend Wasm from 15,880 to
16,169 bytes and the DOS image from 24,808 to 25,126 bytes. The DOS
process grew from 20,912 to 21,248 bytes. Stack use compiling points,
rectangle and views stayed at 476, 448 and 392 bytes respectively.

The fixed-array change and streamed import section increased frontend
Wasm from 15,593 to 15,880 bytes relative to 6cd22bb. The DOS image grew
from 24,590 to 24,808 bytes and the process from 20,672 to 20,912 bytes.
The same three stack probes below used 476, 448 and 392 bytes.

Compared with 378013b, the five Wasm units grew from 15,294 to 15,593
bytes. The 8086 overlay image fell from 24,694 to 24,590 bytes. The
resident pair grew by 195 bytes but the largest overlay shrank by 263.
The aligned code slot saved 64 bytes and the loader grew by 16, bringing
the DOS process from 20,720 to 20,672 bytes. Guarded DOS 2 runs measured
stack use of 472, 448 and 392 bytes compiling points, rectangle and views,
respectively, each up four bytes within the 1,024-byte reservation.
These are sample high-water marks. The [toolchain suite](../../tests/test_toolchain.py)
also exercises the final field descriptor and the next declaration past
capacity on both hosts.

## Semantic operations

A type ID identifies a declared type within a compilation unit. Reserve
IDs for i32 and byte views. Give each structure declaration its own ID,
even when its fields match another declaration. Intern fixed arrays by
element type and count. Use a compact, append-only descriptor table with
a lookup interface that can read from bounded storage or a disk window.
A streaming implementation may walk prior records again. Measure the
cost of a lookup before adding a cache.

Keep these questions separate in the compiler.

| Operation | Result |
| --- | --- |
| Resolve a type name or array description | Type ID or a diagnostic at the source position |
| Look up a member | Field type and ordinal, with the declaring type checked |
| Check assignment | Type compatibility, writable destination and value-copy requirement |
| Select a layout | Checked size, alignment, field offsets, element stride and representation for a target |
| Locate a value | Local range, memory address or temporary, with lifetime and mutability |
| Lower an operation | Wasm instructions, checks and explicit copies |

Local IDs never cross a unit boundary. An exported signature needs stable
type identity, versioned interface information and a defined calling
convention. A public structure name must include its defining unit. Check
signatures before linking, even when two lowered parameter lists are i32.
Keep executable behavior in Wasm. Optional custom sections may carry
diagnostics and interface information. If linking requires missing type
information, diagnose that before linking.

## First changes and evidence

1. Keep the implemented queries covered by nominal rejection, nested
   paths, diagnostic positions and identical application Wasm.
2. Preserve checked layout when adding new scalar widths. Check size
   products and sums before arithmetic wraps. Preserve constant-time
   indexing at fixed element width. Evaluate an index once. Stage
   overlapping assignments before committing writes.
3. Separate frame allocation from the semantic queries. Define how host
   buffers and compiler memory coexist, how recursive calls acquire and
   release frames and how exhaustion traps. Test disjoint lifetimes,
   reentry, dynamic indices and a raw buffer next to a checked view.
4. Specify structure parameters and results across units before enabling
   methods. Test a returned modified copy, an incompatible layout and a
   nested receiver with a side effect. Associated functions get static
   resolution. The receiver must evaluate once. Prefer composition.

At each step compare Wasm, 8086 and x86-64 results, code size, peak live
storage and DOS process size. Keep the general model independent of the
24-slot implementation. A capacity error should identify the exhausted
resource separately from an invalid program.
