# 5. Types, identity and inference

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** TurboWAT is statically typed. Ordinary code uses value semantics. Type selection precedes storage and ABI selection. A backend cannot substitute the identity of two values just because their machine representations agree.

**Proposed.** The core type constructors are as follows.

| Type | Valid values |
| --- | --- |
| `i8 i16 i32 i64` | Two's-complement signed integers of the given width |
| `u8 u16 u32 u64` | Unsigned integers of the given width |
| `isize usize` | Aliases of the signed and unsigned integer at the selected linear-address width |
| `bool` | `false`, `true` |
| `void` | One unit value `()` |
| `rune` | Unicode scalars U+0000 through U+10FFFF excluding U+D800 through U+DFFF |
| `f32 f64` | Binary floating values under [17](17-numerics.md) |
| `[N]T`, `[]T`, `[]mut T` | Fixed value array, shared slice, exclusive slice |
| `&T`, `&mut T`, `str` | Shared reference, exclusive reference, validated shared UTF-8 view |
| `(A,B,...)` | Ordered product of two or more values |
| Declared bit field | Nominal unsigned word with explicit ranges under [C](C-layout.md) |
| Declared record or enum | Values defined in [9](09-data.md) |

The empty product is `void`. Parentheses around one value group it. A void function can fall through or use bare `return`. A successful void call produces unit, which may be passed where unit is expected. A unit payload may use the nullary constructor spelling in [9](09-data.md). Do not fabricate an integer from unit.

## Equality of types

**Specified.** Declared records and variants are nominal. Arrays and products are structural. A nominal declaration is identified by package instance, defining module and declaration name. Specializations also include the ordered identities of their arguments. Arrays compare count and element identity. Products compare arity and component identity. References and slices compare element and permission. Lifetime compatibility is checked separately. `?T` abbreviates the standard `Option[T]`. Equivalent spellings of built-in types share identity. An alias of a module creates no type.

## Inference

**Proposed.** Infer locally, without searching callers. Parameters and non-void function results require explicit types. A constant without an annotation takes the type of its initializer. All constants require initializers. An unsuffixed integer literal uses its direct expected integer type or the typed peer of a binary operation under [7](07-expressions.md), otherwise `i32`. An explicit integer conversion accepts the exact unsuffixed magnitude including any direct sign. An unsuffixed float defaults to `f64`. Out-of-range literals are errors. An annotation constrains a literal, array, constructor, product or arm directly. It does not silently widen the already typed operands of a binary expression. Resolve those operands before applying the destination conversion.

Infer an unannotated array from a nonempty sequence of equal element types after literal inference. Reject ragged shapes. A variant without a qualifier needs an expected enum. An expected product or array supplies the expected type of each component. All value-producing branches require one common type after contextual literal typing and lossless coercion. Diverging paths contribute no value. Reject ambiguity and ask for an annotation.

`let a:u8 = 255` is valid. `let b:u8 = 256` is invalid. `let c = None` lacks an element type. `let d:?u8 = None` is complete.

**Implemented.** [Current scalars](../TurboWAT-0.8.md#implemented-integer-types) include integer widths and checked bool. Comparisons yield i32, size aliases still use 32 bits, and void results currently have no usable value. [Type descriptors](../../design/TYPES.md) are compiler-local. Do not serialize their numeric IDs as public identity.

---

[Modules, packages and interfaces](04-modules.md) ← · [Contents](README.md) · → [Values, places and initialization](06-values.md)
