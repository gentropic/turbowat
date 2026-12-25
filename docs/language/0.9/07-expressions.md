# 7. Expressions, conversions and operators

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** Evaluate operands once, left to right, except where a control operator deliberately skips an operand. Apply the [precedence table](B-words.md). Arithmetic semantics cannot vary with optimization level or whether the compiler folds an expression.

**Specified.** Conditions, `!`, `&&` and `||` require bool. Comparisons and logical operations yield bool. `false && rhs` and `true || rhs` skip `rhs`. With two booleans, `&`, `|` and `^` compute eager AND, OR and XOR. Evaluate both operands in order unless the first fails. With two integers these operators combine bits. Reject mixed bool and integer pairs. `bool(i)` accepts only zero or one. `i32(b)` yields zero or one. Test a flag with `(flags & mask) != 0`.

## Integer operands

**Specified.** Resolve each binary expression locally. If one operand is a typed integer and the other a bare unsuffixed integer literal, give the literal that type or diagnose an out-of-range value. This works on either side. A directly negated literal includes its sign. A suffix fixes the operand type. Otherwise unconstrained literals default to `i32`. The assignment destination cannot widen an already typed operation.

Except for shifts, choose the smallest integer type whose range contains both operand types' complete ranges. Equal types stay unchanged. Use that common type for arithmetic and bitwise results and for comparing operands. Never use a machine-dependent minimum width. Reject a missing common type or unavailable required width.

| Pair | Common type |
| --- | --- |
| `u8`, `u8` | `u8` |
| `u8`, `u16` | `u16` |
| `i8`, `i16` | `i16` |
| `u8`, `i8` | `i16` |
| `u16`, `i32` | `i32` |
| `u32`, `i32` | `i64` |
| `u64`, `i64` | Requires explicit conversion |

For `a:u8` equal to 200, `a+100` is 44 of type `u8`. Reject `a+300`. Both `a+300u16` and `u16(a)+300` give 500. `u16(a+100)` widens 44. `let x:i64 = n*n` for `n:i32` equal to 50000 widens -1794967296. `i64(n)*n` gives 2500000000.

## Arithmetic

**Specified.** Addition, subtraction, multiplication and negation reduce modulo 2^W at the operation's width W. Interpret signed results in two's complement. Signed overflow is defined. Complement and unary negation on typed operands preserve width. `~u8(255)` is zero. Shifts retain the left type and use the low log2(W) bits of an independently typed integer count. `<<` discards high bits. `>>` follows signedness and `>>>` zero-fills.

Integer division truncates toward zero. The remainder (`%`) has the dividend's sign or is zero. Zero divisors trap. Signed minimum divided by minus one traps, with remainder zero defined independently. Neither remainder nor bit operations accept floats.

**Specified.** Offer checked, saturating and overflow-reporting arithmetic through functions. Internal layout, allocation, scaling and bounds calculations must use checked arithmetic or a proof of representability. A wrapped source expression supplies its actual value. The allocator cannot recover a lost high bit from an already wrapped byte count. Prefer APIs accepting count and element size separately.

**Proposed spellings.** For addition, subtraction and multiplication, `checkedAdd` and its counterparts return `?T` with absence on overflow, `saturatingAdd` clamps to the appropriate endpoint and `overflowingAdd` returns the modular result and a boolean overflow flag. Apply the same operand typing as the operator. No extra arithmetic syntax is required.

## Conversion

**Specified.** Require full range containment for implicit integer conversion except contextual literals. An explicit integer conversion `T(x)` takes the mathematical integer modulo the destination width's power of two, then interprets those bits as T. For a bare unsuffixed literal convert its exact value directly. Thus `u8(300)` yields 44, `i8(255)` gives -1 and `u32(-1)` gives 4294967295. Reject `let b:u8 = 300`. A suffix must still fit its own type. `bits[T](x)` preserves bits between equal-width integer types only.

`rune(i)` checks scalar validity. Converting a rune to an integer checks the destination range. No implicit integer/float mixing. [17](17-numerics.md) defines floating conversions. Equality applies to matching bool, rune and unit values, and numeric operands under the common-type rule. Ordering applies to numeric operands and runes. No chained comparisons or implicit composite comparisons.

**Proposed.** Apply ordinary assignment compatibility to a compound operation's result. Thus `a += 100` wraps at u8 width for `a:u8`, while `a += 300u16` requires rewriting with explicit narrowing.

```tw
if n != 0 && 12/n > 1 { return true }
return false
```

At zero this returns false. Replacing `&&` with eager `&` between the parenthesized comparisons would trap.

**Implemented.** [0.8 arithmetic](../TurboWAT-0.8.md#i32-operations) wraps many results, uses different signedness and narrowing rules and lacks these short-circuit operators. Migration must check the width of intermediate expressions, casts previously used as guards and the effects of eager predicates.

---

[Values, places and initialization](06-values.md) ← · [Contents](README.md) · → [Functions, receivers and results](08-calls.md)
