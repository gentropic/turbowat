# TurboWAT ABI v1 · review draft

**Decision proposed for separately compiled functions.** Keep direct scalar
calls. Give every by-value signature in the bootstrap type set a portable
fallback with two offsets and one status word. Choose the physical form
when publishing the interface. An optimizer may change it behind that
boundary. A consumer never has to guess a size threshold.

**Status.** By default the compiler flattens source arguments and emits
one physical i32 result. For [private aggregate results](TYPES.md#private-aggregate-results)
that word is a temporary offset into the same memory. It cannot cross
an interface. [Generated direct32 interfaces](#generated-direct32-interfaces)
are available on the Node host. The [Node value bridge](MEMORY.md#cross-unit-value-abi-v1)
supports explicit maps, private copies and a leading result destination.
The [worked example](#worked-example) uses that bridge with handwritten
wrappers. [Generated area32](#generated-cross-unit-area32) uses typed
entries and a separate-memory bridge on Node. The encoding is experimental.

The [component example](#one-function-two-boundaries) runs a handwritten
`area32` function through a synchronous Canonical ABI adapter. This is
an interoperability test. The compiler still emits core Wasm.

## What a call promises

1. Resolve the declaration and receiver statically. Evaluate the receiver
   once, then supplied arguments once in source order. Apply the
   [0.8 rules](../language/TurboWAT-0.8.md#5-calls-and-interfaces) for
   names and constant defaults. Neither travels as a runtime dictionary.
2. Capture each by-value argument at its evaluation point, before later
   effects can change it. Passing the same value twice gives two
   independent values. The callee can mutate its private copies.
3. Compute all results in declaration order. On a normal return, perform
   pending cleanup, then publish results together. An early return uses
   the same path. Require the exact result count, order and types.
4. A failed call does not commit its staged result to a source destination.
   This guarantee covers result assignment only. Earlier effects, writes
   through permitted references and external I/O can remain visible.

For example, in `p = move(p, dx)` the input is the old point. If the
callee traps halfway through, the caller must never observe half a new
point from the assignment. For `f(p, change_p())`, delaying the first
snapshot until after the second argument is generally incorrect.

## Physical forms

The first portable profile uses one private wasm32 memory, i32 leaves,
positive fixed array lengths and acyclic nominal records. All data words
are little-endian and four-byte aligned. Use the same [checked layouts](TYPES.md#checked-bootstrap-layout)
in locals, argument areas and result areas. Internal type IDs stay local.

| Form | Public Wasm signature | Selection |
| --- | --- | --- |
| `direct32` | One i32 per scalar leaf, one i32 value returned | Default for all-scalar arguments with one scalar result. Explicit opt-in for flattening aggregate arguments. |
| `area32` | `(out: i32, args: i32) -> i32` | Default for any aggregate argument, aggregate result, zero results or several results. Also available for long scalar lists. |

A published `direct32` signature includes its exact leaf order. The
return word is data, including zero and negative values. A one-field
record stays distinct from an i32. There is no special two-word, eight-word
or register-count limit in the language. If direct lowering exceeds an
engine limit, offer an area entry or build an adapter where possible.
Never silently reinterpret an already published symbol.

For `area32`, **out comes first**. Both arguments are unsigned byte offsets
into the memory of the instance executing that side of the call. No host
pointer, segment value, header, length or frame cursor crosses this
boundary. The declaration supplies both sizes.

- Pack the input tuple by parameter order and the output tuple by result
  order. Recursively place record fields in declaration order and array
  elements in increasing index order. Each tuple begins at offset zero
  relative to its own base. No padding is needed for i32 leaves.
- Pass zero for an empty tuple and ignore that offset. For nonempty
  tuples, address zero is usable. Check alignment and the whole extent
  before access. Require `base <= capacity` and `size <= capacity - base`
  using arithmetic wide enough to represent the exclusive end, including
  4 GiB. Check products and sums before truncating. Report layout,
  available storage and target addressing failures separately.
- The callee gets disjoint, private input and output ranges. It may write
  its inputs. On success it must initialize every output word. Status
  zero commits the output. A nonzero status denotes failed delivery and
  commits nothing. Propagate the failure or trap at a source boundary.
  A normal application error belongs in the declared results. A trap
  has no status word.
- A raw wrapper may have written partial output before failing. The
  caller or bridge owns staging. Raw callers that need atomic assignment
  must use staging too. No concurrent publication guarantee is implied.

The portable form works with the bootstrap single-result instruction
subset. A later multivalue profile can expose ordered Wasm results directly.
It needs a distinct declared signature, feature negotiation and wrappers
for single-result consumers. In particular `(i32, i32) -> i32` alone
cannot distinguish adding two numbers from writing a result tuple.

## Worked example

Proposed logical signature, using the types in [polygons.tw](../../examples/polygons.tw):

~~~text
fn probe(scene: [100]Polygon, delta: i32) -> (i32, i32)
~~~

A vector occupies 8 bytes. A polygon has 16 vectors followed by a count,
so its stride is 132 bytes. The scene has 3,300 words. Adding delta
makes 3,301 input words.

| Relative range in bytes | Meaning |
| --- | --- |
| args [0, 13200) | Scene |
| args [452, 460) | Vertex 7 of polygon 3, at 3 × 132 + 7 × 8 |
| args [13200, 13204) | Delta |
| out [0, 4), [4, 8) | Adjusted x and original y |

Run `node examples/abi/link.js`. The [caller](../../examples/abi/main.tw)
uses out 16 and args 64. The [bridge fixture](../../examples/abi/link.js)
uses two explicit record descriptors for the tuples. It reserves exactly
13,212 bytes in the other instance, with out 0 and args 8. The
[callee](../../examples/abi/probe.tw) deliberately overwrites its input x.
Delta 5 yields status 0, x 24 and y 23. The original x remains 19.

The two offsets bound the width of the physical call. **The bytes still
have to live somewhere.** This separate-memory example needs 13,212
bytes of callee scratch in addition to the caller's storage. The current
bridge copies 13,204 bytes in and 8 out on success, and clears the staged
output first. A 48 KiB machine being able to compile a program says
nothing about having room to run it.

## Generated private area32 calls

Run `node tw.js run examples/abi/scene.tw 5`. The compiler generates
both sides of the [scene call](../../examples/abi/scene.tw). Its result
is a two-field record with the same physical layout as the handwritten
probe's output. The program prints 2442, computed as 24 × 100 + 23 + 19.
The last term reads the original vertex after the callee mutates its copy.

Use `frames area32` or `frames 26420 area32` before type declarations.
This experimental switch defaults private functions in a wasm32
module to the two-offset form, including scalar helpers. An ordinary
final export keeps its direct signature. Memory64 rejects this directive.
Ordinary `frames` retains the existing calling convention.

| Frame bytes, exclusive end | Scene example |
| --- | --- |
| 0–13200 | Caller's original scene |
| 13200–13208 | Local receiving the returned vector |
| 13208–13216 | Staged result, first physical argument |
| 13216–26416 | Private scene snapshot, start of second physical argument |
| 26416–26420 | Delta, last input word |

The caller reserves output followed by the entire input tuple above
live storage. The expression stack saves the prior frame mark and packing
cursor on entry. Capture arguments in evaluation order. Copy paths and
zero-fill empty arrays with loops. Nested calls reserve space above the
outer tuple, and their results are consumed before that space is reused.

The callee uses the input offset as its frame base. Bind aggregate
parameters directly to their mutable snapshots and load scalar parameters
into locals. Locals needing storage begin after the inputs. With no
arguments, pass zero and derive the first free byte from the output end.
These placement guarantees are private to the generated pair. A foreign
caller cannot invoke it safely with arbitrary disjoint ranges.

The callee writes the completed value to the staged result and returns
zero. A nonzero status traps before consumption. The caller restores its
compile-time frame mark, then loads or copies the result before any later
call. No global runtime cursor needs resetting on a trap. Static frame
overflow fails with diagnostic 27. A dynamic base that leaves too little
space traps at runtime. The [toolchain tests](../../tests/test_toolchain.py)
check the ranges above, a one-word shortage, recursion, nested calls and
preservation of the destination on a trap.

## Mixed private calls

In a framed wasm32 module, put `direct32` or `area32` between `fn` and
the private function name to override the module default. A bare
`frames` defaults to direct calls and `frames area32` defaults to area
calls. The declaration fixes all calls to that helper, including
recursive calls. A function named `area32` or `direct32` followed by an opening
parenthesis keeps its original meaning.

~~~text
fn direct32 offset(n:i32) -> Point { return Point { x:n, y:0 } }
fn area32 probe(scene:[100]Polygon, d:Point) -> Point {
    return shift(scene[3].vertices[7],d)
}
~~~

Run `node tw.js run examples/abi/mixed.tw 5` for the
[complete example](../../examples/abi/mixed.tw). In
`score(probe(scene,offset(n)))` the caller reserves the area for
`probe`, snapshots the scene and evaluates `offset` with direct arguments.
It copies that helper's returned point into the remaining input space.
On return from `probe` it loads the two result words as direct arguments
to `score`. Each conversion finishes before another call can reuse
temporary storage.

Private direct calls retain their trailing frame base and can return a
temporary offset. They can still exceed an engine's parameter limit if
given a wide input. The overrides leave imports, exports and interface
formats unchanged. An exported area entry still uses `export area32 fn`.

## Automatic private calls

Use `frames auto` to let the compiler select a convention per private
function in a wasm32 module. An optional frame size comes first, as in
`frames 4096 auto`. Use `frames area32 auto` when the module also needs
area imports or exports. Published signatures follow the same rules
as without `auto`. Explicit `fn direct32` and `fn area32` choices win.
Memory64 rejects automatic selection with diagnostic 29.

In [auto.tw](../../examples/abi/auto.tw), the compiler passes the small
point helpers' inputs directly and packs the line and delta for `update`.
The decision is made after reading the result type and before compiling
the body, so self-calls use the same signature. The compiler never needs
to reread the source or flatten a large argument just to price it.

The [size estimate](ABI-BENCH.md#automatic-selection) assumes one call
site and checks the declared frame partition. It cannot see other live
caller locals, later calls or recursion depth. Static allocation checks
and runtime guards still apply. If a program needs the space consumed
by a staged tuple, try a direct override on a helper whose flattened
signature fits the target, or increase the frame partition.

## Generated cross-unit area32

Run `node examples/abi/area.js`. The [client](../../examples/abi/client.tw)
and [provider](../../examples/abi/geometry.tw) compile separately.
Both use `frames area32`. Import declarations in this mode select
area32, including scalar calls. The provider explicitly publishes
`export area32 fn probe(scene:[100]Polygon, delta:i32) -> Vector`.
Multiple such exports may precede an optional final direct export.
Edition 0.9 permits private helpers after that last export. They use
ordinary frame arguments. An internal call cannot reenter the direct
entry, which starts at frame zero.
The caller uses the local alias `sample`. The result is again 2442.

The generated entries use a contiguous, output-first frame. On entry
the provider checks alignment, output extent and input placement. With
nonempty input, `args == out + outputBytes`. With empty input, `args == 0`.
The parameter prologue checks the input extent before running the body.
These offsets are physical addresses in the frame partition. The raw
data origin is never added. Direct use of the Wasm export requires the
caller to manage the frame and its lifetime.

The Node [linker](../../compiler/link.js) builds a transfer function per
import from checked signatures. The caller's outgoing tuple sits above
its live data. Save its exclusive end as the first free byte for callbacks.
Reserve the target tuple above any suspended calls in the other memory,
copy inputs, clear the staged output and invoke with target offsets.
Copy the result back only on zero status. Reacquire both memory views
after the call and restore both cursors in `finally`. Reentry must use
an area entry because the direct entry starts at zero.

In the example the client uses 26,420 frame bytes. The provider uses
13,212 more in its own memory. Each call copies 13,204 bytes across
the boundary and eight back. Additional callee locals can require more
frame storage. The linker checks the minimum tuple size up front.
Recursion and local storage remain subject to runtime checks.

### Interface version 2

An area import or export normally selects `tw.interface/2.0`. The sidecar declares
`frameBytes` and each symbol carries its own `form`, logical parameter
IDs, single result type ID and physical arity. The verifier derives byte
counts from the type graph, checks the partition against initial memory
and compares the result as well as the arguments across every edge.
An area import or export with multiple results selects `tw.interface/2.1`
for its unit. That symbol carries `results`, an ordered array of at least
two type IDs, in place of `result`. Single results keep their old encoding.
The bridge copies one output block with components laid out consecutively.
Check the count and each type before linking, even for equal byte totals.
Calling forms must agree even when both core signatures are identical.
Direct-only units retain version 1. Typed native links use these same
checks before emission. A raw near link without sidecars cannot supply
a cross-memory bridge.

### Tagged enum interfaces

Use area32 for public enum parameters and results, including nested uses.
A little-endian 32-bit tag at byte zero is the zero-based declaration index.
All payloads begin at byte four. Total size is four plus the maximum payload
size rounded up to a multiple of four. A payload-free enum occupies four
bytes. Constructors clear inactive bytes. Packed containers can place
an enum at an unaligned offset. Matching an unknown tag traps.

The Node sidecar uses `tw.interface/3.1` for graphs containing enums.
For example, `{"enum":"Choice","variants":[["Empty",null],["Value",0]]}`
distinguishes absence from an i32 payload. Both linkers compare enum name,
variant names and order, presence and transitive payload types. Reordering
variants changes the ABI even when the maximum payload size stays fixed.
Native export fingerprints include those distinctions.

### Structural options and results

Both use the tagged enum layout and travel by value through area32. The
reserved interface name `$Option` has `None` at tag 0 and `Some(T)` at
tag 1. The name `$Result` has `Ok(T)` at tag 0 and `Err(E)` at tag 1.
The dollar sign is outside the user identifier alphabet. Several instances
may share a reserved name. Match their full ordered payload graphs across
units. Existing named enums retain nominal identity. Neither propagation
nor cleanup adds an exception channel or changes the Wasm function type.

For `Result(void,E)`, `Ok` has no payload. Encode its missing child with
the ordinary nullary variant sentinel. `Ok(0)` has a different signature.

### Void function results

Public void functions retain the bootstrap ABI. Direct calls return a
zero i32 and area calls publish a zero word and return status as usual.
The frontend discards the physical word. Compiler type 1 denotes void
in the result position. Native TWI4 uses scalar tag 2 and the Node
sidecar uses `tw.interface/3.2` with a `void` entry. A direct-only unit
can have a zero frame partition. Both linkers reject an i32 declaration
paired with a void definition even though the physical widths agree.

### Integer interfaces (version 3)

Use `frames area32` and `export area32 fn` for public typed values.
Public direct32 value parameters and non-void results still require i32 leaves. A unit exposing
only i32 leaves outside enums keeps its previous encoding. A typed public graph without enums
selects `tw.interface/3.0` in the Node sidecar. Native TWMAKE writes
[TWI4 or TWI5](HOSTS.md#private-interface-and-limits) according to the source edition.
It retains TWI3 scalar tags and adds declaration locations outside the ABI.

Type ID zero still means i32. A sidecar scalar entry is its source name.
The native type entry contains word 4 followed by the scalar tag.

| Type | bool | u8 | i8 | u16 | i16 | u32 | u64 | i64 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tag | 1 | 8 | 9 | 16 | 17 | 32 | 64 | 65 |

Match the complete logical graph, including signedness, before linking.
Include scalar identity in export dependency keys. Changing u64 to i64
invalidates a caller even when the generated machine code is identical.

Fields and array elements use exact byte sizes. Round each top-level
argument and each result up to a four-byte boundary independently.
Wide integers occupy eight little-endian bytes, low word first.
In [readings.tw](../../examples/abi/readings.tw), the i64 field starts
at byte 1. The nine-byte record takes twelve bytes in the argument
area, so the u64 step starts at byte 12. [scaled.tw](../../examples/abi/scaled.tw)
calls both exports from a separate unit.

## Native area32 linking

For System V x86-64, each line of the input plan names a unit.
`MainProgram` loads MainProgram.WAS and MainProgram.WAS.twi.
`LongUnitName=LIB` and `"vendor/math.v1"=LIB` both select LIB.WAS
and its sidecar, which must identify the requested logical unit.
Use quotes around printable ASCII import names containing punctuation.
Only local stems made of letters, digits or underscores reach file I/O.
The last unit supplies run, even when names look numeric. The near
bootstrap retains its DOS filename grammar and raw streaming path.

The [provider](../../examples/abi/parts.tw) returns two integers. The
[caller](../../examples/abi/combine.tw) keeps an array live so the result
starts at byte 65,532. For input 40 the two words sum to 42. Build with
Node and a shell with binary-safe redirection such as Bash.
Both production link paths emit their own call adapters. For a GNU
reference image append `--gnu-reference` to either raw link command
and set `AS` and `LD` if those tools are outside PATH.

~~~sh
node tw.js build build/native
node tw.js compile examples/abi/parts.tw -o build/native/PARTS.WAS --unit PARTS
node tw.js compile examples/abi/combine.tw -o build/native/MAIN.WAS --unit MAIN
cd build/native
printf 'PARTS\nMAIN\n' | node ../../tools/link.js near.wasm 17 --typed > parts86.bin
printf 'PARTS\nMAIN\n' | node ../../tools/link.js x86_64.wasm --x86-64 > parts64.bin
printf 'PARTS\nMAIN\n' | node ../../tools/link.js x86_64.wasm --elf64 > parts
chmod +x parts
./parts 40
~~~

The raw images for a trusted host adapter measure 1,312 bytes on 8086
and 1,486 bytes on x86-64. The standalone 1,999-byte Linux executable
prints 42. It takes an optional decimal argument from -2147483648 through
4294967295 (default zero), prints the signed i32 result and exits zero.
Exit codes are 64 for usage, 70 for traps and 74 for write failures.
Linux maps code RX and zero-filled unit storage RW with a non-executable
stack. DOS MZ packaging for these graphs remains open.
The 48 KiB bootstrap budget applies
to the compiler process. It does not include the program's page mappings.

The [driver](../../tools/link.js) reads each unit and its sidecar once.
It checks the entire graph before resolving calls by provider and export
index. Put the unit exposing direct `run(i32) -> i32` last. Area calls
can refer to a later provider, including a callback to an active unit.
The bridges reserve a complete tuple above live frames in each memory,
clear provider output, copy inputs and publish only on status zero.
They restore cursors on return. A trap unwinds the whole invocation.
A new invocation resets the cursors. Direct calls in mixed graphs
switch memories and reject entry into a suspended area frame.

### 8086 host contract

The [near emitter](../../compiler/backend/near.tw) uses mode -32 only
for verified graphs with area interfaces. In this mode the write hook
returns import arity at -32, records a function definition at -33 and
identifies the imported target of the latest call site at -34. The
[Node plan writer](../../tools/area86.js) resolves names and records
used imports in first-call order. [APP86](../../compiler/backend/app86.tw)
emits the entry stub, transfer routine and one gate per used import,
then patches the near calls. The bootstrap and direct-only near links
retain the original shared-memory path and provider-first order.

The private plan uses little-endian 32-bit fields. A header gives the
body size, run offset, unit count and gate count. The near body is
followed by one frame size per unit. Each gate record gives caller
and provider indices, entry offset, total byte width and result width
(-1 for direct calls). Ordered pairs of call offset and gate index
follow until EOF. APP86 replaces each consumed caller index with its
gate offset, so it needs no separate symbol table. It checks record
extents, frame capacities, call opcodes and disjoint relocation sites.
It assumes trusted near bodies and independently checked interfaces.

The split-result example uses 945 bytes of body, 318 bytes of shared
code, 29 bytes of startup and one 20-byte area gate. Tests compare
the full image with the [GNU reference](../../runtime/dos/area86.s)
and check the returned value and both pages of every unit against the
Wasm graph. DOS overlay patching and loader assembly are separate.

Supply a near return address, input in DX:AX and two distinct 64 KiB
pages per unit. DS and ES select the final unit. Reserve six bytes per
unit at the bottom of SS in plan order, separate from the downward stack.
For each other unit write the low and high page segment words followed
by a cursor word. Entry installs the final page pair and clears all
cursors. Pages must be disjoint from each other, code and stack.
The runtime checks aligned byte offsets and counts frames in dwords,
so a full 128 KiB extent fits a word. Each transfer selects the owning
page even when DS and ES are nonadjacent. Success returns DX:AX with
DS and ES restored. INT 3 signals a trap. Code and gates must fit one
near code segment. Hosts must provide sufficient stack space.

### System V x86-64 host contract

The [emitter](../../compiler/backend/x86_64.tw) provides relocatable
objects to the [plan writer](../../tools/area64.js). After interface
validation it supplies numeric unit records, edges and object bytes to
[APP64](../../compiler/backend/app64.tw). This private format assumes
trusted emitter output. APP64 computes memory bases, lays out the code,
emits the gates and patches relocations. Internal calls remain relative. Each import starts with a five-byte jump to its gate.
The generated code and [GNU reference](../../runtime/area64.s) use R9 for the allocation base,
R11 for the trap unwind point and stack slots for frame cursors.

Pass the input in EDI and a pointer to zeroed storage in RSI. The linker
reports the required byte count on stderr. In plan order, each unit gets
an eight-byte header followed by its declared maximum pages. The final
four header bytes hold the number of pages grown since initialization.
Keep that storage between calls to preserve state. Entry validates each
growth count. After callbacks the caller reloads its live page count.
The sample needs 262,160 bytes. RAX returns the zero-extended i32 result
or 2^32 on a trap. The host supplies native stack space. Relative calls
must fit signed 32-bit displacements.

## Frames, recursion and reentry

| Participant | Owns | Release point |
| --- | --- | --- |
| Caller | Live source values, captured arguments and pending results | After commit or unwind |
| Same-memory wrapper | Disjoint ranges in a call frame, possibly lent by the caller | On return or unwind |
| Separate-memory bridge | Callee-side copies in the target instance | Restore that instance's previous cursor on every exit |
| Callee | Private locals, spill slots and nested call frames | At scope exit or unwind |

In one memory, reserve checked, aligned space above live data. The private
implementation may take the first free byte as a trailing argument as in
[frames](TYPES.md#frame-ownership). Public wrappers own the transition.
Do not expose that hidden argument or assume a reentered export starts
at zero. Each active callback needs a distinct reservation. Check the
native stack independently of linear memory.

Across memories, validate the caller ranges and reserve the complete
callee area before copying. Copy inputs before touching a possibly
overlapping caller destination. Call with **callee offsets**. Reacquire
memory views after growth or reentry, revalidate, copy successful results
and restore the cursor even on failure. The current manual bridge assumes
unframed physical offsets. A framed adapter must translate logical raw
addresses exactly once and keep its scratch disjoint from program frames.

For a trap that bypasses Wasm cleanup, a host wrapper must restore any
external cursor. Prefer a passed frame base where no such wrapper exists.
The generated bridge tests include A calling B calling A, exhaustion,
a trap and a subsequent successful call on the same instances.

## Borrowing and optimization

Private framed functions accept [read-only slices](TYPES.md#local-slices).
Direct calls pass two i32 words in order, the byte offset and element
count. The trailing frame argument is unchanged. In area32 the pair
occupies eight bytes aligned to four in the input area. Both forms
preserve the original element layout and copy no payload. Automatic
selection counts both words in the signature. Direct calls need no
additional frame storage for them. These internal offsets remain
32-bit even with memory64.

The portable public boundary still accepts owned values. For future
extensions, a shared borrow permits reads for its lifetime. An
exclusive borrow needs disjoint access. Neither may escape the owner,
survive an arena reset or cross an unverified callback. Prove those
conditions, use checked handles where specified, or reject the operation.
A raw offset carries no ownership proof. Do not transparently turn a
mutable cross-memory borrow into a copy with different alias semantics.

Private optimizations are valid only if the source observations agree.

| Candidate | Evidence required |
| --- | --- |
| Read the original input in place | Stable, read-only for the whole use, including later argument effects and reentry |
| Reuse a dead value's storage | No remaining observer or alias, including cleanup and failure paths |
| Write directly into a result destination | No conflicting input, no visible partial writes on failure and no observer before commit |
| Pass a small value in registers | Caller and callee agree, or a wrapper retains the published form |
| Tail call | All cleanup complete, compatible result delivery, no live borrow or argument into a discarded frame |

An unknown import can mutate shared state, grow memory, trap or reenter.
Assume those effects unless a trusted contract proves otherwise. Inlining
and whole-program specialization may remove wrappers on private edges.
Keep exported entry points stable.

## Generated direct32 interfaces

Run `node examples/direct/link.js` from the repository root. The two
units have no handwritten signature maps. In JavaScript,
`compileUnit(name, sourceBuffer, modules)` returns `{wasm, interface}`.
Pass a dictionary of those objects to [link](../../compiler/link.js).
Module keys must match the names used at compilation. A generated graph
requires a descriptor for every unit. Legacy graphs with explicit maps
still work separately.

For separate compilation on a Node host, build the same example with
the following commands. Use a shell with binary-safe redirection for the
last line, such as Bash.

~~~sh
node tw.js build build/direct
node tw.js compile examples/direct/pair.tw -o build/direct/PAIR.WAS --unit PAIR
node tw.js compile examples/direct/main.tw -o build/direct/MAIN.WAS --unit MAIN
cd build/direct
printf 'PAIR\nMAIN\n' | node ../../tools/link.js near.wasm 17 --typed > pair.bin
~~~

The near linker reads providers first. The 17 selects the read window
in bytes. The output is a raw 8086 image for the test harness. The
[host driver](../../tools/link.js) checks all units before feeding their
verified bytes to the [TurboWAT linker](../../compiler/backend/near.tw).
Use `--typed` to require sidecars even if all are missing. Without it,
finding any sidecar in a valid plan enables checking for the whole graph.
With none present, the original streaming build remains available.

### External format

`--unit PAIR` writes `PAIR.WAS.twi` alongside `PAIR.WAS`. The optional
serializer reads the frontend's retained signature, shape and source-span
[columns](STORAGE.md#record-interface) through STREAM after compilation.
It visits only public types and reads actual import names, export names,
function indices and physical arities from the emitted Wasm. No second
source parser is involved. Wasm bytes are identical with and without
the sidecar.

The experimental JSON format is `tw.interface/1.0`, form `direct32`.
It records the unit name, Wasm SHA-256, memory minimum and maximum,
a type table, imports and exports. Type zero is i32. An array stores
`count` and `element`. A record stores `record` and ordered pairs of
field name and type ID in `fields`. All child IDs must refer backward.
Signatures carry `fn`, `index`, positional `params`, flattened `arity`
and `result` (currently zero). Imports also carry the provider's `unit`.
The local function alias is irrelevant. All arguments pass by value.

At an import, local record declarations describe the expected types in
the provider's namespace. For example the two spellings of `Pair` in
the example describe `PAIR.Pair` on this edge. Compare names, ordered
fields and every dimension, independently of each table's numbering.
Source syntax for referring to types owned by a third unit remains open.
The verifier checks the physical Wasm type, declared memory and recomputed
argument width before binding. Renaming the caller's record alone leaves
the Wasm unchanged but produces `MAIN -> PAIR.sum argument 1: expected Other, got Pair`.

Treat Wasm and sidecar as one build product. The digest catches a
different binary. It cannot distinguish sources producing the same bytes
or authenticate a supplied description. Regenerate both after declaration
changes. Memory64, area calls and custom sections remain outside version 1.

Both direct and area interfaces include optional `sourceParams` metadata
parallel to `params`. Each entry holds a parameter name and, when present,
a signed i32 `default`. Source tools can compare these entries even when
the Wasm digest stays the same. The compiler resolves labels and inserts
constants from the declaration visible to the caller, including an explicit
import declaration. The binary linker checks the resulting positional types.
Relinking an existing caller leaves its embedded defaults intact.
When passing a scalar by area32, the caller writes every byte of each
argument word, including for omitted and reordered arguments. A bool
or narrow unsigned value is zero-extended. A narrow signed value is
sign-extended. Packed fields inside an aggregate keep their own widths.
The receiver can validate a full word even when the frame was reused.

### Host costs

For the example, the provider and caller occupy 86 and 110 Wasm bytes,
their sidecars take 312 and 382 bytes and the linked image uses 92 bytes.
The Node build holds the checked graph in memory. Type traversal uses
explicit work lists, with one table entry per reachable type and no
expansion per array element. The DOS compiler and bare near linker have
no sidecar reader or writer. Their bootstrap images and RAM budgets
are unchanged. A portable streaming encoding and small-host verification
remain open.

## Interface and compatibility

Proposed logical fields for `tw.interface`, also usable in an external
manifest. The byte encoding and section reader remain future work.

| Group | Required information |
| --- | --- |
| Identity | ABI major and minor, defining unit, external name, import or export |
| Source | Parameter order, names, defaults, value modes, ordered result list |
| Types | Qualified record names, ordered field names and types, array counts and element types |
| Physical | Form, offset width, memory contract, required features, exact Wasm function type and index |
| Layout | Checked sizes, alignment and offsets derived from the type graph |

At link time resolve the qualified symbol, check version and mandatory
features, compare nominal types and shapes, recompute layouts, then
compare the actual Wasm signature and memory contract. Reject cycles,
overflow, unknown mandatory features and contradictory descriptions.
Report the symbol, first conflicting field or dimension, expected type
and received type. Use sequential descriptors and disk-backed lookups
on small hosts. Avoid expanding an array into a metadata entry per leaf.

A major change requires an adapter or rejection. Accept an additive
minor change only when all required behavior is understood. A changed
form, reordered field or changed dimension requires relinking or an
explicit adapter. Track parameter names and defaults for source rebuilds.
A previously compiled positional call retains the old inserted constants.

Missing metadata permits ordinary Wasm execution. It cannot establish a
typed TurboWAT link. Require a matching external declaration or an explicit
raw binding. Stripping metadata after linking must preserve executable
behavior. Existing `passing: 'flat'` and address maps retain their current
meanings. Neither asserts conformance to this draft automatically.

## Interface decisions for area32

Choose the logical operation first. Choose the calling convention once
per published entry. A unit may expose several entries for one operation.
Keep the current `tw.interface/1.0` reader strict. Its unit-wide form and
single scalar result cannot describe mixed entries. Use a new version
before emitting those descriptors.

1. Keep one logical signature with qualified type identities, source
   names, ordered parameters and results, signedness and ownership modes.
   Map names explicitly across packages. Reject collisions after renaming.
   Importing [WIT](https://component-model.bytecodealliance.org/design/wit.html)
   should construct that same graph. Export only representable contracts.
   A variable-length list cannot silently replace a fixed array.
2. Reference the signature from each entry. Record the form, direction,
   memory, pointer width, required features and exact core function type.
   Preserve the original meaning of existing direct entries.
3. Walk the logical types once per layout plan. Share checked arithmetic,
   tuple traversal and copy operations. Let each convention choose field
   layout, flattened slots and indirect areas. Represent repeated elements
   by count and stride so planning space need not grow with array length.
4. Specify who reserves each area, how long it lives, how to release it
   and how to unwind on failure. Reuse storage only after the last consumer
   finishes. Keep transport failure distinct from an application error.
5. Make component packaging optional. A workstation can resolve WIT and
   generate adapters ahead of time. A small host needs only the selected
   core calls and the services actually imported by the program.

## One function, two boundaries

Consider `fn shift(p:Point, dx:i32) -> Point`. The [WIT world](../../examples/abi/shift.wit)
chooses signed 32-bit coordinates and delta. Core i32 alone cannot convey
that choice. For this example the two fields have identical layouts in
both conventions. Other types require their own layout checks.

| Boundary | Core signature on wasm32 | Result delivery |
| --- | --- | --- |
| TurboWAT area32 | `(out, args) -> status` | Caller stages eight bytes and commits on zero |
| Synchronous component export, lifted | `(x, y, dx) -> ptr` | Component runtime reads the record at the returned offset |
| Synchronous component import, lowered | `(x, y, dx, out) -> ()` | Core caller supplies the final output offset |

The [Canonical ABI flattening rules](https://github.com/WebAssembly/component-model/blob/main/design/mvp/CanonicalABI.md#flattening)
allow 16 flat parameters and one flat result for synchronous calls.
Here three input words fit and two output words require indirection.
These thresholds belong to this adapter. They impose no TurboWAT
source limit. The import row describes the reverse direction for future
work. The current example runs the export row.

Run `uv run examples/abi/component.py` with Node and uv. The
[driver](../../examples/abi/component.py) inserts the actual compiled
[shift.tw](../../examples/abi/shift.tw) into a [component](../../examples/abi/shift.wat)
and calls it using Wasmtime. The component type is written by hand to
match the WIT file. The driver does not parse WIT.

To inspect the boundary independently, run
`uv run examples/abi/component.py -o shift.component.wasm` and then
`jco wit shift.component.wasm`. Compare the world body with `shift.wit`.
The extracted package and world names are synthetic. A record declared
in the world corresponds to a type import here. Making it a top-level
type export instead runs in Wasmtime but fails WIT extraction.

For `shift({x:19, y:23}, 5)` the adapter writes 19, 23 and 5 at byte
offsets 8, 12 and 16. It calls `shift(0, 8)`. On nonzero status it traps.
On success it returns **address zero**, where the runtime reads 24 and
23. The two zeroes have different meanings. The host completes
`post_return` before calling again. The example also checks negative
coordinates, signed wraparound and preservation of the input.

The fixed 20-byte reservation works because the example owns its memory,
has no imports or callbacks in the TurboWAT core and runs synchronously.
A generated reentrant adapter needs separate live reservations. Never
publish a private function's temporary result address without proving
it survives lifting and cleanup. Dynamic values will also need allocation
and release contracts. Keep async lifetimes a separate implementation gate.

## Native and foreign boundaries

Every portable unit still has executable Wasm. A native backend may use
a private convention within its own code. Its adapter owns register
preservation, return locations, stack alignment and cleanup. Select a
native ABI by architecture, OS, data model and toolchain. See the
[existing raw entry contracts](MEMORY.md#target-contracts) before
changing any register assignment.

- **8086.** Keep linear offsets distinct from near and far pointers.
  Translate each access through the actual page mapping. Test a tuple
  spanning DS and ES, near-code capacity and stack exhaustion separately.
  A DOS C binding must specify compiler, memory model and cleanup rules.
- **C interoperability.** Start with fixed prototypes using explicit
  32-bit words and checked buffer adapters. Translate offsets using the
  owning memory and its current extent. Never cast a guest offset into a
  host pointer. For by-value C records, verify layout and native argument
  classification with an independently compiled C caller and callee.
  Select the applicable [System V AMD64](https://gitlab.com/x86-psABIs/x86-64-ABI),
  [Windows x64](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170)
  or [Arm](https://github.com/ARM-software/abi-aa) specification and
  platform supplements. No native C ABI is promised by this draft.
- **Callbacks.** Use a typed entry, bound instance and lifetime-managed
  context. Check reentry and trap translation. Reject stale handles.
- **SIMD and Memory64.** Require explicitly negotiated forms for exposed
  vectors or wide offsets. Private vectorization is independent of the
  public layout. Never truncate a wide address to select area32.
- **Variadics.** Prefer a typed slice or tagged argument sequence.
  Native C varargs need a target-specific adapter and promotion rules.

## Implementation gates

1. The Node host generates and checks direct interfaces before Wasm
   instantiation and 8086 linking. Port verification to the small host
   while retaining the existing bootstrap path.
2. Private area calls now cover records and arrays. Retain the scene
   layout and failure cases as checks when adding separate-unit adapters.
3. Preserve single and multiple result checks, callback lifetimes and
   failure semantics when packaging linked native graphs.
4. [Measured direct and area calls](ABI-BENCH.md) cover a point through
   a 100-polygon scene. The [selection sweep](ABI-BENCH.md#automatic-selection)
   covers one and three call sites. Check real workloads before changing defaults.
5. Add foreign and optional feature adapters only with independent
   conformance tests. Keep the [Wasm core specification](https://www.w3.org/TR/wasm-core/)
   and target ABI documents as the physical references.

Current [Node tests](../../tests/memory.test.js) check the manual bridge,
including a one-word-short reservation and a mismatched nominal type.
The [toolchain test](../../tests/test_toolchain.py) compiles a handwritten
same-memory call with both compiler hosts and runs it on Wasm, 8086 and
x86-64. Its vertex straddles the 64 KiB boundary. It exercises the physical
layout only. Separate graph tests compare each unit's memory against
Node after success and traps. Standalone native interface verification
remains a milestone.
