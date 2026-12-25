# Language review questions

[TurboWAT 0.9](README.md) · Review draft

The chapters carry the rules. As each question closes, move its conclusions and useful counterexamples into the specification and tests.

## Settled direction

- B–A–C. [Predictable systems programming, recoverable Wasm, general-purpose libraries](01-charter.md).
- D02–D04. [Explicit exports](03-names.md), [manifest-optional modules](04-modules.md), [composition](09-data.md) and [receiver calls](08-calls.md).
- D05–D06. [Boolean evaluation, width-preserving arithmetic, mixed operands and contextual literals](07-expressions.md). See [lowering](D-lowering.md) and [cases](F-cases.md).

## Under review

### D07 • Defaults and evaluation

**Specified.** Bind statically, capture in written order and deliver in parameter order. Prefer typed constant defaults over runtime default expressions, which add hidden effects and complicate independent calls. **Proposed.** Use one resolver and the same target operations for constants. Reject built-in collisions instead of selecting by context. Restrict evaluation before admitting user code. The cost is fewer legal defaults and recompilation when an omitted value changes. [Constants](16-constants.md)

### D08 • Results and cleanup

**Proposed.** Use first-class products and ordinary tagged results. Multiple independent output parameters are useful foreign conventions but complicate aliasing and partial failure. Stage for publication. Make failure handling visible. Snapshot deferred call arguments, read deferred block captures at exit, and leave traps outside structured cleanup. Always unwinding would need machinery across every backend and foreign frame. Hosts must recover external resources separately. Evaluate the checking burden of explicit discard on real library clients. [Errors](12-errors.md)

### D09 • Storage and text

**Proposed.** Use shared and exclusive loans, conservative return origins, explicit owner transfer and optional arenas. Universal reference counting adds runtime traffic. Pure raw offsets cannot distinguish reuse. Tracking roots and joins adds compiler work and may reject sound programs. Prefer immutable validated text views alongside arbitrary byte slices. This gives linear validation once at the boundary and makes preserving the invariant a loan obligation. A byte-only model is smaller, particularly for the seed. [Text](10-text.md), [loans](13-borrows.md) and [allocation](14-allocation.md)

### D10 • Generic reuse

**Proposed.** Prefer static specialization with explicit constraints. Handwritten per-type copies drift. Runtime dictionaries have a useful code-size tradeoff but need an ABI and indirect calls. Specialization needs a dependency queue, deduplication and an account of code growth. **Open.** Compare erased and specialized library routines before adopting runtime interfaces. [Generics](15-generics.md)

### D11 • Layout

**Proposed.** Give naturally aligned L1 a distinct identity. Existing packed records favor size. Natural alignment can reduce access costs but changes offsets and padding and creates a disclosure risk if padding is copied blindly. Keep codecs explicit and retain old identifiers. Compare both layouts on arrays, variants and cross-unit calls. A choice about wire data must never fall out of an optimizer heuristic. [Layouts](C-layout.md)

### D12 • Canonical Wasm

**Specified.** Preserve a complete standard Wasm route for every executable unit. Direct-only backend semantics would fragment the language. **Proposed.** Keep source contracts separately available, optionally mirrored in custom sections. This duplicates some metadata but permits ordinary engines and stripped modules. Separate core linking, component adapters, foreign capabilities and trusted execution. A WIT world should never be a prerequisite to bootstrap. [Wasm](21-wasm.md)

### D13 • Capability growth

**Specified.** Keep Systems and Scientific eligible for SIMD. **Proposed.** Select address width and optional services explicitly. Preserve sequential scalar meaning and introduce concurrency through isolated messages first. Adopting native machine defaults would make results host-dependent. **Open.** Relaxed numerics, hardware I/O, atomics, suspension and resource transfer need separate contracts and negative cases before full inclusion. [Profiles](20-targets.md)

### D14 • Recovery and evolution

**Proposed.** Pin source editions and keep a narrow recovery inventory with independent comparisons. Rewriting the historical seed alongside every new feature would lose a stable reference. Maintaining old and new contracts requires fixtures, explicit adapters and a clear end to each migration. Use the reference compiler as evidence, record divergence and require acceptance and rejection examples before declaring support. [Conformance](22-conformance.md) and [recovery](E-bootstrap.md)

### D15 • Statement boundaries

**Proposed.** Retain separator-free statements. Starting an assignment with a dereference introduces a collision with multiplication. Prefer a narrow line-leading lookahead over implicit semicolons after every line. That choice preserves multiline expressions but increases parser work and makes a line break meaningful in one case. Compare explicit statement terminators and a distinct dereference spelling before adopting it. [Grammar](A-grammar.md)

## Review across features

Check generic methods with named arguments, text backed by an arena across a deferred action, and a failing call through a separate-memory bridge. Approval of one rule leaves adjacent questions open.

---

[Conformance cases](F-cases.md) ← · [Contents](README.md)
