# 4. Modules, packages and interfaces

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** A file is physical storage. A compilation unit is a separately translated artifact. A module owns names. A package is a distribution and version-selection boundary. Initially one module occupies one compilation unit and one source file. Splitting a module into files is open. No language rule derives type identity from a path on disk.

## Identity and imports

Local imports need no manifest. The build maps dotted names to source files relative to the project root. With a single entry file and no other configuration, use its directory as the root. Thus `import geometry.vector as vec` resolves `geometry/vector.tw` and binds only `vec`. Use the logical path, never an absolute machine path, as the module name. Reject ambiguous mappings. Local files share an anonymous package instance for the build.

A manifest can supply alternative mappings, dependencies and published identities. A published identity uses a stable package key, an exact selected revision and a nonempty dotted module path. The package map binds each dependency root to exactly one selected package instance. Reject unresolved or multiply bound roots. No implicit download.

```tw
import geo.geometry as geom
import stats

export fn distance(p:geom.Point) -> f64 {
    return geom.Point.distance(p, geom.origin)
}
```

`geo.geometry` names the module through the build map. Its default qualifier would be `geometry`. An alias replaces that local spelling. No wildcard imports, implicit global search or transitive re-export. Qualification can cross a module, a type and an associated function. Ordinary `import` never grants access to a private declaration.

**Proposed.** Resolve imports and collect the module's type names and function headers before checking bodies. Resolve type layouts and constants by dependency order. Reject cyclic module imports in this draft, reporting the cycle. Within a module allow forward calls and mutual function recursion. Reject cycles requiring an infinitely large value or computation of a constant from itself. References can break a storage cycle. An implementation may store headers on disk and reread bodies.

## Authoritative source contract

**Specified.** Generate the TurboWAT interface at the provider. Consumers use it instead of repeating import signatures. Foreign declarations have a separate contract.

**Proposed.** The interface contains identity and edition, required features and effects, exported names and kinds, declared type identities and definitions, associated ownership, parameter order, labels, keyword-only boundary, access modes, typed default values or supported dependent expressions, ordered results, lifetime relations and any generic definitions needed for specialization. Private implementation details must not become accessible by appearing in this artifact. Generic bodies may refer to private helpers by definition-site identity.

Bind a consumer to the selected interface fingerprint and record dependencies on used declarations. A changed default invalidates a caller which omitted that argument. A rebuilt caller consumes the new default. An existing binary retains its old value. A label change affects source compatibility even where the positional binary signature survives. A tool may conservatively recompile more. Reject stale or incompatible bindings before publishing.

For example, calling `geom.origin()` fails if `origin` is a point value. Two modules can export `Id` without collision. An implicit conversion between their types fails even when layouts coincide.

**Implemented.** [Native TWMAKE](../../design/HOSTS.md#local-project-input) resolves local imports from an entry file. It derives labels and signatures from provider declarations. A provider header pass evaluates array bounds, exported constants and parameter defaults in 0.9 modules, including records, arrays, variants and wide integer values. For example, a public default of `Bias` keeps the provider's value when a caller also declares `Bias`. Providers emit typed records for exported functions, constants, records and enums. TWMAKE maps nominal references to consumer aliases and caches verified headers when a cache directory is supplied. The frontend orders 0.9 data declarations by dependency and diagnoses cycles with TW0050. The [positional ABI](../../design/ABI.md) is unchanged. Explicit foreign bindings remain available under [19](19-boundaries.md).

A 0.9 consumer can use an exported function in a legacy provider namespace, for example `io.utf8.size(65)`. The generated interface preserves the owner and excludes private helpers. A provider must export the local types it exposes, including those inside `Result` and arrays. TWMAKE reports TW0051 at the missing export.

**Open.** Package key allocation, coexisting revisions, re-exports, opaque types, serialized interface format and mutually dependent module groups require independent designs. Application builds must record the identity mapping used.

---

[Names, scopes and visibility](03-names.md) ← · [Contents](README.md) · → [Types, identity and inference](05-types.md)
