# 7. Expressions, conversions and operators

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** Evaluate operands once, left to right, except where a control operator deliberately skips an operand. Apply the [precedence table](B-words.md). Arithmetic semantics cannot vary with optimization level or whether the compiler folds an expression.

**Proposed — D05 and D06.** Comparisons and `!` produce bool. Conditions, `!`, `&&` and `||` require bool. `false && rhs` and `true || rhs` skip `rhs` entirely. Bitwise `&`, `|` and `^` are eager integer operations. No implicit bool-to-integer conversion. `bool(i)` accepts exactly zero or one, and `i32(b)` yields zero or one. Test a flag with `(flags & mask) != 0`.

## Integer operations

Promote sub-32-bit operands to `i32` for ordinary arithmetic, bitwise operations, shifts and comparisons. Preserve explicit larger widths. For two operands other than shifts, choose the narrowest of `i32`, `u32`, `i64`, `u64` representing both full promoted ranges. Thus `i32` with `u32` gives `i64`. Reject `i64` with `u64` unless the author converts. A profile without the necessary width must diagnose the requirement. After promotion, two unsigned operands of equal width retain unsigned interpretation. In particular, two `u16` operands first become `i32`. Unary minus requires a signed type after promotion, except for forming signed literals. Complement preserves the promoted bit width.

The default operation traps on out-of-range addition, subtraction, multiplication or negation. Explicit `wrapAdd`, `wrapSub` and `wrapMul` compute modulo the result width and reinterpret the bits. Their promoted argument rules match ordinary arithmetic. `wrap8`, `wrap16` and `wrap32` return the low bits as `u8`, `u16` and `i32` respectively. Use an explicit bit reinterpretation for another signedness. This choice has real cost on small targets and awaits review.

Division truncates toward zero. The remainder has the dividend's sign or is zero. Zero divisors trap. Signed minimum divided by minus one traps, with remainder zero defined independently. Shifts take the promoted left width W and the low log2(W) bits of the integer count. `<<` discards high bits. `>>` follows signedness. `>>>` zero-fills. Shifts retain the promoted left type.

## Conversion

Implicit integer conversion requires range containment, apart from directly contextualized literals. Explicit numeric `T(x)` checks mathematical representability at runtime. Required constant failures are diagnostics. `bits[T](x)` preserves bits between equal-width integer types only. `rune(i)` checks scalar validity. Converting a rune to an integer checks the destination range. No implicit integer/float mixing. [17](17-numerics.md) defines explicit floating conversions.

Equality applies to matching bool, rune and unit values, and numeric operands under the common-type rule. Ordering applies to numeric operands and runes. Composite comparison requires an explicit operation. No chained comparisons. The remainder operator is `%`. Neither it nor bit operations accept floats. For compound assignment only, convert the result back to the destination type with a checked conversion before writing. An ordinary replacement requires an implicit conversion or a source-written cast.

```tw
if n != 0 && 12/n > 1 { return true }
return false
```

At zero this returns false. `let x:i64 = n*n` with `n:i32` and `n=50000` traps before widening. `i64(n)*n` succeeds. `u8(i32(300))` traps at runtime, or fails during required constant evaluation.

**Implemented.** [0.8 arithmetic](../TurboWAT-0.8.md#i32-operations) wraps many results, uses different signedness rules and lacks these short-circuit operators. Existing compiler and fixed-point code deliberately use wrapping. Migration must classify those sites. A native backend must check before committing effects even when its instruction would silently wrap.

---

[Values, places and initialization](06-values.md) ← · [Contents](README.md) · → [Functions, receivers and results](08-calls.md)
