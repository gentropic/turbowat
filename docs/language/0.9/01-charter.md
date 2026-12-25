# 1. Charter and design principles

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** TurboWAT is a predictable systems language with a recoverable WebAssembly foundation and a general-purpose library and tooling ambition. In that order, B–A–C. A scientist should be able to read a kernel without learning stack notation. A maintainer should be able to recover the translator with a printed specification, sources, test vectors and a target manual.

## One language

A program has the same observable meaning on hosts that supply its declared facilities. The host runs the compiler. The target runs its output. A profile describes requirements on the latter. A host with little RAM may spill records, reread a file or use more passes. Those choices cannot change name resolution, numeric results, evaluation order or checks.

Keep the ordinary path streaming and deterministic. Count the cost of an abstraction twice. For execution, report operations, allocations, copies, stack, memory and required services. For compilation, report resident space, external records, passes, I/O and time. A short spelling is insufficient evidence of low cost.

No program implicitly requires an OS, network, registry, garbage collector, general heap, threads or floating-point hardware. An explicitly selected library or feature can require services. A complete standard Wasm representation of each executable compilation unit must exist, including the checks which establish source semantics. See [21](21-wasm.md).

## Observable behaviour

**Proposed.** A run starts with a validated unit, its specified initial memory, typed bindings and an ordered sequence of host responses. Compare returned values, externally visible mutations and I/O, order and arguments of effectful calls, and first trap or divergence. Ignore temporary addresses that the source cannot observe. Specify external nondeterminism as input. Parallel executions use [18](18-concurrency.md). Resource failure is reported separately from a successful comparison.

An optimization may remove an access check only when it proves the same live object and range on every reaching path. Moving a possible trap across an effect is invalid. For `emit(1)` followed by `a[i]`, an invalid index still leaves the output `1`. A backend that first checks `i` changes the program.

**Specified.** No source limit follows from a guessed number of names, operands, fields, levels or functions. Distinguish ill-formed input, unavailable target features, unrepresentable target layouts, exhausted compiler resources and exhausted runtime storage. A small implementation must explain what ran out.

**Implemented.** [Self-recovery](../../runbooks/SEED.md) and [host dependencies](../../design/HOSTS.md) document different routes. The original strict pipe-only aspiration has changed. [STREAM](../../../compiler/frontend/stream.tw) can reread source spans. A pipe adapter may need a seekable spool. A historical machine budget is evidence for that build alone.

---

[Contents](README.md) · → [Source representation and tokens](02-source.md)
