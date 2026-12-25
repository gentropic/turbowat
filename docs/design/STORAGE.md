# Compiler record storage

The compiler keeps counters, a rolling input window and a prefix buffer
resident. The amount of program metadata follows the input. The same
frontend runs with lazily allocated pages in [Node](../../compiler/host.js)
and a disk cache in [DOS](../../compiler/backend/loader86.tw).

## Packed layout checkpoint

Header column 72 uses bit 0 for memory storage and bit 1 for packed
leaves. Field offsets are exact bytes. Splitting TYPES and PCKD out of
the previous overlays yields a 59,118-byte AWC.BIN and a 16,512-byte
code slot. That revision used 23,008 bytes including the PSP. See the [current DOS process](HOSTS.md) for the wide integer build.

## Record interface

`get(row,column)` and `save(row,column,value)` in
[STREAM](../../compiler/frontend/stream.tw) transfer i32 words. The
column number is a byte offset in the DOS row. Each column has an
independent logical length. A row number can be a local slot in one
column and a function ID in another.

| Columns | Contents |
| --- | --- |
| 0–16 | Local source span, type, array base, immutability |
| 20–52 | Function source span, arity, export flag, two import spans. TWMAKE uses column 52 for an ordered stream of public type span pairs, with its cursor at 1264. After a recoverable failure, column 52 instead holds five words per diagnostic (code, byte offset, kind and two operands). Definitions reuse columns 36 and 40 for result type and area flag. |
| 56–72 | Record, field or parameter span, count or type, size, offset or default, and flags |
| 76–92 | Operator, remaining arguments, control pairs (84), local left link (88), dimension or literal stack. PREFIX reuses 76 for signature indices after parsing. |
| 96–108 | Array element and count pairs (96), local right link (100), parenthesis pairs reused for signature arity at finalization, call ID |
| 112–116 | Previous record or function in a lookup chain. Method suffixes use 112 above the current type rows. Reordered labels use 116 above the live function rows. |
| 120 | Exclusive end of each function's source parameter list |
| 124 | Shape row per source parameter across the unit |

