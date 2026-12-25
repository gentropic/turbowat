# B. Words and precedence

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Proposed.** Use [2](02-source.md) for source encoding and token boundaries. The following table exhausts dedicated words of the candidate grammar. Distinguish forbidden declarations from lexical keywords so qualified field names remain usable.

| Class | Spellings |
| --- | --- |
| Keywords | `as break catch comptime const continue defer else enum errdefer export false fn for if import in let match mut orelse return struct true try unsafe while` |
| Special forms | `alignof offsetof sizeof` |
| Contextual words | `Copy Integer from packed align extern bitfield` |
| Built-in types | `bool void rune str i8 i16 i32 i64 u8 u16 u32 u64 isize usize f32 f64 Option Result` |
| Built-in functions | `bits bytes utf8 load32 store32 view div_u` |
| Ordinary names | `private namespace self var scan len Some None Ok Err` |

Keywords and special forms never match `ID`. Built-ins lex as identifiers and cannot be rebound in ordinary declaration scope. `div_u` is reserved for migration diagnostics. Use `u32` division instead. `len` is a property on arrays, slices and text. `_` alone is its own token. A parameter named `private` is valid. `private fn f() {}` fails at module scope.

## Numeric tokens

`INT` consists of digits in the selected radix with optional separators and an optional `i8 i16 i32 i64 u8 u16 u32 u64` suffix. Hex digits include both cases A through F. `FLOAT` starts with decimal digits, optionally followed by a point and decimal digits, optionally an `e` or `E`, optional sign and mandatory decimal exponent digits, then optional `f32` or `f64`. At least one of fraction, exponent or float suffix must occur. A hex sequence ending in `f32` remains hexadecimal. Separators cannot straddle punctuation. `BYTE`, `STRING` and `BYTES` follow [2](02-source.md).

## Binding power

Strongest first. Binary groups associate left unless marked otherwise. Apply [7](07-expressions.md) after parsing. Compound assignment uses its corresponding binary operation and ordinary assignment compatibility, evaluating the place once.

| Level | Operators | Rule |
| --- | --- | --- |
| 12 | `.` `.*` call index slice specialization | chain left |
| 11 | `- ! ~ & &mut try` | prefix right |
| 10 | `* / %` | multiplicative |
| 9 | `+ -` | additive |
| 8 | `<< >> >>>` | shifts |
| 7 | `&` | eager boolean or bitwise AND |
| 6 | `^` | eager boolean or bitwise XOR |
| 5 | `\|` | eager boolean or bitwise OR |
| 4 | `== != < <= > >=` | nonassociative |
| 3 | `&&` | conditional AND |
| 2 | `\|\|` | conditional OR |
| 1 | `orelse catch` | fallback or handler under [12](12-errors.md) |

`a & b == c` groups as `(a & b) == c`. `try f()+g()` propagates before calling `g`. `a < b < c` fails. Assignment, ranges, separators, argument labels and arm arrows are grammar delimiters outside this hierarchy. A comma creates a product only in the contexts specified by [A](A-grammar.md).

---

[Grammar](A-grammar.md) ← · [Contents](README.md) · → [Object and call layouts](C-layout.md)
