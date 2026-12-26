# Type system and layout

The [LEX module](../../compiler/frontend/lexer.tw) provides the name tree and
field accessors. [TYPES](../../compiler/frontend/types.tw) initializes the
tables and handles name resolution and checked layout queries. Frame ownership is opt-in.
Storage and emission still share code with path resolution.

## Tagged enum storage and dispatch

An enum header has flags 7 in column 72. Its name tree indexes variants
in declaration order. Each variant stores its payload type (−1 for none)
and negative owner ID in columns 64 and 68. Only constructors and patterns
can use these entries. Ordinary field lookup and constant projection
reject them. The [ABI](ABI.md#tagged-enum-interfaces) fixes the layout.

The statement parser extends its control stack in column 84 with a parent
link, local and frame cursors, enum ID, subject offset, dispatch state
and one coverage mark per variant. Nested matches share result locals.
Coverage is checked even in arms that will never run.

A plain local stays live for the entire match, so patterns can read its
owned storage directly. More complex subjects such as indexed paths and
calls still get a single evaluation and a stable snapshot. A result that
outlives the arm is copied before the space is reused.

* For an explicit constructor or a named module constant with a known
  tag, emit only the chosen arm. A zero output cursor suppresses emission
  while the other arms are checked. Payload expressions still run once.
  A known empty variant needs no storage.
* For one to three dynamic variants, read the tag once and compare it in
  arm order. Four is a code generation heuristic, independent of the ABI.
* For larger matches emit a Wasm `br_table` in nested empty blocks. The
  default depth zero traps. Depths 1 through N select arms in source
  order. Reserve the LEB width of N per entry and patch by tag as each
  pattern arrives. Each arm branches to the outer join.

The x86-64 emitter accepts this specific table shape. It checks the
depth permutation and the unsigned runtime index before indexing a
table of signed relative code offsets. Moving a whole function during
linking preserves these distances. If every arm assigns an i32 literal
to the same local, the emitter substitutes a table of values and one
indexed load. Other arms retain normal decoding. Native dispatch takes
constant time in the number of variants. The table takes four bytes per
variant. Payload construction, copying and the arm itself have separate
costs. See the [benchmark instructions](../DEVELOPMENT.md).

## Structural sums and cleanup

The type parser stacks pending array dimensions and wrapper arguments in
column 92. Intern a pair of payload IDs as three enum rows. Word 1344
heads their chain. When the first new wrapper appears within a field or
result list, use the saved list start at 1348 to reserve enough contiguous
rows before interning it. Synthetic names occupy bytes 1400–1431 below
the source window. See the [interface encoding](ABI.md#structural-options-and-results).

Each cleanup owns a hidden local row. Word 1352 points one past the
latest registration. Its byte range, preceding link, depth and failure
flag select the actions for each exit in reverse order. Compile the body
once into column 40 past the current function table. An embedded range
starts with the complemented offset of its end. Replay skips that
definition and executes the copy inserted at the nested scope exit.
Future functions initialize their own column 40 entry before use.

Words 1364–1372 hold the capture base, saved output cursor and next
scratch range. Words 1376–1384 hold the first hidden spill slot, pinned
aggregate offset and saved frame cursor. Later cleanup temporaries can
reuse expired slots while the first spill remains live. Word 1388 marks
the shared outer suffix. A top-level Wasm block with a leading nop gives
early returns a common branch target after their local cleanup. The
x86-64 emitter links pending jumps through their displacement fields.
Propagation still emits cleanup inline because it can interrupt an
expression with operands on the stack. No runtime cleanup stack is needed.

Word 1360 records the return convention. On a direct aggregate return,
pin the result before cleanup can reuse call scratch. For area32, publish
the result first and keep the transfer cursor above the live arguments.
Propagation checks the tag and copies only the error payload into a
zeroed destination of the enclosing return type. These operations use
ordinary Wasm control flow, frame slots and checked memory operations.

## Implemented queries

Each unit starts with `resetTypes`. ID 0 means i32 and 2 means a byte
view. A view is introduced by the view binding syntax. ID 1 is reserved.
[Integer types](../language/TurboWAT-0.8.md#implemented-integer-types)
use IDs −2 through −7 for u32, u8, u16, i8, i16 and bool respectively.
The missing-name sentinel remains −1. Private signatures, result lists, fields
and arrays carry these IDs. Public area32 uses [versioned scalar descriptors](ABI.md#integer-interfaces-version-3).
Binding receives mutability separately from the initial type. Inference
can change the type while preserving the declaration's mutability.
LEX owns the `isAggregate` query used by binding, expressions, values,
method resolution and shape layout. It covers records, arrays and
anonymous result tuples. Use `memoryType` for storage decisions and
`localSlots` for the local footprint. A flat record may have several
scalar slots while a memory-backed aggregate uses three helper slots.
Mutability is recorded on the name. `localType` and `bindType` map local slots to IDs.

`resolveType` recognizes i32 and completed record names. Record IDs are
header positions starting at 3 in the [record store](STORAGE.md).
Each header stores a field count followed by entries carrying a type ID
and a final-field flag. The parallel layout table holds the record size
or a field's offset in bytes. Source spans identify names.
Committing a declaration after its fields keeps forward references and
self references out of scope.

`lookupName` returns an absolute descriptor ID or -1. It skips fields
when searching headers and limits member searches to the chosen owner.
Literals iterate fields in order using `matches`, `fieldType` and
`lastField`. A path yields `pathType` and `pathSlot` until the next path
is resolved. Copies compare IDs before moving bytes or scalar leaves.
Two records with identical layouts remain distinct.

The [host projection](STORAGE.md#host-services) exposes ordered source
parameter ranges, result shapes, physical arity, convention and hidden
frame presence. For example, both private functions in
[results.tw](../../examples/results.tw) have two physical parameters.
The direct entry takes n and a frame base. The area entry takes two
offsets. Their source argument and result types agree. Future scalar
extensions still need typed Wasm signature interning, alignment and
lowering rules. The emitter lowers all integer types to i32 words.

## Integer checks

Numeric operators retain the left type on the paged operator stack.
LEX selects the corresponding unsigned Wasm opcode for both evaluators.
A narrow binding uses one ordinary local. TYPES checks it with a single
unsigned comparison after adding the signed bias where needed. For example,
`i8` accepts `(x + 128) < 256` under wrapping addition and unsigned ordering.
A checked cast or return uses a reusable scratch slot three positions
above the live bindings. This keeps intermediate writes away from any
aggregate being initialized. Validate parameters on entry after restoring
the direct or area32 layout. Defaults are checked at declaration time.

## Wide scalar lowering

In edition 0.9 `load64(address)` returns i64. Use `u64(load64(address))`
for unsigned interpretation. `store64(address,value)` accepts either wide
integer domain. The frontend packs or splits the existing low/high pair
around a single unaligned little-endian Wasm memory instruction. The x86-64
backend checks all eight bytes before access. A store crossing the boundary
cannot update its low half before trapping. Calls retain the pair ABI.

TYPES reduces operators and invokes [WIDE](../../compiler/frontend/wide.tw)
for two-word operations. IDs −8 and −9 are i64 and
u64. A wide binding owns consecutive low and high i32 locals. It has
one name. Inference reserves the second slot after the expression has
been parsed. Numeric literals accumulate two words using 16-bit pieces
so the frozen bootstrap compiler can reproduce the parser.

For integer module constants and integer parameter defaults,
[NUM](../../compiler/frontend/numbers.tw) reuses its iterative operator
stack. Column 80 holds low and high words at rows 2i and 2i+1.
Column 108 uses the same row pair for the left type (or outer width
during conversion) and the operator's source position. If folding
fails after the right operand has been parsed, the diagnostic still
points at the operator or intrinsic. A wide declaration supplies a common width
outside conversions. Inferred operations use runtime promotion rules.
[FOLD](../../compiler/frontend/fold.tw) computes with i32 pairs using
shift-and-add multiplication and unsigned magnitude division. Its
reduction returns the low word and uses the idle path scratch words
948 and 952 for the high word and type. Column 72
stores a module constant's high word. Parameter rows already use 72
for default presence, so they use their idle hash link at 112 for the
high word. Omitted arguments emit both words at the call site. No
operator depth table or additional resident workspace is needed.

The operand stack carries the low word first. A reduction temporarily
spills only its operands to reusable locals, preserving suspended outer
values. The high word uses an unsigned carry or borrow. Shifts use a
word mask and a separate carry so counts 0 and 32 remain distinct.
Comparisons examine low words as unsigned when high words tie. Packed
fields store low then high words at offsets 0 and 4 relative to the field.

Edition 0.9 packs each operand with zero extensions, a 32-bit shift
and a bitwise OR. It emits one core Wasm i64 multiply, signed or unsigned
divide, or signed or unsigned remainder. Both halves come from a single
result. A private mutable i64 global lets the compiler split it without
a linear-memory spill or a second arithmetic operation. The generated
sequence contains no call, branch or other suspension point between
the write and the two reads. No live temporary crosses a function call.
Word 1452 tells PREFIX to declare this global. Units without these
operations need no global. Functions keep the existing pair ABI.

The [x64 backend](../../compiler/backend/x86_64.tw) verifies the complete
sequence, including local bounds, global indices, shift amounts and
conversions. It packs into RAX and RCX, operates directly and splits
the result back into two stack words. There is no native global slot.
Division by zero and signed minimum divided by -1 use the ordinary trap
exit. Signed remainder by -1 returns zero even at the minimum. This
backend accepts only the emitted subset of Wasm globals and i64 operations.

The 0.8 compatibility path stays i32-only. Multiplication combines the
upper half of the low-word product with both cross products. Division
uses a 64-step restoring loop with unsigned magnitudes and sign restoration.
[Tests](../../tests/wide.test.js) compare both paths to BigInt.
Run `node tests/benchwide.js OLD_TWMAKE NEW_TWMAKE` to compare checked
native and Wasm loop timings on the same machine. The script reports
median nanoseconds per iteration, including the running checksum and
loop overhead. Native timings also include process startup.

## Inferred array and record literals

[PCKD](../../compiler/frontend/packed.tw) scans an unannotated literal
once to count its dimensions along the first element path. Delimiters
inside calls, records, comments and byte literals do not add elements.
The scanner keeps one row in column 92 per dimension. It interns the
same array types as an explicit annotation, then releases the rows to
the ordinary initializer. That initializer checks the remaining shape
and emits elements in source order.

For a runtime scalar, VALUE compiles the first expression once and
saves its one or two words in the new array binding's scratch locals.
The first store consumes those words and resumes at the separator.
Aggregate expressions supply a type from their declaration or static
path and execute during construction. Module constants use the constant
evaluator. Explicitly typed arrays skip the shape scan.

INIT checks the record name when present and matches each field against
the next declared field. Shorthand leaves the source cursor at the name
so the ordinary value parser resolves it in the current scope. The same
helpers serve constants, defaults, direct arguments and stored records.

## Aggregate constants and defaults

[INIT](../../compiler/frontend/initializers.tw) checks initializers at
declaration time. Column 92 holds alternating parent rows and child
cursors while parsing. Each descriptor stores its type in 64. For an
aggregate, 68 points to consecutive child rows. Aliases share those
immutable rows. Zero denotes an entire zero-filled subtree, so `[]`
requires no descriptor per element. FOLD follows static selections.
Parameter rows can be separated by child rows. The signature map in
124 maps each parameter to its descriptor independently of any default.

Emission walks the descriptors iteratively. Pending sibling ranges use
columns 56 and 60 above the permanent rows (cursor at 932). Direct calls
receive stack words. Framed calls capture packed leaves into the caller's
argument area. Every use materializes an independent value. The compact
zero representation saves compiler space even when the generated program
still needs storage for every element.

## Named arguments

The positional prefix binds consecutive parameters. The receiver, if
present, occupies the first one. [CALL](../../compiler/frontend/calls.tw)
checks whether the labels follow the signature, skipping nested calls,
byte literals, comments and aggregate literals. Ordered calls use the
positional path and insert constants as they pass omitted parameters.

For reordered labels the compiler builds a temporary lookup table
for the remaining parameters. Each argument is evaluated once in
source order. Each area32 argument goes directly to its aligned slot.
Direct calls keep the supplied words on the operand stack until the
last expression finishes, then spill them to scratch locals and reload
in declaration order, interleaving defaults. A nested call can reuse the
same locals. Parameter names disappear before the binary call.

For a three-i32 helper computing `a*b+c`, a framed module calling
`f(n,2,3)` or `f(a=n,b=2,c=3)` measured 120 Wasm bytes. Reversing the
labels added three local stores and three loads, bringing it to 132 bytes.
The area32 version measured 233 bytes for all three calls.

## Record parameters

Functions take named records and fixed arrays by value. A caller can
supply a binding, a nested field, a checked element or a typed literal.
The callee may update its own copy, even when the caller passes a
constant or passes the same value twice. See [arguments.tw](../../examples/arguments.tw).

The source signature retains one nominal type ID per parameter. The default
Wasm signature counts i32 leaves in declaration order, descending into
each nested field before proceeding to its sibling. A frame base, when
needed, follows the last leaf. It has no source parameter. The compiler
checks the source type before accepting an argument. This also applies
to a record with only one field. Inline literals share the growable
expression stack so nesting a call inside a field preserves outer calls.

The callee copies incoming leaves into its own frame for memory-backed
parameters. This keeps writes private but still costs a Wasm parameter
per leaf. Wide arguments can exhaust the engine's signature or stack
capacity. View parameters remain open.
See [link conventions](MEMORY.md#cross-unit-value-abi-v1) for calls across units.
Use [frames area32](ABI.md#generated-private-area32-calls) to pass a
private snapshot through two offsets regardless of argument width.

## Private aggregate results

A private function can return a record or fixed array by value. The
declared type must match the record identity and every array dimension.
Use the result in a binding, assignment, literal, argument or another
return. Select a field or index a returned value directly.
See [returns.tw](../../examples/returns.tw) for a complete example.

By default the callee returns one internal byte offset. It can forward a nested
call's result or point into its own storage. Literals and scalarized
records need a private result slot. The caller copies the value or loads
its leaves before another call can reuse that space. Thus `p = swap(p)`
reads the old value and only replaces it after the call succeeds.
Use `frames` for distinct storage on recursive calls.

The offset never becomes a source-level pointer. Direct imports and exports
require an i32 result. [Cross-unit area32](ABI.md#generated-cross-unit-area32)
transfers records and arrays between separate memories.

## Associated functions and receivers

A declared record gives its associated functions a namespace.
`Point.new(1, 2)` calls a qualified function directly. For `p.shift(2)`,
resolve the static type of `p` and search for `Point.shift`. If absent,
try the visible free function `shift`. Require the receiver to match the
first parameter exactly before checking the other arguments. A mismatch
on an associated declaration is final. The compiler uses the same
function buckets for both spellings and checks the complete name.

In [methods.tw](../../examples/methods.tw), the expression
`line.start.shift(dx = 2).total()` compiles like
`total(Point.shift(line.start, 2, 0))`. The receiver runs once, before
the explicit arguments. Ordinary value copying, default insertion and
calling convention selection apply at each step. Fields without
parentheses keep their normal meaning. Receivers include locals,
indexed paths, calls, literals and grouped expressions such as
`(n+1).twice()`. In [paths.tw](../../examples/paths.tw),
`points[i].move(1).x` reads a field from the returned record.
The call scanner records the selected type and the span of the path.
The emitter keeps the result address until it selects the field. If a
computed index could reuse that frame, copy the selected array into
temporary storage first and release it after evaluation.

## Multiple results

A function can declare two or more ordered results. Each component
can be a scalar integer, bool, named record or fixed array. See [results.tw](../../examples/results.tw).
The final return evaluates components left to right into one contiguous
block. A function may also forward a call with exactly the same ordered
types. The compiler compares each type, including record identity and
array dimensions, without requiring the anonymous headers to match.

`let original, p, a = forward(n)` reserves fresh destinations, evaluates
the call once and copies each result by value before exposing any names.
`const` makes all bindings immutable. Each position may specify its exact
type. A discard such as `_` or `_:[2]i32` counts toward arity and skips
the local allocation and copy. The call still produces its full result block.

With `x, _, y = forward(n)`, the compiler checks distinct mutable locals
and exact types before emitting the call. The old values remain available
to arguments until the result block is ready. Both forms share the same
copy logic. Diagnostics number mismatched results starting at one.
In edition 0.9 the same layout also represents a first-class product.
Each component starts at the next four-byte boundary. A product parameter
is one aggregate, while an ordered result list retains its ABI boundaries.
The interface encodes a nested product as an ordered list of child type
indices. Type identity follows the components, including nominal identities
within them. Projection indices are decimal and start at zero.

The initializer walk keeps unfinished components in unpublished local
rows. The shape join walks the type pair on the paged scratch stack.
Missing payloads require evidence from a peer. Bare integers wait until
all peers have contributed before defaulting to i32. Array dimensions
are recovered after payload inference reuses that stack.

The constant evaluator represents an aggregate by its type and the first
row of an immutable child vector. A zero vector supplies implicit zeroes.
Tagged values store the discriminant before the optional payload. The
operator stack suspends constructors, subscripts, calls and match arms.
Word 1460 links payload bindings for the current evaluation. Lookup checks
the lexical call frame before exposing a binding. Word 1464 protects the
initializer's pending parents while the shape walker uses column 92.
Type rows start at four so the transient magnitude tags two and three
cannot alias a named record.

A scalar projection of a literal evaluates components in source order.
Wasm `drop` removes each discarded word, including both words of a wide
component. The retained literal keeps its own magnitude for range checking.
Nested aggregate paths can use ordinary frame storage and checked indexing.
A typed unpacking position requires identity even when the same two scalar
types permit a lossless conversion on assignment.

Private calls use the same temporary offset or area32 output storage as
other aggregate results. The [area32 interface](ABI.md#interface-version-2)
preserves result boundaries across units. No fixed result count is
reserved. Layout, available frame space and engine limits still apply.

## Lossless structural conversion in 0.9

`LEX.lossless` checks every component before either evaluator converts
a stored value. A product preserves its arity, an array preserves its
length and a standard sum preserves its family. Distinct nominal owners
cannot substitute for each other. Neither the selected tag nor a small
sample value justifies narrowing.

`FOLD.converted` builds immutable rows for changed subtrees. Aliases
keep their original rows. An implicit zero array stays compact.
`SHAPE.adaptPath` writes disjoint frame storage. Each active layout level
uses a source address, a destination address and a scratch local.
An array emits one loop using the source and destination strides.
A tagged value copies only its active payload into cleared storage.
The traversal stack grows with type depth. Runtime work scales with
the bytes copied. No conversion is needed on an exact path.

## Fixed arrays

[PCKD](../../compiler/frontend/packed.tw) reads dimensions into paged
scratch storage and interns each pair of element ID and positive count
from the inside out. Shape IDs descend from the largest signed i32,
while record and field IDs grow upward in separate columns. A field can
introduce a shape without breaking the consecutive field list.
`[2][3]i32` contains two rows of three words. It cannot be assigned to
`[3][2]i32`. A record containing an array anywhere in its fields lives
in memory, as does every record binding in a `frames` program.

Paths can alternate fields and indices. A plain decimal or named
constant is checked against a fixed dimension at compile time. A computed
index suspends the path on three rows of the growable operator stack.
The partial address stays below the index on the Wasm stack, even when
the index reads the same array. Check each dimension before starting the
next one. Compound assignments retain the address and old scalar across
the RHS, then use ordinary binary arithmetic and checked storage. Each aggregate binding
has a destination address, a working address and a transfer cursor.
The saved destination survives reads from the same binding on the right.
`.len` selects the current dimension and remains read-only.

[VALUE](../../compiler/frontend/values.tw) walks literals using a stack
of type and child positions in column 92. A declaration writes directly
into fresh storage. A replacement literal uses a temporary frame until
every component has been evaluated. A same-type path copy can use a
forward loop because subobjects of the same type are identical or
disjoint. Recursive record definitions and overlapping slices are outside
this model. Empty array literals clear the selected range in a loop.
At a flat call boundary each i32 leaf is still passed separately.
Typed aggregates take the private area32 path.

## Local slices

[SLICE](../../compiler/frontend/slices.tw) interns a zero outer count in
the array table to identify a slice `[]T`. Fixed arrays require a positive
count. Local bindings and private parameters share this shape. Three Wasm
locals hold the base, a temporary path address and the element count.
The descriptor is immutable. Requiring a visible owner and forbidding
escape gives every borrow a lifetime within the owner's scope.

A new slice refers to storage already in scope. A private framed call
places its own storage above the caller's live data. Each forwarded
borrow therefore ends before its source frame can be released, even
under recursion. An unframed call lacks that separation. No lifetime
table or reference count is needed. This rule covers typed accesses
only. Raw memory operations can still alias the same bytes.

Subranges check both unsigned endpoints before scaling the lower bound.
The owner's checked frame extent bounds the multiplication. SHAPE uses
the runtime count for the outer index and ordinary fixed layout for
nested fields and dimensions. A slice saves the current frame cursor
for scope exit without reclaiming any owner storage. Byte strings use
the same descriptor. A counting pass validates escapes before reservation,
then a second pass packs up to four bytes per emitted store. The source
may span any number of refills. String length affects generated code
and frame size, with no compiler-side buffer proportional to length.

Array and slice loops reuse the existing path load and copy operations.
A paired loop exposes its existing counter as an immutable binding.
A range saves its upper bound and a raw view loop snapshots both words.
All forms share the increment, continue and break paths.

## Checked bootstrap layout

| Value | Local slots | Stored payload in bytes |
| --- | --- | --- |
| bool, i8, u8 | 1 | 1 |
| i16, u16 | 1 | 2 |
| i32, u32 | 1 | 4 |
| i64, u64 | 2 | 8 |
| Byte view | 2 | 8 for the descriptor, excluding the referenced bytes |
| Unframed i32 record without arrays | One per scalar leaf | Checked sum of field sizes |
| Memory-backed record | 3 temporaries | Checked sum of field sizes |
| Fixed array | 3 temporaries | Count times element stride |

`localSlots` counts binding slots. `storage` gives the payload width.
`layoutBytes` keeps a scalar in a four-byte call slot and an aggregate
at its payload size. Round each area32 argument up to a word. [Packed aggregates](../language/TurboWAT-0.8.md#packed-storage)
use memory even without arrays. Paths retain the byte remainder alongside
the word offset. PCKD handles unaligned byte and halfword operations.

The compiler multiplies count by stride with checked shifts and additions.
A doubling or addition that would exceed signed byte addressing fails
before the operation. `reserveFrame` checks the remaining
space before advancing the aligned cursor. Literal replacements use
the same allocator for scratch space. In the default mode `useRawMemory`
records the mutual exclusion between arrays and raw memory.
With default memory the last i32 starts at 131,068. A further word fails with error 27.

## Frame ownership

Put `frames` after the optional [memory declaration](MEMORY.md) in a closed
module, before any structure declarations. The table shows default sizes.
See [the recursive example](../../examples/frames.tw). The directive is
contextual. Existing programs can still use that spelling as an identifier.

| Physical bytes | Owner | Addressing |
| --- | --- | --- |
| 0 through 65,535 | Live aggregates and replacement scratch | Function base plus a checked offset |
| 65,536 through 131,071 | Raw data and views | Program addresses 0 through 65,535 |

A host writes input at physical byte 65,536 plus the program offset. Raw
loads, stores and view reads use a Wasm memory immediate of 65,536. This
keeps the effective address check intact even for a negative i32 address.
Views must fit entirely in the current raw region. The existing resident filter
adapters expect their headers at physical address zero and use the
default mode.

With ordinary `frames` the single export comes last and starts at base zero. A private
function receives the caller's first free byte as a hidden trailing i32.
This uses one parameter and one local slot. The compiler publishes a private
signature before parsing its body so a direct self-call is legal. Calls to
later definitions, mutual recursion and recursive exported entries remain
unsupported. Imports and definitions following the export fail with error 28.

The compiler tracks the live byte count at 920. Word 916 identifies the
base parameter or the entry. The caller includes storage being initialized
and any live assignment scratch when passing the next base. A private
allocation checks the base against the remaining page capacity before
writing. A known oversized frame fails compilation with error 27. Dynamic
exhaustion traps. The target's own call stack is a separate resource and
may run out first, especially when calls allocate small or empty arrays.

At block exit the compiler rewinds to the first departing memory binding. Replacement
scratch is released immediately after the copy. A return or trap leaves
no global cursor to reset. Released bytes can be overwritten and are not
cleared. The tests cover independent Wasm instances, a second call after a
trap, both native targets and a sentinel across the raw page.
[Cross-unit calls](MEMORY.md#cross-unit-value-abi-v1) currently use
separate unframed memories and an explicit interface on Node.

## Measurements

See [current storage measurements](STORAGE.md#measurements).

Compared with b72da58, frame support grew frontend Wasm from 16,169 to
16,836 bytes and the DOS compiler image from 25,126 to 26,055 bytes.
The process grew from 21,248 to 21,792 bytes. Compiler stack use stayed
at 476, 448 and 392 bytes for points, rectangle and views. Compiling the
recursive example used 420 bytes.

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
now exercises 100-field records and 64-level paths on both hosts.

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
3. Extend frame ownership to cross-unit calls and host reentry. Preserve
   disjoint lifetimes, trap recovery and checked raw access.
4. Carry static receiver resolution and value semantics through native
   cross-unit area calls. Preserve tests for returned copies, incompatible
   types and receivers with side effects.

At each step compare Wasm, 8086 and x86-64 results, code size, peak live
storage and DOS process size. Keep the general model independent of the
current storage implementation. A capacity error should identify the exhausted
resource separately from an invalid program.
