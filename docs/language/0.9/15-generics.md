# 15. Generics, constraints and interfaces

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified direction.** Use one implementation when only the type changes. Ordinary functions and concrete records require no generic syntax. A container can store a value without knowing how to compare, print or serialize it. Require only operations used by the body. Prefer inference at calls and static dispatch.

**Proposed syntax.** A generic declaration binds ordered type parameters. `struct Box[T] { value:T }` introduces a family. `Box[i32]` is a type. `Box[i32]{value:3}` constructs it. Application supplies exactly one type per parameter. An enum follows the same rule. Generic functions use brackets at declaration and explicit call sites.

```tw
fn identity[T](x:T) -> T { return x }
fn first[T](a:[]T) -> T { return a[0] }
```

`identity[i32](3)` returns 3. `identity(3)` infers the same specialization. `first` requires copying from borrowed storage and therefore needs a copy constraint. Reject it as written even if all current callers use integers.

## Constraints

**Proposed.** An unconstrained parameter permits passing, moving and returning an opaque value. Reject operations requiring knowledge absent from its contract. Concretely, `fn first[T:Copy](a:[]T) -> T { return a[0] }` is the corrected declaration. `[T:Copy]` permits copying and harmless discard. `[T:Integer]` additionally permits integer operations subject to [7](07-expressions.md). Check a definition for every permitted substitution. For instance, `fn twice[T:Integer](x:T) -> T { return x+x }` works for every integer width. A body containing `x+300` would fail for `u8`. A call with an exclusive slice fails a `Copy` requirement.

Infer omitted type arguments by structural matching of supplied argument types with parameter patterns. Use default literal types before matching a free type variable. Repeated occurrences must agree exactly. Apply ordinary conversions after substitution. No inference from omitted defaults, return context or constraint search. Request explicit arguments when matching is insufficient. Each substituted signature must satisfy the same layout, visibility, loan, default and capability checks as an ordinary function.

## Cost and termination

**Proposed.** Resolve names at the definition site. A specialization key contains declaration identity, canonical type arguments and target contract. Deduplicate equal keys. A recursive call to the same key is legal. Reject recursion through a chain that reaches the same declaration with different arguments in this draft, reporting the instantiation chain. Likewise reject infinitely expanding by-value layouts. Distinguish this rule from exhausting compiler storage.

An implementation can queue requested keys on disk and emit only reachable bodies. Equivalent representations may share code when observations agree. No implicit runtime type registry. Public generic bodies require access to definition-site dependencies during client compilation.

## Where an interface earns its keep

**Proposed extension.** A file and a byte buffer can both supply a read operation. A single consumer can require that operation structurally, without a base class or a declaration on either provider. Check receiver permission, argument and result types, lifetime relations and effects at specialization. A same-named method retaining a temporary buffer fails a non-retaining contract. The concrete reader incurs no implicit table lookup. Keep runtime dispatch explicit for genuinely heterogeneous values.

**Proposed extension.** A fixed matrix can take constant dimensions as well as an element type. Check dimension agreement before emitting a multiply. Include constant values in the specialization key and deduplicate identical requests across modules. Report emitted size by specialization. Compare code sharing against separate bodies on real library workloads.

**Open.** Interface syntax, structural matching across modules, dynamic representation, erased code sharing and value parameters need worked clients before standardization. The candidate grammar covers type parameters and built-in constraints. The current specialized option and result support in [9](09-data.md) supplies use cases for the general mechanism.

---

[Allocation and resources](14-allocation.md) ← · [Contents](README.md) · → [Constant evaluation](16-constants.md)
