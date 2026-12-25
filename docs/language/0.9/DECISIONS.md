# Design decision record

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

This record separates direction, candidate rules and unresolved work. Each entry states the alternative and the cost of the preference. A proposed rule becomes settled only through review. Neither this draft nor an existing parser constitutes that review.

## Review order

Begin with D02–D06. These determine what names mean, who owns a public contract and how much existing arithmetic changes. Then review D07–D12 against the programs in [F](F-cases.md). Decide representation and profile details after the source rules. Defer feature-specific extensions until their costs and interactions have evidence.

### D01 • B–A–C

**Specified.** Put a predictable systems language first, keep a readable and recoverable route to Wasm, and grow into general-purpose work through libraries and tools. A direct transcription of the stack machine makes common algorithms harder to read. Making all conveniences implicit hides costs. The chosen order requires explicit accounting for compilation as well as execution. A small implementation can spill and reread. No historical machine defines program validity. [Charter](01-charter.md)

### D02 • Bindings and visibility

**Specified.** Keep mutable `let` and immutable `const` with runtime local initializers. Reversing this would silently change the reading of ordinary code. **Proposed.** Export explicitly and omit a private modifier entirely. The alternative of making everything accessible by convention is familiar and convenient for debugging, but leaves independently compiled clients dependent on accidental details. Explicit `private` adds a second spelling for the default and consumes a useful name. This proposal retains a real module boundary, without class access controls. Review that boundary separately from rejecting the keyword. [Names](03-names.md)

### D03 • Module identity

**Proposed.** One module per unit, package-selected identity, qualified imports and provider-generated interfaces. File concatenation is convenient for a seed but loses isolation. A separate namespace directive introduces another owner and qualification rule. Caller-written declarations can drift on defaults, labels and lifetimes while continuing to link. The preference requires header collection, interface storage, invalidation and deterministic build maps. **Open.** Revisit file grouping, export lists, library cycles and interface distribution with a real multi-module application. [Modules](04-modules.md)

### D04 • Nominal data and composition

**Specified.** Prefer explicit composition over inheritance. **Proposed.** Give declared records and variants nominal identity. Permit structural products and arrays. Resolve associated calls before ordinary first-argument fallback. Fully structural records make accidental interchange easy. Unrestricted extension methods make imports change resolution invisibly. Owner-only additions still risk changing fallback calls, so record that dependency. Require exhaustive matching and explicit construction of all record fields. Review whether declaration order should constrain literals given the staging cost. [Calls](08-calls.md) and [data](09-data.md)

### D05 • Truth and evaluation

**Proposed.** Use strict bool conditions, comparisons returning bool, explicit short-circuit logic and eager integer bit operations. Numeric truth is cheap in Wasm and common in the compiler. It also obscures whether a mask, count or predicate was intended. Moving to bool entails a source migration. Preserve old eager effects during conversion. A mechanical change from `&` to `&&` can delete I/O. [Expressions](07-expressions.md)

### D06 • Overflow and promotion

**Proposed.** Check ordinary integer arithmetic and use explicit wrapping operations. Choose a lossless promoted type, rejecting combinations without one. Wrapping by default matches the seed, makes bit manipulation concise and can save considerable code. Checked arithmetic catches size and range mistakes earlier. This is a high-cost decision. Before adoption compare both policies on the frontend, allocator and fixed-point library, including emitted bytes, branch count and migration sites. Keep checks independent of optimization level. [Lowering](D-lowering.md)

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

## Before implementation

For each reviewed decision record the accepted rule, dissenting alternative, examples that change meaning, affected public contracts and required tests. Preserve unresolved choices explicitly. Check combinations such as generic methods with named arguments, text backed by an arena across a deferred action, and a failing call through a separate-memory bridge. Keep implementation choices in their own documents. A decision to adopt one rule does not silently adopt the rest.

---

[Conformance cases](F-cases.md) ← · [Contents](README.md)
