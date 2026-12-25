# 16. Constant evaluation

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** Immutability and compile-time evaluation answer different questions. A local `const handle = openFile()` can perform I/O at runtime. An array length, public constant or parameter default must be available during translation. Optimizing a runtime expression cannot make it subject to stricter source rules.

**Proposed.** Module constants, all defaults, fixed counts and `comptime(expr)` are required constant contexts. Check names and types everywhere before evaluation. Evaluate only selected branches. Use the same arithmetic, conversions, argument order, target widths and trap rules as ordinary code. A reached trap in a required context is a diagnostic with the dependency chain. A trap in ordinary code stays at its runtime effect point.

Admit literals, constant names, immutable static text and bytes, value construction, pure operators, projections, matches, indexing, length, layout queries and explicitly declared constant intrinsics. For this draft the constant intrinsics are the wrapping operations, `bits`, numeric and boolean conversions, `bytes` and `utf8` on static data. No user function calls, host state, allocation, raw addresses or runtime loans in this first set. An unreachable runtime call still fails the admissibility check. `false && 1/0 == 1` is admissible and yields false. Reject a dependency cycle even if its value would be skipped.

`sizeof(T)` and `alignof(T)` yield `usize` for a complete target layout. `offsetof(T,field)` requires a declared record field. Include these dependencies when fingerprinting exports. Reject computing a record's size to define its own inline field count.

```tw
const block:usize = 16
fn readLimit(n:usize = block*usize(2)) -> usize { return n }
```

An omitted argument supplies 32. An explicit argument bypasses the default at runtime. The provider must still validate the default. Copy aggregate defaults independently per invocation.

**Implemented.** A useful adversarial case is a user function `div_u` returning 8 when the equally spelled intrinsic on 6 and 2 returns 3. [Constant parsing](../../../compiler/frontend/numbers.tw#L223) and [call parsing](../../../compiler/frontend/calls.tw#L224) can disagree. [F](F-cases.md) preserves the observation. Reserve that intrinsic in this edition until migration to typed unsigned division is settled.

**Open.** General constant functions need effect checking, cycle rules and reported compiler resource exhaustion. A fixed interpreter fuel count must never decide portable program validity.

---

[Generics, constraints and interfaces](15-generics.md) ← · [Contents](README.md) · → [Numerical computing and SIMD](17-numerics.md)
