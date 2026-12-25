# 3. Names, scopes and visibility

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** A binding introduced by `let` is mutable. A binding introduced by `const` cannot be reassigned. Both can have runtime initializers in a function. By-value parameters are mutable local copies. Rebinding a parameter cannot change the caller’s binding. Assignment to a field or an array element requires permission to write its containing place. An immutable binding to a handle does not freeze the external resource.

**Proposed.** Every declaration has an owner and a scope. A module owns top-level declarations. A function owns its parameters and body. Each block, loop iteration and match arm introduces a nested scope. A local becomes visible after evaluation of its complete initializer. All names in one destructuring declaration become visible together. Loop names are visible only in the body. Pattern names are visible only in their arm.

Reject duplicate declarations in one scope and shadowing of a still-visible local, parameter or module alias. A local may hide a module declaration only if that declaration remains accessible by qualification. Importing a module introduces no unqualified member names. Sibling blocks may reuse a spelling. Field names have a separate scope per record. Associated names have a separate scope per type. A field and associated function of the same name in one type are forbidden. Keywords and contextual words are listed in [B](B-words.md).

## Resolution

1. Resolve an unqualified name in the lexical environment. An imported module introduces only its alias. Built-ins are declared by the language and cannot be redeclared.
2. For `a.b`, resolve `a` first. A module selects an exported declaration, a type selects an associated member or variant, a value selects a field or starts a receiver call. Continue left to right. An unresolved segment is an error there.
3. Use the same declaration in initializers, defaults, constant expressions, calls, deferred actions and diagnostics. A forbidden use of that declaration fails. Do not search for another meaning.
4. A declaration is private to its module unless marked `export`. A public signature must be expressible using exported types, public constraints and public capability names. Private details may contribute to an already evaluated public constant. A private representation needs an explicit opaque contract before crossing modules.

A block can use an earlier binding. `let n = n+1` cannot declare a fresh `n` using its own value. `const x = read()` is valid for a value-returning call. `x = read()` then fails.

**Specified.** Declarations stay module-local unless explicitly exported. Neither `private` nor `namespace` is a declaration modifier. Both remain ordinary identifiers. Modules and types supply qualification under [4](04-modules.md).

**Implemented.** [Declaration parsing](../../../compiler/frontend/module.tw) accepts explicit `private` and [name registration](../../../compiler/frontend/types.tw) prevents many collisions. The baseline permits user declarations to compete with some intrinsic names. The candidate rejects that ambiguity.

---

[Source representation and tokens](02-source.md) ← · [Contents](README.md) · → [Modules, packages and interfaces](04-modules.md)
