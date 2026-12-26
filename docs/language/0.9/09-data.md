# 9. Records, variants and matching

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** A record declares uniquely named fields in layout order. [Layout and bit fields](C-layout.md) define default alignment, explicit representations and bit numbering. An enum declares uniquely named cases, each with zero or one payload. A record or product can group multiple payload components. A value has exactly one active case. Type identity follows [5](05-types.md). A representation tag is never an implicit source-level integer.

**Specified.** A record literal names all fields exactly once. Evaluate values in written order and place them by field identity. Reject missing, extra or duplicate fields. No implicit field initialization, spread or user code. Access through a value reads a field. Access through a writable place can yield a writable place. An immutable record still permits using a resource referenced by one of its fields subject to that resource's permissions.

**Proposed.** A constructor is `Type.Case` or `Type.Case(value)`. An unqualified case is permitted if an expected enum uniquely supplies it and there is no conflicting visible declaration. A unit payload can omit `()`. The standard families use these declarations conceptually.

```tw
enum Option[T] { None, Some(T) }
enum Result[T,E] { Ok(T), Err(E) }
```

Only the standard identities have propagation rules. Spelling another enum's case `Err` does not confer them. A result with unit success admits `Ok`. `Ok(0)` instead supplies an integer.

## Match

Evaluate the subject once, check its tag before dispatch and evaluate exactly one arm. Each arm introduces an independent scope. A payload binder has the exact payload type and consumes or copies it according to its ownership. A wildcard payload explicitly ignores it if it can be discarded. Do not read inactive storage. A malformed tag entering checked code traps before any arm effects.

**Specified.** Require one arm per case, or a final whole-value wildcard for the remaining cases. Reject duplicate, impossible and unreachable arms. A wildcard covering no remaining cases is unreachable. Require payload syntax when a non-unit payload is present. **Proposed.** Match is an expression in any value position. Arms are expressions with one common result type.

```tw
fn price(x:?i32) -> i32 {
    return 2 + match x { Some(v) => v, None => 1 }
}
```

`price(None)` yields 3. Removing the `None` arm fails exhaustiveness checking. Adding a case to a public enum requires rechecking consumers. No implicit fallthrough.

**Implemented.** [Enums](../../../examples/enums.tw) and [dispatch](../../design/TYPES.md#tagged-enum-storage-and-dispatch) include nested matches and table lowering. Current record literals require declaration order. Edition 0.9 accepts matches in bindings, returns, conditions, operators, arguments, array elements and assignments. A whole inferred match gathers evidence from its arms before emitting their values. For example, `[None]` and `[Some(7u64)]` agree on the same array type in either arm order. Missing payload evidence such as `[None]` alone requires an annotation (TW0054). This draft uses explicit `return match` in candidate code. [Wrapper interning](../../../compiler/frontend/packed.tw#L143) is specialized today.

---

[Functions, receivers and results](08-calls.md) ← · [Contents](README.md) · → [Arrays, slices and Unicode](10-text.md)
