# TurboWAT 0.9 • Language specification

**Consolidated language draft.** The reference implementation for comparisons is commit `2a0d175`. This draft changes no accepted source, tool or build default. An implementation can conform to individual rules. No tool is claimed to conform to this entire edition.

For current behaviour see [compiler gaps](GAPS.md) and the [implementation programme](IMPLEMENTATION.md). For a programmer's tour, follow a call from [the module boundary](04-modules.md) through [argument evaluation](08-calls.md), [borrowing](13-borrows.md), [failure](12-errors.md) and [Wasm](21-wasm.md). For an implementer, read [the grammar](A-grammar.md) with the numbered chapters and [test cases](F-cases.md).

## Reading a rule

Two independent questions govern every section.

| Design status | Meaning |
| --- | --- |
| **Specified** | A direction agreed in the design history or an established rule retained here. |
| **Proposed** | A concrete candidate. Read “must” as conditional on adopting the proposal. |
| **Open** | No portable guarantee yet. Do not infer a default from one tool. |

**Implemented** identifies evidence for a specific existing behaviour. An evidence paragraph may also describe a current restriction or divergence. Unmarked examples, consequences and lowering sketches inherit the surrounding design status. In a mixed chapter the nearest status applies until replaced. All new grammar, profiles and choices of exact encoding are proposals unless explicitly marked specified. Approval of the direction of the language did not approve these details.

A whole-program example marked **Baseline** is an input for the existing compiler. Other examples may be fragments or candidate programs. Names supplied by context need declarations. Parameterized cases state their assumptions. The [case register](F-cases.md) separates current observations from obligations.

The design review covers all 22 chapters. The exact representation syntax, extension contracts and [generic extensions](15-generics.md) remain provisional. The grammar records concrete candidates so that incompatible choices can be tested before implementation.

Read the [five aspirational programs](aspirations/README.md) for a design
walkthrough. They explore syntax and APIs beyond this edition's grammar.

## High-impact differences from today

| Existing practice | Candidate rule | Review example |
| --- | --- | --- |
| Whitespace can separate statements | Meaningful newlines, optional semicolons and postfix `p.*` | [Source](02-source.md) |
| Explicit `private` and a namespace directive | Implicit module privacy and qualified imports | [Modules](04-modules.md) |
| Integer conditions and wider intermediates | Boolean conditions and width-preserving modular arithmetic | [B3](F-cases.md) |
| Byte strings under ordinary quotes | Validated text and a distinct byte spelling | [Text](10-text.md) |
| Zero fill can produce a success result | Only types with a defined zero value qualify | [B4](F-cases.md) |
| Packed records | A separately identified aligned layout for new interfaces | [L1](C-layout.md) |

## Chapters

1. [Charter and design principles](01-charter.md)
2. [Source representation and tokens](02-source.md)
3. [Names, scopes and visibility](03-names.md)
4. [Modules, packages and interfaces](04-modules.md)
5. [Types, identity and inference](05-types.md)
6. [Values, places and initialization](06-values.md)
7. [Expressions, conversions and operators](07-expressions.md)
8. [Functions, receivers and results](08-calls.md)
9. [Records, variants and matching](09-data.md)
10. [Arrays, slices and Unicode](10-text.md)
11. [Control flow and iteration](11-control.md)
12. [Errors, cleanup and traps](12-errors.md)
13. [Memory, loans and lifetimes](13-borrows.md)
14. [Allocation and resources](14-allocation.md)
15. [Generics, constraints and interfaces](15-generics.md)
16. [Constant evaluation](16-constants.md)
17. [Numerical computing and SIMD](17-numerics.md)
18. [Concurrency, atomics and suspension](18-concurrency.md)
19. [Unsafe operations, hardware and FFI](19-boundaries.md)
20. [Profiles and capabilities](20-targets.md)
21. [WebAssembly and binary interfaces](21-wasm.md)
22. [Diagnostics, conformance and evolution](22-conformance.md)

## Appendices and rationale

- [Grammar](A-grammar.md)
- [Words and precedence](B-words.md)
- [Object and call layouts](C-layout.md)
- [Lowering examples](D-lowering.md)
- [Recovery subset](E-bootstrap.md)
- [Conformance cases](F-cases.md)
- [Compiler gaps](GAPS.md)
- [Implementation programme](IMPLEMENTATION.md)

## Authority and edition boundary

Numbered chapters define meaning. Appendix A defines candidate syntax, B fixes token and precedence tables, C fixes the proposed named layout, D gives illustrative translations, E describes recovery and F supplies tests. A disagreement between a rule and its example is a draft defect. Report it instead of inferring a new rule. The gap analysis and programme describe engineering work and carry no language authority.

The [0.7 recovery draft](../TurboWAT-0.7.md) and [0.8 design draft](../TurboWAT-0.8.md) retain their historical meanings. The [current build guide](../../DEVELOPMENT.md), [implementation ABI](../../design/ABI.md) and [resource inventory](../../UNLADEN.md) describe existing tools. Use those when building today's sources.

---

[Contents](README.md) · → [Charter and design principles](01-charter.md)
