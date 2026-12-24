# TurboWAT compiler review

Reviewed at 4b00e3c on zero-gravitas. This is a baseline and a set of
recommendations. No compiler behavior changed as part of the review.

**Keep the streaming compiler and the Wasm boundary. Change the order
of the next work.** Before freezing a native host interface, give name
lookup a scalable backing store and separate host capability errors
from language diagnostics. Keep the first native host small enough to
run the existing compiler unchanged. A new parser, whole-program IR
or general assembler is unnecessary for those goals.

## Decisions and order

| Order | Change | Evidence required before moving on |
| --- | --- | --- |
| 1 | Index visible local names and record fields. Start with locals. | Match existing Wasm and diagnostic positions on Node and DOS. Demonstrate lower scratch traffic and subquadratic scaling on the probes below. Check collisions, scope exit, error rollback and shadowing rules. |
| 2 | Specify host services, typed artifacts and capability reporting. Separate logical unit names from file paths. | Run identical traces against Node and DOS. Distinguish host rejection from invalid source. Link a long logical name on x86-64 and keep DOS short filenames working. |
| 3 | Run a native compiler using those services. | Compile all eight units to identical Wasm from an installed kit without Node present. Check repeated invocations, errors, file failures and stable memory use. |
| 4 | Consolidate duplicated emitters and reduce measured overlay and copy costs. | Compare code size, stack, reads, traps and results on all supported modes. Keep small-host recovery green. |
| 5 | Complete independent linking, packaging and recovery. | Apply the separate installed-use, self-rebuild and seed-recovery tests in [HOSTS.md](HOSTS.md). |

