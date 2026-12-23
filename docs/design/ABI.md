# TurboWAT ABI v1 · review draft

**Decision proposed for separately compiled functions.** Keep direct scalar
calls. Give every by-value signature in the bootstrap type set a portable
fallback with two offsets and one status word. Choose the physical form
when publishing the interface. An optimizer may change it behind that
boundary. A consumer never has to guess a size threshold.

**Status.** The compiler currently flattens source arguments and emits
one physical i32 result. For [private aggregate results](TYPES.md#private-aggregate-results)
that word is a temporary offset into the same memory. It cannot cross
an interface. [Generated direct32 interfaces](#generated-direct32-interfaces)
are available on the Node host. The [Node value bridge](MEMORY.md#cross-unit-value-abi-v1)
supports explicit maps, private copies and a leading result destination.
The [worked example](#worked-example) uses that bridge with handwritten
wrappers. This draft does not change existing binaries, introduce syntax
or freeze a metadata encoding.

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
Until this works, keep the existing restrictions on framed exports and
imports. Reentry tests must include A calling B calling A, exhaustion,
a trap and a subsequent successful call on the same instances.

## Borrowing and optimization

The portable baseline accepts owned values. Scoped borrows are a future
source feature. A shared borrow permits reads for its lifetime. An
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
changes. The current compiler has positional arguments only. Labels,
defaults, Memory64, area calls and custom sections remain outside this
format.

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
2. Extend private record and array returns to generated area calls. Exercise aliasing,
   a trap during result construction, nested calls and one-word-short
   storage. Compare the generated layout with the handwritten probe.
3. Generate separate-unit wrappers. Check growth, reentry, repeated calls,
   cleanup and cross-unit exhaustion. Bind multiple results together.
4. Compare direct and area calls for a point, a polygon and a scene.
   Measure code bytes, caller and callee peak storage, copies, stack depth
   and time. Measure compiler RAM and disk traffic separately. Use those
   results to tune private lowering.
5. Add foreign and optional feature adapters only with independent
   conformance tests. Keep the [Wasm core specification](https://www.w3.org/TR/wasm-core/)
   and target ABI documents as the physical references.

Current [Node tests](../../tests/memory.test.js) check the manual bridge,
including a one-word-short reservation and a mismatched nominal type.
The [toolchain test](../../tests/test_toolchain.py) compiles a handwritten
same-memory call with both compiler hosts and runs it on Wasm, 8086 and
x86-64. Its vertex straddles the 64 KiB boundary. It exercises the physical
layout only. Source tuple returns, automatic rollback and standalone
native interface verification are still milestones.
