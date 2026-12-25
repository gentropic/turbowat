# 10. Arrays, slices and Unicode

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** An array holds a fixed number of consecutive elements by value. A slice borrows a contiguous range. Copying a shared slice copies its descriptor. Neither slicing nor indexing allocates. Memory bounds alone cannot establish that an access stays inside the borrowed object.

**Proposed.** Require a positive representable constant count for `[N]T`. For arrays and slices, `.len` gives the element count as `usize`. Evaluate the base, then index or lower and upper bounds in order. Each index must be an integer. Compare mathematical values before any narrowing. Require `0 <= i < len` or `0 <= lo <= hi <= len`. Trap before access on failure. Check address scaling separately. An implementation may diagnose a guaranteed trap, preserving the distinction from ill-formed source.

`a[lo:hi]` excludes `hi`. Omitted bounds are zero and the captured length. `a[:]` creates a shared slice by default. An expected `[]mut T` requires a writable base and an exclusive loan. Slicing a borrowed slice retains the original storage lifetime. An empty range at the end is legal even if its mathematical end address cannot fit a pointer. Represent empty views with offset zero in [C](C-layout.md). No element access through one succeeds.

## Bytes and text

**Specified.** `'x'` is a `u8`. `b"..."` is a static `[]u8`. `"..."` is a static `str`. Neither has an implied terminator. A `str` guarantees valid UTF-8 for its lifetime. Its length counts bytes. `bytes(s)` borrows the same bytes. Direct integer indexing and slicing of `str` are ill-formed. Iterate by scalar or validate a byte subslice.

`utf8(data)` validates a shared byte slice and yields `?str` borrowing its source. Reject bad continuation bytes, overlong forms, surrogate encodings, truncation and values above U+10FFFF. Embedded zero is legal. While the text is live no writable alias may invalidate it. Validation can be linear. Reusing the resulting text needs no second scan.

```tw
const s = "é!"
const raw = bytes(s)
const middle = utf8(raw[1:])
```

Here `s.len` is 3, scalar iteration visits two values and `middle` is `None`. The fragment assumes a function body. Follow it with `_ = middle` to acknowledge the absence under [12](12-errors.md). A checked `s.slice(lo,hi)` returns `?str` with the same origin. Reject reversed or out-of-range byte offsets and boundaries inside a scalar with `None`. In validated UTF-8 an in-range boundary is the end or a byte other than a continuation byte. Check both endpoints in constant time, including empty ranges. For `"é!"`, `slice(0,2)` succeeds and `slice(1,1)` fails. A library `String` owns storage and lends `str` under the same rules.

Grapheme segmentation, normalization, replacement on malformed input and a growable string belong to libraries. A byte counter and a character counter therefore have distinct contracts.

**Implemented.** [Slice tests](../../../tests/slices.test.js), [stdio](../../../src/libwat/stdio.tw) and [wc](../../../src/twbox/wc.tw) exercise byte storage. [Library conventions](../../LIBWAT.md) describe raw descriptors. A raw `view` requires separate justification under [19](19-boundaries.md). Existing byte strings provide no text invariant.

---

[Records, variants and matching](09-data.md) ← · [Contents](README.md) · → [Control flow and iteration](11-control.md)
