# 22. Diagnostics, conformance and evolution

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Proposed.** A conformance report names the edition, profile, optional capabilities, host, target, tool revision and case inventory. Separate acceptance, execution, diagnostics, resource measurements and reproducibility. Record mismatches and skipped cases individually. A successful Wasm validation cannot prove source evaluation order. A byte-identical rebuild cannot prove source correctness.

## Diagnostics

Every rejected translation supplies a stable category, code and explanation. For source-related errors include the logical source identity and a primary half-open byte span in the original file. Use a zero-width span for a missing token. Related spans identify the original declaration, incompatible use or import chain. For unavailable sources supply the artifact identity and offset if known. Do not blame a consumer's call site for a corrupt provider.

Machine output is a UTF-8 JSON array in reporting order. Each item has `severity`, `category`, `code`, `message`, `primary` and `related`. A source location has `source`, `start` and `end`. Use null for no primary. Each related item carries a `label` string and a `location` in the same format as the primary. Positions count bytes from zero. Human output adds one-based lines and scalar columns, ignores the initial signature, expands tabs to the next eight-column stop when drawing carets and marks at least one cell. Escape malformed bytes. Rendering wide and combining glyphs must preserve recoverable byte positions.

```json
[{"severity":"error","category":"name","code":"unknown-name","message":"Unknown name q","primary":{"source":"demo.tw","start":8,"end":9},"related":[]}]
```

For `let x = q` at byte zero the range selects `q`. A renderer may translate the message without changing the code. Keep lexical, syntax, name, type, lifetime, constant, capability, layout, interface, tool resource and runtime failures distinguishable. A runtime trap should identify its class and first failing operation where debug information exists.

## Evolution

**Specified.** Pin an edition per compilation unit. Require explicit compatibility evidence when linking editions. Never silently reinterpret an old source under new spelling or arithmetic rules. Include the edition in interface and cache identity. A manifest-free local build can take the edition from an explicit compiler option. Record the resolved default for reproducibility. A recovery build always supplies its historical selection. Do not guess from a failed parse.

**Proposed.** A migration tool must first resolve old declarations. Remove a redundant visibility modifier only after checking the exported set. Preserve matching identifiers. Preserve statement boundaries where an old line break split an expression or whitespace separated statements. Convert only genuine dereferences to `.*`. Classify each integer condition, wrapping expression, text literal, data layout and ignored result. Mark ambiguous intent for human review. Compare public contracts as well as code output.

**Implemented.** [Span cases](../../../tests/diagnostic-spans.js) supply existing diagnostic inputs. [Development checks](../../DEVELOPMENT.md) describe current host comparisons. The proposed JSON shape and edition protocol are review targets. [F](F-cases.md) distinguishes baseline observations from pending acceptance criteria.

---

[WebAssembly and binary interfaces](21-wasm.md) ← · [Contents](README.md) · → [Grammar](A-grammar.md)
