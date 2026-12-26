# Implementing TurboWAT 0.9

[Language draft](README.md) · [Observed gaps](GAPS.md) · [Acceptance cases](F-cases.md)

Deliver capabilities from source through standalone tooling. Implement production semantics in TurboWAT. Keep host tooling for orchestration, independent comparisons and fixtures. Build on the current frontend, TWMAKE and native emitters. Preserve existing consumers through explicit editions and interface versions.

## Current implementation

Put `edition 0.9` on the first non-comment line of a source file to opt in.
An omitted header or `edition 0.8` selects the existing grammar. The header
is part of the original input, so diagnostics keep the file's byte offsets
and TWMAKE fingerprints the choice. No host inserts or removes source
bytes. Unsupported versions fail with TW0044. A 0.9 error never retries
with the old grammar. See [the running example](../../../examples/edition09.tw).

| Area | Exercised | Still open |
| --- | --- | --- |
| Source | Newline and semicolon boundaries, comments, CRLF, parenthesized continuations, byte strings, decoded UTF-8 checks, integer bases, separators and suffixes. Invalid postfix dereferences report TW0048. | Project and driver selection, full token validation in all contexts, reference execution and the complete chapter F matrix. |
| Declarations | Forward type and constant dependencies, cycle diagnostics, function headers before bodies, later calls, mutual recursion, rejection of numeric intrinsic function names, ordinary identifiers named `private`, `namespace` and `scan`. | Unified declaration and shadowing checks across all kinds. Quoted imports still require signatures. |
| Arithmetic | Shared domain selection for constant and runtime expressions, explicit modular casts including exact literal magnitudes through u64, range checks on implicit scalar assignments and calls, contextual integer magnitudes through u64, scalar fields, array elements, variant payloads, typed match arms, product widening and [libwat arithmetic families](../../LIBWAT.md#integer-arithmetic-in-edition-09), narrow wrapping, checked signed division, mixed signed widths, boolean conditions, short circuit and eager logic. | Audit layout arithmetic across the compiler and runtime. Check every conversion against the declared target profile. |
| Values | Shared inference for option and result constructors in constant arrays, local arrays and matches, including arrays split across arms. Repeated discards, matches in conditions, assignments, arguments and arithmetic. | Unconstrained payloads require annotations. Generics remain open. See the structural conversion rules below. |
| Products | Structural types, literals, projections on literals, bindings and calls, assignment, copies, exact typed destructuring and forwarding. Nested products, arrays and optional payloads contribute evidence to match inference. | Standalone record and array literal projections still have gaps. |
| Calls and constants | [Product and default example](../../../examples/products09.tw), keyword-only arguments, source signatures in generated bindings, cache invalidation, scalar and aggregate `comptime fn`, `comptime(expr)` and constant matches. Native TWMAKE binds exported evaluators and reports dependency chains. | Cross-edition evaluator interfaces remain open. |
| Wide memory | Unaligned `load64` and `store64` on Wasm and x86-64, including a store with no matching load. | Additional native targets. |
| Errors | [Recovery cases](../../../tests/recovery09.test.js) cover lazy `orelse` with value, return and loop exits, `catch`, translation, cleanup, assignment and propagation. | Embedded handlers support void calls followed by return. Put handlers needing local declarations or control flow on bindings, simple assignments or call statements. |
| Array safety | Reject implicit zero fill of results and enums, including nested fields. Protect arrays during shared slice bindings and iteration. | Lexical scopes only. Last-use analysis, moves and exclusive loans remain open. |
| Local modules | Native entry discovery, aliases, qualified functions, methods, records, enums and constants, cached typed headers, generated bindings, provider-evaluated constants and defaults, nominal identities, cycle reports and cached dependency changes. | Project builds in the single-file driver and finer cache invalidation for unrelated data exports. |
| Native tools | Standalone compilation, execution and rebuilds, cached edition changes, failed-build preservation, 0.9 JSON and text diagnostics, mixed-edition linking through explicit imports. | Public interface edition negotiation, a measured bound on scratch traffic. |

### Scalar and aggregate evidence

[Language tests](../../../tests/edition09.test.js) exercise nested shapes in
both arm orders. Unsuffixed literals can take a type from another arm.
Explicit array element types must agree, even across arms. Scalar leaves
of product literals outside arrays can use a lossless common domain.
The [standalone compiler checks](../../../tests/test_compiler64.py) rebuild
an unchanged caller after the provider adds a keyword-only boundary, then
change the body of a constant function supplying a default. The same cached
project must first reject a positional argument, then change its output from
42 to 39 after the default changes.

The provider passes a tagged value into a constant function, matches it
and projects the default from the product result. The caller also projects
a runtime literal. The tests cover both arm orders, skipped traps, checked
indices, nested projections, and the difference between exact unpacking
and widening a result on return.

In an explicitly typed destination, an existing fixed array, product,
option or result may widen when every component fits, including inactive
payloads. Length, arity and the family of a sum must match. Records and
user-defined enums retain their nominal identity. Typed destructuring
checks exact component identity. A runtime subscript on a folded array
uses ordinary bounds checks. The evaluator still requires constant inputs.

[Independent probes](../../../tests/audit09/README.md) exercise nested
matches, call statements, provider-owned methods, deferred argument
capture and compile-time return lists. The outstanding cases in
[the probe list](../../../tests/audit09/probes.py) include literal
receivers, control-flow completion, 64-bit ranges and field loans.
The count refers to examples. Several describe the same language rule.

Relative to `4d9cf58`, these changes add 6,627 bytes of combined frontend
Wasm. The x86-64 emitter is unchanged. The previous native tools can
rebuild both programs to a fixed point on Windows and Linux. See the
[upgrade check](../../DEVELOPMENT.md#native-upgrade-check) for the
earlier section-count incompatibility.

Relative to `eb68754`, these changes add 9,532 bytes to the combined
frontend Wasm and 26 bytes to the x86-64 backend. The frontend total includes
a six-byte fix to flush the code section count before restoring the header
flag. The one-byte refill rebuild reproduces all frontend modules.

In the earlier round starting at `5cd15e7`, the combined frontend Wasm modules grew by 9,747 bytes
and the x86-64 backend module by 207 bytes. The constant evaluator accounts
for 4,006 bytes of the frontend increase. These are artifact sizes. Live
workspace and stack usage require separate measurements.

### Aggregate storage and recovery

For an area32 call the output precedes its arguments. A newly owned
binding may keep that output, including a successful payload four bytes
above its tag. A nested call can use an unpublished destination directly
only when its end is the current frame cursor. Otherwise the callee could
overwrite later fields or violate the contiguous argument layout. A return
of a named aggregate filling its variant can write the tag and payload
straight to the caller. Shorter variants still clear inactive bytes.

The 512-byte payload in the [frame regression](../../../tests/recovery09.test.js)
passes from producer through `try` and `catch` with 1,048 bytes of frame
space. This measures temporary storage for that program. It excludes the
compiler, runtime and other linear memory. Ordinary binding copies must
still be independent. Static returns on unframed targets keep separate
addresses so one call can index the result of another.

The legacy path reads declarations in their original order. The 0.9 path
indexes the data declaration region before functions. It follows type and
constant dependencies iteratively, borrowing function columns for the
name table, cursors and parent links. Each declaration is checked after
its dependencies. A back edge reports TW0050 at the reference. Imported
data arrives in dependency order from [typed headers](../../design/HOSTS.md#typed-headers).
The frontend then scans function signatures and skips balanced bodies before replaying the
function region. The second pass reuses the name chains. Column 116
reserves all function rows before it hosts named argument scratch. Word
1392 selects the edition, 1396 holds zero for legacy, one during collection
and the function count plus two during replay. Word 1432 carries a bare
integer's low word until reduction. Word 1436 distinguishes it from a
typed result at a binding. The x86-64 emitter links pending calls
through their unfilled displacement fields until the callee entry is known.

[Focused tests](../../../tests/edition09.test.js) compare one-byte and
512-byte refills and execute the resulting Wasm. The [native language
suite](../../../tests/test_compiler64.py) checks the same edition switches
on Windows and Linux and builds the TWBox echo and libwat bytes sources
under both editions. The dual-edition fixture keeps its explicit signatures.
The [standalone 0.9 command](../../../src/echo.tw) imports libwat directly.
The [project tests](../../../tests/test_compiler64.py) exercise alias
translation through three modules, same-shape nominal rejection, missing
imports, cycles and edits to both bodies and defaults.

[Storage reuse cases](../../../tests/reuse09.test.js) compare self-assignment,
error paths and loop-carried records with independent value copies.
[Iteration and products](../../../examples/iteration.tw) also run through
the standalone Windows and Linux tools.

* In 0.9, `for i,x in r.w` borrows the enclosing local through loop exit.
  Array paths, indexed rows, bounded slices, array literals, constants,
  calls and matches evaluate once. Each iteration copies its element.
  The loop keeps an owned result in the frame and releases it on exit.
  This covers arrays and slices. Text scalar iteration is separate.
* A simultaneous binding or assignment accepts a multi-result call or
  a comma-separated list with optional parentheses. In `a,b = b,a` all
  right-hand expressions evaluate left to right into unpublished locals.
  Copies to distinct mutable names follow the last successful check.
  Repeated discards still evaluate. Field and index destinations remain
  outside the 0.9 assignment rule.
* A final whole-value `_` arm matches the remaining valid enum tags.
  A wildcard after exhaustive coverage and arms following a wildcard
  are errors. The Wasm branch table retains a trap for invalid tags.
  The x64 emitter threads shared destinations through the output table
  and patches each slot when its arm starts.

## First delivery — editions and source boundaries

A developer can build old and new files side by side, get useful diagnostics for new syntax, switch editions in a cached build and recover the existing compiler unchanged. This delivery establishes an opt-in 0.9 parsing path. Report missing semantic features individually. Keep current projects on their recorded edition.

1. **Pin the inputs.** Put the [observed pairs](GAPS.md) in executable fixtures. Add CRLF, comments at EOF, multiline parameter lists, empty blocks, nested match arms, a newline after return, a split expression and a detached else. Pass a resolved edition from the driver and project map into each translation. Include it in cache keys, diagnostics and generated provider contracts. Reject unknown editions before parsing.
2. **Preserve boundaries.** Extend [source reads](../../../compiler/frontend/stream.tw) and [lexing](../../../compiler/frontend/lexer.tw) to retain whether trivia crossed a line, retaining original byte offsets and comment handling. Keep the historical skip path. Check stable results with one-byte and larger reads, including a split CRLF, `.*` and a split UTF-8 sequence.
3. **Use one separator rule.** Teach [module headers](../../../compiler/frontend/module.tw), [statements](../../../compiler/frontend/statements.tw) and expression parsing to share the current delimiter context. Let the enclosing parser decide when an item is complete. Reuse that rule when rereading defaults and finding a recovery point. Do not rewrite the source to insert bytes. Recognize `p.*` in place chains. Before reference types land, diagnose an invalid operand without silently interpreting multiplication.
4. **Exercise real clients.** Build a compatible libwat helper and TWBox client through both editions while leaving existing sources and bootstrap pins intact. Use a separate small new-edition client for semicolons and continuation. Test clean and warm builds with changed edition only, including a previously cached error. Confirm the diagnostic range in human and JSON output. A parse failure cannot trigger a legacy retry.
5. **Exit evidence.** Require C02's token boundaries, C22, the separator portions of C25 and C39, C44–46, and both current and new outcomes for each changed whitespace case. Check standalone Windows and Linux paths and compare generated Wasm for equivalent programs. Full C25 and C39 execute once references are available. Document that dependency. Rebuild the current compiler through its pinned path.

## Subsequent deliveries

Each row includes its consumer, a failure case and a measurable endpoint. The order follows dependencies. Library experiments may run earlier without defining unsupported language behaviour.

| Delivery | Integrated outcome | Evidence before claiming support |
| --- | --- | --- |
| Names and provider contracts | Generate interfaces from declarations, collect signatures before bodies, resolve local qualified imports offline and keep foreign imports explicit. Replace one handwritten libwat import list for a TWBox client. | Detect cycles, stale defaults, redirected receiver calls and same-shape nominal mismatches on clean and cached builds. Reproduce B1, then reject the collision consistently. |
| Scalar semantics and constants | Share one typed operation model across literal inference, folding, runtime lowering and diagnostics. Migrate a fixed-point kernel and allocator arithmetic using explicit range checks. | Exhaust byte pairs against a mathematical oracle. Cover mixed signs and widths, traps, skipped side effects, changed casts and allocator overflow. Compare emitted code and eliminated masks on both hosts. |
| Layout and binary calls | Compute one checked layout description for fields, arrays, variants and call areas. Give L1 distinct interface identity. Exercise packed input and a bit-field codec as real library clients. | Round-trip the seven-byte sample and eight-byte L1 sample. Preserve gaps, reject invalid ranges and mismatched layouts. Verify staged outputs across separate memories and trap before partial publication. Foreign layouts require independent ABI fixtures. |
| Values, calls and control flow | Complete products, arbitrary field order, match expressions, defaults and keyword-only calls. Exercise reordered effects through exported methods and a TWBox option parser. | Compare traces for success, failure in a later argument, failed conversion and early return. Preserve legacy default values and result order. Validate constant functions with independent runtime equivalents. |
| Storage, cleanup and text | Trace loans and moves through control flow and generated interfaces. Add checked handles, exclusive views, postfix dereference and conditional cleanup. Migrate `cat` and `wc` together with libwat. | Run full C25 and C39, return-origin failures, aliasing across deferred use, arena reset, pool reuse, UTF-8 split boundaries and exactly-once release on every structured exit. Bound scratch traffic for large control-flow graphs. |
| Generic library reuse | Infer and specialize reusable types and functions. Replace repeated library definitions only where this reduces source duplication. | Check constrained copying, invalid substitutions and cross-unit reuse. Report specialization count, emitted bytes and compilation memory. Require concrete clients before expanding to structural interfaces or runtime dispatch. |
| Capability and numerical coverage | Infer services, validate target features, implement numerical kernels and separate software fallback from hardware requirements. Keep binary adapters independently selectable. | Test signed zeros, reductions, first-trap order, stripped metadata and unsupported capability paths. Report scalar and accelerated costs. Keep optional concurrency and foreign extensions separately identified. |

## Release evidence

- For every delivery record accepted programs, rejection spans, runtime values, effect traces and the first trap. Compare meaningful cases in an independent Wasm engine and the relevant standalone native paths. Record skips as gaps.
- Keep a self-rebuild route available throughout. Compare like-for-like generations, then publish the edition map, exact trusted inputs and any bridge needed for recovery. Recheck [seed instructions](../../runbooks/SEED.md) when the bootstrap contract changes.
- Measure time, peak resident workspace, external scratch, passes, code size and dependencies. Add a regression beyond each removed fixed limit. Separate real host exhaustion from target representability and malformed input.
- Maintain a chapter-to-test map as features ship. A release identifies its supported profiles and open extensions. A successful parsing pass alone establishes no execution claim.
