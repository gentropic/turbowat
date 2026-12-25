# 17. Numerical computing and SIMD

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Proposed.** Numeric support is selected per [profile](20-targets.md). Represent `f32` and `f64` as IEEE binary32 and binary64. Parse a decimal significand with optional decimal exponent into an exact mathematical value and round once to the selected format, nearest with ties to even. Unsuffixed fractions use a directly expected floating type or `f64`. Reject finite literal overflow to infinity. Preserve signed zero, subnormals and rounded underflow.

For same-format operands support `+ - * /`, unary negation and comparisons with core Wasm semantics. Round at each operation. Mixed widths require explicit conversion. Integer to float and narrowing float conversions round to nearest, ties even, with overflow to signed infinity. Float to integer truncates toward zero then checks range, trapping on overflow, infinity or NaN. Widening a finite float is exact. Division by floating zero can yield infinity or NaN. Do not apply integer trap rules.

`0.0 == -0.0` is true. Their reciprocals have opposite signs. NaN compares unequal to everything including itself and all ordered comparisons involving NaN are false. For arithmetic or conversion producing NaN, observations may differ within the Wasm-permitted NaN set. Preserve bits on plain load, store and copy. Negation flips the sign bit. Portable serialization must choose a NaN policy.

## Arrays and acceleration

**Specified.** SIMD belongs in both Systems and Scientific. Scalar programs must stay meaningful without it. No implicit heap allocation or reassociation follows from a numerical profile.

**Proposed.** Nested fixed arrays are row-major with the rightmost index varying fastest. A slice of rows has whole rows as elements. A strided column requires an explicit descriptor or loop. A reduction visits elements in source order. Automatic vectorization must preserve each observable result, overlap behaviour, first trap and already completed stores. For example, a later lane fault cannot suppress an earlier scalar output. No implicit fused multiply-add, flush-to-zero or reassociation. Targets without hardware can use equivalent software.

[Fixed-point operations](../../../src/libwat/fixed.tw) illustrate a separate library concern. A port of a STAR93 kernel should state scale, intermediate width, tie handling and saturation. For a GSLIB reduction compare intermediate rounding and exceptional inputs as well as final error.

**Open.** Explicit vector types, lane masks, relaxed arithmetic, fused operations and reproducible transcendental libraries require their own feature contracts and reference vectors. SIMD availability alone grants no relaxed semantics.

---

[Constant evaluation](16-constants.md) ← · [Contents](README.md) · → [Concurrency, atomics and suspension](18-concurrency.md)
