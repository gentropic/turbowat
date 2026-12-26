# 16. Constant evaluation

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Immutability and compile-time evaluation answer different questions. A local `const handle = openFile()` can perform I/O at runtime. An array length, public constant or ordinary parameter default must be available during translation. Optimizing a runtime expression cannot make it subject to stricter source rules.

**Specified.** Module constants, ordinary parameter defaults, fixed counts and `comptime(expr)` are required constant contexts. Check names and types everywhere before evaluation. Evaluate only selected branches. Use the same arithmetic, conversions, argument order, target widths and trap rules as ordinary code. A reached trap in a required context is a diagnostic with the dependency chain. A trap in ordinary code stays at its runtime effect point.

Admit literals, constant names, immutable static text and bytes, value construction, pure operators, projections, matches, indexing, length, layout queries and explicitly declared constant intrinsics. For this draft the constant intrinsics are `bits`, numeric and boolean conversions, `bytes` and `utf8` on static data. Allow calls to explicitly declared `comptime fn` functions with constant arguments. Reject calls to ordinary functions, host state, allocation, raw addresses or runtime loans in this first set. An unreachable runtime call still fails the admissibility check. `false && 1/0 == 1` is admissible and yields false. Reject a dependency cycle even if its value would be skipped.

`sizeof(T)` and `alignof(T)` yield `usize` for a complete target layout. `offsetof(T,field)` requires a declared record field. Include these dependencies when fingerprinting exports. Reject computing a record's size to define its own inline field count.

```tw
const block:usize = 16
fn readLimit(n:usize = block*usize(2)) -> usize { return n }
```

An omitted argument supplies 32. An explicit argument bypasses the default at runtime. The provider must still validate the default. Copy aggregate defaults independently per invocation.

**Implemented.** A useful adversarial case is a user function `div_u` returning 8 when the equally spelled intrinsic on 6 and 2 returns 3. [Constant parsing](../../../compiler/frontend/numbers.tw#L223) and [call parsing](../../../compiler/frontend/calls.tw#L224) can disagree. [F](F-cases.md) preserves the observation. Reserve that intrinsic in this edition until migration to typed unsigned division is settled.

**Proposed initial evaluator.** A `comptime fn` has a typed signature and is callable only with compile-time values. Start with immutable bindings, conditionals and returns using the admissible expressions above. Forbid recursion in this subset. Type-check bodies even when unused. Evaluate at the selected target width and include the definition in exported dependencies when consumers need it. A fixed interpreter fuel count cannot determine program validity. Report actual compiler resource exhaustion separately. [Dependent defaults](08-calls.md) are a distinct proposed runtime extension.

```tw
comptime fn square(n:i32) -> i32 { return n*n }
fn limit(n:i32 = square(16)) -> i32 { return n }
```

**Implemented subset.** The [scalar evaluator](../../../compiler/frontend/numbers.tw) accepts integer and boolean functions local to the providing unit. It checks parameters, named and keyword-only calls, constant defaults, local `const` bindings, nested calls, conditionals and returns. Bodies are checked even when unused. Recursive dependencies are rejected. A skipped division by zero does not trap. The evaluator keeps explicit call frames on the paged operator stack. While binding arguments it reads only the caller's visible locals. An inactive call checks its arguments against the signature without revisiting the already checked body. Aggregate constant initializers still have their own walker. Aggregate parameters and results, general constant matches and exported evaluator bodies remain open.

The provider exports the value 256 in the default if it publishes `limit`. No evaluator is needed at an ordinary call site.

---

[Generics, constraints and interfaces](15-generics.md) ← · [Contents](README.md) · → [Numerical computing and SIMD](17-numerics.md)
