# 21. WebAssembly and binary interfaces

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Each executable unit has a complete standard core Wasm representation. A compiler may stream it directly to a consumer, provided it can produce the same module for inspection and validation. A native path may specialize, inline or fuse work across that boundary, preserving [observable behaviour](01-charter.md). Canonical here means a common semantic representation. It imposes no universal byte encoding across compilers.

**Specified.** Frontends resolve source identity and lower checks, effects, layouts and calls to standard instructions, private helpers or declared imports. Removing all custom sections must leave an executable module with the same behaviour given the same bindings. An external interface can still be necessary for **typed relinking**. A typed linker lacking that evidence must refuse the operation. It cannot reconstruct a nominal type, permission or default from a machine signature.

Development metadata describes types, labels, defaults, documentation and generic definitions. Optimization metadata suggests widths, ranges, alignment, purity and aliasing. A library distributor can retain the former in a sidecar or a section. An executable distributor may strip both. Neither provides authority to skip a safety check.

**Proposed.** A versioned custom section may mirror interface information, source locations, cost summaries or optimization hints. Bound each record by its enclosing length. Skip unknown optional formats. Check identities and actual type, import, export and memory shapes. Reject mismatched required evidence. Discard untrusted optimization assertions unless independently proved. A width or signedness hint can identify [redundant masks](D-lowering.md). Independently verify every affected use before exploiting it. A missing or incorrect hint must preserve the same program observations. Keep dispatch caches, predecoded interpreter instructions and native addresses private.

## Linking and interoperability

**Specified.** [Appendix C](C-layout.md) distinguishes internal offsets and published calls. Resolve declarations, check provider fingerprints, validate physical entries and choose adapters before invocation. Include a cross-unit call in equivalence testing. A shared instance may avoid copying only if isolation and staging remain equivalent.

**Proposed.** WASI Preview 1 is the initial compatibility candidate in both directions. Emitting a module with those imports and consuming an existing binary require separate tests. Inventory the binary's actual Wasm features, imports, memory and entry convention. Map rights and errors explicitly. Unknown WASIX extensions require a declared adapter or a clear rejection.

WIT describes component interfaces. A Canonical ABI adapter separately lowers strings, variants, lists, resources and result areas. An `area32` pair of offsets does not by itself implement that ABI. Keep Preview 2, asynchronous Preview 3 and future worlds versioned independently of BOOT1. An embedded host can choose an interpreter or trusted native execution. Untrusted code requires validation, capability restrictions, isolation and resource enforcement independently of translation.

**Implemented.** [Interface experiments](../../design/ABI.md) cover direct and area entries and a component example. [Recovery](../../runbooks/SEED.md) uses a trusted subset interpreter. A successful self-rebuild establishes reproducibility for that route. It supplies no general hostile-input guarantee.

**Open.** Stable metadata schemas, component worlds, full third-party binary coverage and embedding APIs require separate compatibility suites.

---

[Profiles and capabilities](20-targets.md) ← · [Contents](README.md) · → [Diagnostics, conformance and evolution](22-conformance.md)
