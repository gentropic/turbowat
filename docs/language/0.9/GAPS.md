# Compiler coverage against TurboWAT 0.9

[Specification](README.md) · [Cases](F-cases.md) · [Implementation programme](IMPLEMENTATION.md)

This comparison uses source revision `ee88c94`. Compiler, library and test trees match the draft baseline `2a0d175`. Observations below distinguish executed probes from source and test inventory. A working example establishes only the behaviour exercised. A missing feature means the reviewed path lacks the 0.9 contract. Other targets need their own evidence.

For changes since this baseline, see [current coverage](IMPLEMENTATION.md#current-implementation).
In particular, [the recovery tests](../../../tests/recovery09.test.js) now reject
the zero-filled result from B4 in edition 0.9 and check the corresponding
valid zero-filled option. The historical table below retains its original edition.

## Where old source changes meaning

These probes used `require('./compiler').build()`, `compile(Buffer.from(source), modules, 1)` and a fresh WebAssembly instance per accepted module. Insert each body into `export fn run(n:i32)->i32 { ... }` and call with zero. Replace each literal `\n` in the table with LF. Diagnostics are current numeric codes.

| Body | Observed | 0.9 obligation |
| --- | --- | --- |
| `let x=1 return x` | 1 | Reject adjacent statements |
| `let x=1; return x` | Error 2 | 1 |
| `let x=1\nreturn x` | 1 | 1 |
| `let x=2\n*3\nreturn x` | 6 | Reject leading multiplication |
| `if 1 { return 1 }\nreturn 0` | 1 | Reject integer condition |
| `if false && true { return 1 }\nreturn 0` | Error 1 at operator | 0 with short circuit |
| `return u8(300)` | Runtime trap | 44 |
| `let x:u8=200\nreturn x+100` | 300 | 44 widened to i32 |
| `return 2147483647+1` | -2147483648 | Preserve that result |
| `let x=1\nlet p=&x\nreturn p.*` | Error 1 at borrow | 1 |
| `let p=(1,2)\nreturn p.0` | Error 17 | 1 |
| `let s:str="x"\nreturn 1` | Error 9 | Accept static text |
| `let x:f64=1.0\nreturn 1` | Error 9 | Accept with floating capability |

Additional declaration probes before the entry rejected `import geometry.vector as vec`, `packed struct P {x:u8}`, `bitfield Flags:u8 { x:0..3 }` and `fn id[T](x:T)->T { return x }` with error 9. They establish syntax gaps only. The module case also needs a real provider for its eventual success test.

All four [baseline programs and nine repository inputs](F-cases.md) reproduced their recorded observations, including the packed array bounds trap. B1 resolving the same name differently and B4 fabricating success from a zeroed array are defects to prevent in the new edition. Keep both as historical probes.

## Chapter inventory

| Chapters | Working foundation | Work remaining and distinguishing test |
| --- | --- | --- |
| 1, 21 — representation | [Frontend streams](../../../compiler/frontend/stream.tw), [decoder](../../../compiler/backend/decode.tw), [native link](../../../compiler/make/link.tw) and reproducible recovery | Verify selected features, metadata trust, stripping and independent binary ingestion. Exercise C21, C47 with altered hints and without interface information. |
| 2 — tokens | [Lexer](../../../compiler/frontend/lexer.tw) treats line breaks as space. Source spans support rereads. | Carry edition and physical boundaries through all passes, literal decoding and diagnostic recovery. Compare C02, C25, C39, C45–46 under LF and CRLF. |
| 3–4 — names and modules | [Declarations](../../../compiler/frontend/module.tw), quoted imports, function namespaces and [TWMAKE contracts](../../design/HOSTS.md#private-interface-and-limits) | Resolve packages offline, collect headers, qualify types and constants, derive authoritative exports and recheck changed dependencies. TWI4 is private to trusted builds. Exercise C03–05, C31 and C44. |
| 5–7 — types and operations | [Types](../../../compiler/frontend/types.tw), [wide arithmetic](../../../compiler/frontend/wide.tw), [value replacement](../../../compiler/frontend/values.tw) | Unify type identity and operator rules across folding, lowering and interfaces. Correct contextual literals, eager boolean versus short circuit, modular narrowing, simultaneous moves and zero validity. Run B2–4, C06–07, C26–30. |
| 8, 16 — calls and constants | [Labels](../../../examples/labels.tw), [aggregate defaults](../../../examples/wide-defaults.tw), [unpacking](../../../examples/unpack.tw) and [folding](../../../compiler/frontend/fold.tw) | One resolver for B1. Exercise the [implemented subset](IMPLEMENTATION.md#scalar-and-aggregate-evidence) across declaration contexts. Retain the dependency trace and exported evaluator cache tests separately from folded defaults. Check transitive provider aliases and mixed editions. Verify C04, C08, C32, C36. Dependent defaults remain a proposal. |
| 9, 11 — data and flow | [Enums](../../../tests/enums.test.js), [initializers](../../../tests/initializers.test.js) and [statements](../../../compiler/frontend/statements.tw) | Preserve written field effects with reordered storage. Accept match in every value context. Check all-path completion, scalar iteration and cleanup on loop edges. Exercise C09–11. |
| 10, 13 — text and loans | [Read-only borrowing](../../../tests/borrow.test.js), [slices](../../../tests/slices.test.js), [UTF-8 services](../../../src/libwat/stdio.tw) | Maintain validated text through aliasing, prove origins across calls and products, add exclusive reborrows and postfix access. Reject a write while returned text remains live. Exercise C10, C13, C35. |
| 12, 14 — failure and resources | [Cleanup](../../../tests/cleanup.test.js), [cat](../../../src/twbox/cat.tw), [arena](../../../src/libwat/arena.tw) and [heap](../../../src/libwat/heap.tw) | Add lazy recovery expressions, conditional ownership transfer, exact release and generational pool identity. Offsets alone cannot validate reuse. Check C12, C14, C33–34, C37. |
| 15 — reuse | [Option and result descriptors](../../../compiler/frontend/packed.tw) and specialized library routines | General parameter binding, constraints, inference, deduplication and size accounting. Run C15 and C38. Dynamic dispatch is separate. |
| 17–18, 20 — targets | [Fixed point](../../../src/libwat/fixed.tw), [memory contracts](../../design/MEMORY.md) and target-specific emitters | Verify floats, SIMD equivalence, feature negotiation and width-dependent layout. Native wasm32 support alone cannot establish Memory64 parity. C17, C20, C43 first. C18 belongs to the optional concurrency extension. |
| 19, C — boundaries | [Packed sample](../../../examples/packed.tw), [direct and area calls](../../design/ABI.md) | Preserve existing identifiers. Implement natural, packed and raised alignment, bit updates, capability checks and audited unsafe adapters. Prove C19, C23–24 and C40–42 across independent memories. |
| 22, E — evolution | [Span cases](../../../tests/diagnostic-spans.js), [cross-unit errors](../../design/HOSTS.md#cross-unit-type-diagnostics) and [seed instructions](../../runbooks/SEED.md) | Select editions before parsing. Test stale interfaces, cache isolation, C22 and C44. Keep recovery inputs pinned while modern clients change. |

## Limits of the comparison

The focused Node run passed 159 tests at this revision. Reproduce from the repository root.

```sh
node --test tests/borrow.test.js tests/cleanup.test.js tests/initializers.test.js tests/enums.test.js tests/slices.test.js tests/wide.test.js tests/fixed.test.js
```
The probes above measure current source behaviour. None of those runs certifies the proposed grammar, every native target or a complete 0.9 compiler. See [Unladen WAT](../../UNLADEN.md) for separately measured compiler resources and remaining limits. Recheck implementation evidence when a feature lands.