The host hook retains its two-argument signature. A read uses selector
`-4-column` and a row. A write selects a row with -2 and uses
`-5-column` with a value. The near linker uses -3 for selection because
-2 reports unit boundaries. The compiler uses -1 to flush a prefix chunk
and zero to read an absolute source byte outside its rolling history.
Hosts opting into [diagnostic recovery](HOSTS.md#compiler-diagnostics)
also accept selector -6 to flush a complete diagnostic to stderr.
Positive output positions include the 32-byte driver header.

Names consist of a source position and length. The driver needs stable,
seekable input for the duration of a compilation. A reread restores the
sequential cursor. Function and record lookups use resident bucket heads
and exact comparisons along collision chains. Local and field names
use digital search trees. A zero source pointer
hides a temporary. Only completed records and published functions enter
the lookup chains. See [type layout](TYPES.md) for array identity.

Wasm section counts, lengths, call targets and local indices use unsigned
LEB encodings. The output prefix is emitted in chunks, even within a
single name or signature. The body spool still supports earlier patches.

## Host services

[workspace.js](../../compiler/workspace.js) separates three operations
from engine setup. Record reads return zero for an untouched cell.
The patchable body grows in 4 KiB pages without recopying prior pages.
A prefix flush snapshots the requested bytes immediately. Finish checks
the remaining length and assembles one contiguous buffer for validation.
A failure must prevent publication. A native host can replay the same
operations on disk and stream the result from a validated spool.

After emission the adapter exposes function signatures, source
parameters and shapes. Array identity follows the array count at 936.
A query distinguishes i32, records, arrays and ordered results without
expanding repeated elements. The interface writer consumes those values
without depending on column offsets. Keep storage sizes, logical type
identity and lowered parameter counts separate when adding wider types.

Pass `{stats}` as the final options argument of compile or compileUnit
to count page payload, cell transfers, body capacity, flushed prefix
bytes and final output. The review probe at 1,024 live locals used
45,056 record bytes and 5,008 body bytes in 8,192 bytes of pages.
Doubling from 512 to 1,024 increased record reads from 24,409 to
55,871 for locals and from 12,188 to 27,913 for fields. These counts
exclude allocator overhead, the engine, and source file storage.

## Host costs

Node allocates 256-word pages per column on first write. The page size
affects allocation granularity. The standalone native emitters grow
linear memory beyond the input and output to hold eight bytes per
function and eight per active control. The temporary type table reuses
the code-entry column. Wider BP displacements and larger stack adjustments
are emitted when the short encodings cannot represent a frame.

DOS keeps two rows resident and one replaceable 128-byte row. In the
compiler scratch file each 256-byte pair holds 128 bytes of body followed
by 128 bytes of metadata. A patch, a cache miss and the final sequential
copy all use the same translation. Only body bytes go to stdout. The
streaming emitter uses the same scratch creation and cleanup protocol
for its tables while writing code directly to the output file. Both
programs require a writable working directory. DOS 2 creates its own
directory before using a truncating create call. Later versions use
exclusive creation. A failed allocation or I/O operation fails the build.

Offsets must fit signed 32-bit file positions. With this layout the
body stream can occupy up to 1 GiB and stored row indices must be below
2²³. Disk space can run out much earlier. Compact column storage and
fewer seeks would help on real floppy hardware. The DOS compiler can
emit Wasm for programs larger than an 8086 can execute. A near native
image and its stack still need to fit their respective segments.

## Measurements

### Indexed names

LEX follows 30 low hash bits and then seven bits per ASCII byte from
the end of the name, always confirming the complete source span.
Nodes live on disk alongside their declarations. Each child is a row
plus one, zero for absent. There is no fixed chain length or recursion.
A long shared traversal can still cost linear time for one lookup.

Module constants precede type declarations in the shape rows. Bytes
160 through 223 hold hash buckets, with full span comparisons and
collision links in column 112. The NUM overlay evaluates declaration
expressions using the inactive operator, value and type columns (76,
80 and 108). Column 64 of a module constant holds its scalar type ID.
Column 68 stores the low word and 72 the high word for a wide literal.
Array lengths are parsed outside runtime expressions. A static
index inside an expression reads a single constant directly to avoid
disturbing suspended operators. Defaulted arrays reuse the ordinary
empty-literal emitter and require no serialized array payload.

The root and indexed local count occupy bytes 1224 and 1228, after the
DOS cache tags and before the prefix uses that storage. Lookup catches
up to the published slot count. Scope exit removes nodes newest first,
so each is a leaf. Destructuring rolls back temporary names before the
call. Parameter relocation invalidates the tree. Each named record
starts at its first field. Field links occupy 72 and 112, with -1 in
72 marking the final leaf. Header and parameter meanings are unchanged.
Control and array pairs now occupy consecutive rows per item. This
can double their row footprint when they dominate the scratch file.

Compared with the [review baseline](REVIEW.md), the 128-local DOS
probe reads 129,552 scratch bytes in a run with 1,425 seeks and
3,292,968 code bytes. Fields read 153,743 scratch bytes with 1,976
seeks and 127,560 code bytes. Scoped locals still read 1,423 scratch
bytes. Peaks for all three are unchanged. At that revision AWC used 23,168 of 23,504
process bytes. Node medians for 1,024 locals and fields were 3.06 and
2.37 ms on zero-gravitas. Use the review probes to remeasure.

The full 10,000-helper [scale test](#growable-tables-at-23c53c4)
matched Node byte for byte with a 2,560,000-byte DOS scratch peak.
The shim recorded 981,595 seeks, 114,256,235 bytes read and 3,707,889
bytes written. Compared to the earlier published scale run below,
reads fell about 12% and writes rose about 6%. That historical
comparison includes intervening compiler changes. The 279 seconds
were emulator wall time with other tests running.

### Associated functions and receivers

[CALL](../../compiler/frontend/calls.tw) walks a receiver path for its
static type before EXPR emits the path once. It saves the suffix count,
base name end, base function ID and path end at bytes 768 through 783.
The suffix IDs in column 112 are temporary. EXPR consumes them from
outside in to set up ordinary calls on the operator stack. This reserves
each outer area before evaluating its receiver. A remaining count of zero
on a pending call marks the dot where explicit arguments begin.

CALL looks ahead through balanced call parentheses, skipping line
comments. Column 104 records each opening and closing offset in order of
opening. A pending closing slot links back to the enclosing pair.
Bytes 784 through 795 track the table length and scanned range so nested
calls can find their ends by binary search. No source rewriting or host
recursion is required. MODULE reuses column 104 for signature arities.

Relative to c15b129, frontend Wasm grew from 27,815 to 30,251 bytes and
AWC.BIN from 42,238 to 45,537 bytes. Moving path handling from LEX to
SHAPE and call handling from EXPR into a new overlay reduced the slot
from 18,080 to 16,736 bytes. The loader grew to 2,704 bytes. The process
uses 22,352 bytes, leaving 1,152 bytes under the DOS budget.

Under emulated DOS 2, `examples/methods.tw` used 610 stack bytes and
177 overlay loads to emit 588 Wasm bytes. The older `examples/named.tw`
still emits 285 bytes. Its overlay loads rose from 83 to 99.

### Named arguments and defaults

Each parameter uses one shape row outside the record lookup chains.
Columns 56 and 60 retain the source span, 64 the type, 68 the signed
default and 72 a presence flag. A zero default differs from a required
parameter. Column 124 points to the row even after ABI planning expands
or moves local bindings. The parser complements the remaining argument
count in column 80 after seeing a label. Each nested call has its own
cursor. Ordered calls need no extra table.

For reordered labels, word 796 points to the active header in column
116. Four rows hold the parent, operator row, first available parameter
and next direct local. Each remaining parameter costs three rows for a
destination, collision link and bucket storage. Complementing a destination
marks a supplied value, including offset zero. Full names resolve hash
collisions. Popping the header releases all of its rows for reuse.
The [lowering rules](TYPES.md#named-arguments) preserve evaluation order.

Relative to 9bc815f, frontend Wasm grew from 26,963 to 27,815 bytes
and AWC.BIN from 40,789 to 42,238 bytes. EXPR now determines the
18,080-byte slot. With a 2,304-byte loader the process uses 23,296
bytes, leaving 208 bytes under the DOS budget. Compiling
`examples/named.tw` under emulated DOS 2 used 470 stack bytes and
83 overlay loads to produce 285 Wasm bytes.

### Multiple results

Relative to baa6e4b, frontend Wasm grew from 25,361 to 26,963 bytes
and AWC.BIN from 38,237 to 40,789 bytes. The slot stayed at 17,632
bytes. The loader grew from 2,048 to 2,256 bytes, bringing the process
to 22,800 bytes. Compiling `examples/results.tw` under emulated DOS 2
used 548 stack bytes and 91 overlay loads to produce 453 Wasm bytes.

SHAPE uses an anonymous record header with a negative name span for
each result list. Its fields hold types and checked offsets in order.
STMT saves binding name spans in scratch column 92 until VALUE has
assigned local slots. This scratch is free again before parsing arguments.

### Automatic private calls

Byte 861 enables automatic planning. The module parser temporarily uses
one local row per source parameter. After reading the result type,
SHAPE calculates the cost and expands those rows backwards in place.
Only direct calls expand to scalar parameter slots. VALUE materializes
direct aggregate parameters and the driver skips that overlay for
scalar-only signatures.

Relative to 0814465, frontend Wasm grew from 24,700 to 25,361 bytes
and AWC.BIN from 37,040 to 38,237 bytes. The 17,632-byte slot and
2,048-byte loader bring the process to 22,592 bytes. Compiling
`examples/abi/auto.tw` under emulated DOS 2 used 526 stack bytes
and 111 overlay loads to produce 806 Wasm bytes.

### Mixed private calls

Byte 862 sets the module default. Each definition records its own
convention before its body is parsed. When a direct call interrupts area
packing, its operator row stores the complemented packing cursor in
column 76. The negative value stops reduction at the call boundary.
Closing the call restores the cursor before capturing its result.

Relative to 39bf697, frontend Wasm grew from 24,311 to 24,700 bytes
and AWC.BIN from 36,306 to 37,040 bytes. The 17,584-byte slot brings
the process to 22,512 bytes. Under emulated DOS 2, compiling
`examples/abi/mixed.tw` used 510 stack bytes and 131 overlay loads
to produce 783 Wasm bytes.

### Cross-unit area32

Column 32 holds 0 for a private definition, 1 for a direct export and
2 for an area export. Imports use 0 for direct calls and the bitwise
complement of the result type ID for area calls, leaving both import
name spans intact.

Relative to e1cba86, frontend Wasm grew from 23,991 to 24,311 bytes
and AWC.BIN from 35,733 to 36,306 bytes. The 17,104-byte slot brings
the process to 22,032 bytes. Under emulated DOS 2 the client and provider
used 504 and 502 stack bytes, 57 and 29 overlay loads, and produced 356
and 251 Wasm bytes respectively. The provider includes entry checks.

### Private area32 calls

Relative to fc207ef, the frontend grew from 22,497 to 23,991 Wasm bytes.
The DOS image grew from 33,754 to 35,733 bytes. The 16,832-byte slot,
2,016-byte loader, PSP, data and stack total 21,760 bytes. Compiling
`examples/abi/scene.tw` under emulated DOS 2 used 504 stack bytes and
69 overlay loads to emit 477 Wasm bytes.

Byte 862 selects area32. Each active area call uses an extra expression
row for the outer packing cursor (80) and frame mark (108). SHAPE
shares the copy loop between expressions and value construction.
Standalone native emitters save the operand depth below a copy loop in
an extra control row. This keeps suspended operands out of the loop's
own depth checks and restores them after the back edge.

### Private aggregate results

Relative to ad363d5, frontend Wasm grew from 21,570 to 22,497 bytes
and AWC.BIN from 32,447 to 33,754 bytes. Near calls in the packer
now wrap the computed instruction pointer to 16 bits. The 16,496-byte
code slot, 1,776-byte loader, 256-byte PSP, 1,632 bytes of data and
1,024-byte stack total 21,184 bytes. Compiling `returns.tw` under
emulated DOS 2 used 524 stack bytes and 77 overlay loads to produce
602 bytes of Wasm.

### Nested aggregates

Relative to c87b478, splitting type declarations and value operations
into separate overlays grew frontend Wasm from 19,300 to 21,570 bytes
and AWC.BIN from 30,315 to 32,447 bytes. The resident pair plus largest
overlay now fits a 16,288-byte slot. Including the 1,648-byte loader,
256-byte PSP, 1,632 bytes of data and 1,024-byte stack, the process uses
20,848 bytes. The smaller slot saves 2,544 bytes of process memory overall.

On the guarded DOS 2 shim, [polygons.tw](../../examples/polygons.tw)
used 426 bytes of stack, 1,792 bytes of scratch and 29 overlay loads.
The generated 269-byte Wasm uses six locals for a 13,200-byte scene
and one 132-byte copy. The local count stays at six with 4, 100 and
900 polygons. The tests also check 80 dimensions and a copy of a
256-field record with explicit frames.

### Record parameters at c87b478

[Record parameters](TYPES.md#record-parameters) grew the five frontend
modules from 18,524 to 19,300 bytes and AWC.BIN from 28,971 to 30,315
bytes relative to 23c53c4. The two new columns occupy the last two
words of each DOS row. Future columns will need a different layout.
Both changed overlays still fit the existing slot. The DOS compiler
process remains at 23,392 bytes.

### Growable tables at 23c53c4

Relative to 0b9b8ab the five frontend modules fell from 18,617 to 18,524
bytes. AWC.BIN fell from 29,269 to 28,971 bytes. The DOS compiler process
grew from 23,280 to 23,392 bytes, leaving 112 bytes in the 23,504-byte
budget. This includes a 256-byte PSP, 1,408-byte loader, 1,632 bytes of
data, a 19,072-byte overlay slot and a 1,024-byte stack. Sample stack
peaks for points, rectangle, views and frames were 484, 458, 402 and
430 bytes. The streaming emitter process uses 21,952 bytes.

The [scale test](../../tests/test_toolchain.py) combines 10,000 helpers,
a 100-argument function, a run entry, 1,000 structures, 256 individual
local declarations, a 1,000-character name and 100 levels each of
statements and parentheses. Wasm and x86-64 both returned 10,101 for
input 1. Node and the emulated DOS 2 compiler produced identical
173,870-byte Wasm from 316,465 source bytes. The DOS scratch file peaked
at 2,560,000 bytes. The shim counted 1,102,703 scratch seeks, 129,975,019
bytes read and 3,490,929 bytes written. The measured 261 seconds were
emulator wall time. Physical hardware timing remains unknown.

For a faster daily check the suite exercises both 8086 emitters with
260 helpers, 130 individual local declarations and 100 arguments.
A separate near-link test resolves a 1,800-character field and executes
a call across compilation units. Run the full DOS comparison in PowerShell.

~~~powershell
$env:TURBOWAT_FULL_DOS = '1'
uv run --locked python -m pytest -p no:faulthandler -q -s -k workstation_scale
Remove-Item Env:TURBOWAT_FULL_DOS
~~~