The first two changes can proceed independently. Start native host experiments
early, but avoid committing the current scratch layout as a public ABI.
The gate generator in [the host plan](HOSTS.md#delivery-order) can proceed
independently of frontend work.

## Architecture and ownership

The eight [frontend units](../../compiler/frontend) compile directly
from maintained TurboWAT. STREAM handles input and patching. LEX handles
tokens, symbol lookup, layout and low-level emission. SHAPE covers type
declarations, paths, call selection and copying. CALL resolves chains and
emits calls. EXPR processes operator and argument stacks. VALUE constructs
and copies results. STMT manages scopes. MODULE publishes signatures and
writes sections. This split enables overlays and bootstrap compilation.
It also scatters decisions about a single value across several units.

* **Keep** source spans, iterative stacks, early signature publication for
  recursion, by-value aggregates, checked offsets and explicit ABI forms.
  Wasm remains a testable artifact between frontend and native generation.
  Single-pass emission still involves lookahead, random source reads,
  backpatches and a final section pass. A forward-only input device needs
  spooling or another source provider.
* **Separate semantic and physical decisions.** Record declared type,
  mutability, storage class, ABI and physical slot range explicitly.
  [STMT](../../compiler/frontend/statements.tw) currently reuses `fixed`
  for binding mode and type. [LEX](../../compiler/frontend/lexer.tw)
  uses 0 for i32 and 2 for a view. Several callers infer aggregates with
  `t>2`. Adding a scalar by assigning the next ID would misclassify it.
  Introduce shared type queries before adding widths. Keep their
  implementation near frequent consumers to avoid an overlay swap per query.
* **Document and constrain shared state.** Bytes 768–795 carry call
  lookahead, 916–956 include frame and path state, and column 104 changes
  meaning during finalization. [CALL](../../compiler/frontend/calls.tw)
  inspects a receiver path before [SHAPE](../../compiler/frontend/shapes.tw)
  emits it. Keep a single contract for the recognized path and its result.
  Test a path with a dynamic index, nested calls and a trap before and
  after refactoring. A lookup may inspect a receiver several times, but
  evaluation must still happen once.
* **Keep internal and application links distinct.** The compiler units
  share one workspace and two STREAM hooks. Ordinary area32 applications
  have independent memories. The [native graph linker](ABI.md#native-area32-linking)
  cannot host the compiler solely by linking the eight binaries as ordinary
  application units. Give the compiler a private, versioned workspace
  contract. Test random reads, short reads, prefix flushes, patches and
  record access separately from OS-specific file access.

## Data structures, scaling and memory

Two linear searches dominate the wide examples. `symbol` calls `lookup`
for each declaration, walking earlier physical slots, including unnamed
ones. `declareType` calls `lookupName` against all earlier fields to
reject duplicates. Building N distinct names in one scope or record
therefore makes roughly N(N−1)/2 comparisons. The field probe emits
82 Wasm bytes at every width. Output size does not explain the cost.

Node v24.15.0 on Windows x64, median milliseconds of seven in-process
compilations per cell following a warm-up. Each column uses a different
generated program. Scoped declarations use independent `if` blocks.
Function bodies return a constant. Nested calls use one identity function.

| Count | Live locals | Scoped locals | Fields | Functions | Nested calls |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 128 | 2.38 | 1.45 | 2.62 | 1.05 | 1.04 |
| 256 | 5.48 | 1.93 | 6.03 | 1.89 | 1.37 |
| 512 | 15.91 | 2.66 | 19.89 | 3.45 | 3.37 |
| 1,024 | 77.14 | 3.71 | 60.50 | 5.12 | 4.14 |

Across runs the 1,024-local case varied from about 50 to 77 ms. Use the
source analysis and repeatable I/O counts to prioritize, not a timing
threshold. Under emulated DOS 2, the same generators produced these byte
counts. Each Wasm output was compared with Node.

| Shape | Scratch reads at 32 / 64 / 128 | Seeks at 128 | Scratch peak at 128 | Code read at 128 |
| --- | ---: | ---: | ---: | ---: |
| Live locals | 64,143 / 258,831 / 1,041,424 | 8,426 | 32,512 | 3,288,470 |
| Scoped locals | 559 / 847 / 1,423 | 63 | 2,319 | 5,039,638 |
| Record fields | 76,047 / 282,895 / 1,089,807 | 9,034 | 33,536 | 125,543 |

Scoped locals sharply reduce scratch traffic while increasing code reads.
Recommending that programmers rewrite scopes would trade one cost for
another. Measure both. The [host baseline](HOSTS.md#baseline-at-6562e4d)
also found 46 transitions between MODULE and SHAPE in methods.tw. Test
batching parameter work across that boundary separately from indexing.

**Proposed lookup design.** Index only visible source names. Retain
source spans and confirm full byte equality on collisions. Maintain a
scope mark and undo each insertion on exit. Detect duplicates while
collecting a destructuring list, hide the list during its initializer
and commit all names together. Use the record identity in field keys.
Preserve field order and offsets outside the index. Keep a cheap scan for
small scopes if measurements justify it. Compare growable bucket chains
with a sorted, disk-backed index. Fixed bucket counts with unbounded
chains still degrade as the set grows.

The DOS row already uses all 128 bytes. Avoid adding a link by silently
widening every row. Compare a separate paged index with recycling columns
whose lifetimes provably do not overlap. Account for reads on insertion
and rollback. Test long shared prefixes and deliberate collisions.
Also profile array interning in SHAPE, duplicate imports in MODULE and
the scan of distinct physical arities in `finish`. Those are potential
quadratic cases found in source, not measured bottlenecks here.

**Memory accounting.** The DOS compiler consumes 22,352 of 23,504
process bytes, including a 1,024-byte stack. The 1,152-byte difference
is not a safe stack reduction target. Node allocates 256-word pages
per column on demand and keeps input, output body, prefix and final
concatenated bytes. Its 52,536 KiB peak RSS sample includes the engine.
Instrument live page counts, buffer growth and copies before choosing a
native allocation policy. Provide an in-memory store with spill support
and a small-host disk store behind identical operations. Avoid copying
an entire completed module merely to prepend sections when output can
be streamed. Retain checked reads and rollback on failure.

## Limits and error quality

| Boundary | Classification and action |
| --- | --- |
| 1,000 physical parameters | Node v24.15.0 accepted 1,000 plain scalar parameters. A framed private function with 999 plus a hidden base passed, while 1,000 plus the base produced only `Invalid Wasm`. At 1,001 plain parameters it failed too. `frames auto` passed all three probes. Move the 1,000 preference in `preferArea` to a named target policy. Report the logical and physical counts, selected form and engine rejection. Preserve validation and provide an independently verified path for target-valid artifacts. |
| Uppercase identifiers of one to eight characters | [tools/link.js](../../tools/link.js) applies the DOS plan rule even with `--x86-64`. Reproduced with `LongUnitName`. Map logical names to explicitly validated local files. Keep path validation independent from symbol grammar. |
| Two pages | The frozen bridge workspace, internal shared memory and 8086 near target have distinct contracts. An area graph on 8086 currently needs two fixed pages **per unit**. A two-unit application therefore needs 256 KiB of linear memory alone. The compiler's 48 KiB recovery target does not make that application fit. Plan a compact native mapping with explicit bounds and page-crossing tests before claiming small-machine operation. |
| Source and layout arithmetic | Signed i32 offsets, frame sizes and scratch seeks are implementation boundaries. Check products, additions, row addressing and output accounting before wrap. A Memory64 application declaration does not widen compiler internals. Keep the small-host representation while designing a wider storage interface. |
| Native code and stack | A 64 KiB near code segment and 16-bit stack are architectural constraints. The 16,382-slot checks bound individual frames and operands, not recursive stack growth. The low end of SS also holds area descriptors. Add stack budget checks at adapter boundaries and guard nested calls. A larger program needs segmentation or overlays. |
| Scratch, loaders and packaging | Host storage, DOS file offsets and real-mode layout are independent of source syntax. The MZ packer has a two-page resident convention. The 8086 emitters reject 16 initial pages, which would consume the entire real-mode address space. Check the complete load image before promising even 15. Keep the [memory matrix](MEMORY.md) target specific. |
| Source feature gaps | Views as general parameters, arbitrary expression receivers, typed constant expressions, general forward declarations and early returns are language and lowering work. Raising buffer sizes cannot implement them. |
| Tool options | The 8086 emitter recognizes explicit `-O0` and `-Os`, while the JS filter accepts only `-Oz` and `-O2` as explicit optimization strings. Decide which options are public and test consistent CLI behavior before duplicating it in TWMAKE. |

Distinguish a malformed module, an unsupported target feature, a host
engine refusal and exhausted resources. A boolean validator result alone
does not identify the cause. Preserve diagnostic code and byte position.
Include the tool, target, unit, phase, demand and available capacity when
known. Keep [LIMITS.md](../LIMITS.md) as the live register.

## Generated code and optimization

Code bytes followed by cumulative bytes written to the native stack
during one invocation. Inputs are 2 for points, 5 for scene and 20
otherwise. The stack figures count repeated writes, not maximum
depth or cycles. All 16 executions matched both the Wasm result and
the complete linear memory. The x86-64 column uses its current emitter.

| Input | Plain 8086 | 8086 -Oz | 8086 -O2 | x86-64 |
| --- | ---: | ---: | ---: | ---: |
| points | 1,748 / 1,310 | 758 / 1,408 | 1,416 / 750 | 1,052 / 2,244 |
| named | 1,286 / 680 | 634 / 566 | 995 / 400 | 874 / 1,204 |
| methods | 3,195 / 1,560 | 1,321 / 1,534 | 2,375 / 888 | 2,060 / 2,768 |
| scene | 2,349 / 350,626 | 1,055 / 416,652 | 1,785 / 191,890 | 1,470 / 635,044 |

Keep size and speed as separate policies. Dense 8086 helpers reduce
code size in all four cases but can add stack traffic. The scene is
the clearest reason to investigate bulk operations first. SHAPE emits
a loop per transfer with address calculation and bounds work inside it.
Measure transfer counts before attributing all writes to this loop.
Compare a checked contiguous copy or fill with the current lowering.
Split at actual page boundaries, preserve overlap semantics, traps and
evaluation order, and test empty, one-word, cross-page and failing cases.
Use proof of a complete valid range before moving any checks. Continue
to emit portable Wasm with an explicit fallback for small consumers.

For x86-64, try keeping the top operand in a register through short
arithmetic sequences before considering a global allocator. Flush at
calls, branch joins and observable traps. Compare code size and measured
stack traffic, then benchmark on hardware. For 8086, retain the current
literal folding and register reuse as a control. No emulated timing here
establishes native speed.

The [selection sweep](ABI-BENCH.md) reproduced the smaller Wasm form in
120/120 single-site and 103/120 three-site cases. Worst excess was 107
bytes for two three-word arrays at three sites. Preserve opt-in automatic
selection and explicit overrides. A workstation can optionally collect
call counts in a later pass. Public interfaces must stay stable.

## Maintenance and language readiness

A line comparison against the 965-line [8086 emitter](../../compiler/backend/i8086.tw)
found 963 matching lines in DOS, 892 in STREAM and 627 in NEAR
(Python `SequenceMatcher`, line sequences, autojunk disabled). The two
DOS differences replace INT 3 with process termination for explicit
traps. Other bounds paths also emit INT 3. Audit those paths separately
under the actual DOS adapter before promising a uniform exit code.
These counts measure maintenance overlap, not redundant bytes in a
single executable.

First parameterize trap emission and share the 8086 instruction logic.
Keep resident input, streamed input, relocation and packaging as distinct
adapters. Bootstrap a shared source unit through a declared interface
or build composition step with deterministic inputs. Avoid regenerating
one compiler source by patching another. Require byte parity on unchanged
paths, and differential tests for intentional differences. Document the
hook selectors in STREAM and NEAR separately, especially the different
row selection operations. Keep a machine-readable description of the
workspace map alongside any future native adapter.

| Upcoming feature | Foundation needed first |
| --- | --- |
| Wider integers, floats, SIMD and Memory64 | Separate logical kind, storage bytes, alignment, Wasm value types and ABI slots. Replace arity-only signature interning with ordered parameter and result types. Test equal arities with different types. |
| Views, arenas and ownership | Define provenance, lifetime, aliasing and escape rules independently of mutability. Test returned views of locals, callbacks, growth and scope exit. Keep aggregate value semantics by default. |
| Early returns, errors and cleanup | Centralize result staging and frame release. Test every exit through nested scopes and callbacks, including cleanup once and no publication on failure. |
| Methods and independent libraries | Keep static resolution and single evaluation. Version source dependencies separately from binary compatibility. A changed default can require caller rebuilds even if provider Wasm is identical. |
| WASI, WIT and additional targets | Keep platform imports behind adapters. Treat area32 as an internal TurboWAT convention. Specify foreign layouts and cleanup separately, starting with a narrow Preview 1 program and a WIT round trip. |

## Verification and remaining uncertainty

- Run `node tools/bench_review.js` for the scaling, signature, size and
  selection probes. Run `uv run --locked python tools/bench_review.py`
  for DOS scratch counts, byte comparison and native stack writes.
  See [DEVELOPMENT.md](../DEVELOPMENT.md) for prerequisites.
- Run `node --test tests/compiler.test.js tests/memory.test.js` and
  `uv run --locked python -m pytest -q`. The reviewed tree passed
  86 Node and 156 Python tests. Continue comparing V8 results
  with emulated native targets when changing the compiler.
- The review did not measure physical floppy latency, native execution
  speed on hardware, a complete workstation allocator breakdown or a
  new two-drive recovery. The large optional DOS stress run was not
  repeated. These remain distinct verification tasks. The [host
  migration plan](HOSTS.md) remains necessary even after the first
  native compiler runs.
