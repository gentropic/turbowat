# 6. Values, places and initialization

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** A value is the result of evaluation. A place identifies storage, its type, access permission and lifetime. A variable, a dereferenced reference, a field of a place and an indexed element of suitable storage may denote places. Reading a copyable place yields a value. A call result can have storage without becoming a writable destination.

**Proposed.** All locals require initializers. Evaluate an initializer once, validate it, then introduce its names. Evaluate array elements and record field expressions in written order. A failed initializer introduces no partially initialized binding. Declaration order determines field layout independently of expression order.

## Copy and replacement

Records, arrays, variants and products with copyable components copy by value. The destination is independent, except for shared handles or views inside it. A shared view copies access to the same storage, retaining lifetime obligations. Exclusive borrows and owners are affine under [13](13-borrows.md). There is no implicit deep copy of an owned allocation.

Consider `a[index()] += delta()` with an i32 element.

1. Locate the base and evaluate the index once. Perform access checks immediately.
2. Snapshot the previous element value.
3. Evaluate `delta()`, compute the sum, check the conversion and store once.

A failed check in step 1 prevents `delta()`. A later failure does not commit the replacement. Completed effects of evaluating the operands remain. For simple assignment omit the old-value read. Conflicting access to a reserved destination through another mutable loan is forbidden. A source may read the old value before the store.

For destructuring assignment, evaluate the right side once, stage the components, validate every conversion, then commit together with respect to source evaluation. Initially allow only distinct mutable local names and discards. `x,y = (y,x)` swaps two values. `x,x = (1,2)` is an error. No cross-thread atomicity follows.

## Initialization is a type rule

A contextual `[]` for a fixed array repeats the element's defined zero value. Bit fields have all bits clear. Integers and floats have positive zero, bool has false, rune has U+0000, unit has `()`, optional has `None`. Products, arrays and records have a zero value only if all components do. Other enums, results, owners and references have no implicit zero. Require explicit initialization for them. An empty slice can still borrow an empty range.

`let a:[4]?i32 = []` produces four absences. `let b:[4]Result[i32,i32] = []` fails. A zero memory image alone proves no semantic invariant.

**Implemented.** [Initializers](../../../compiler/frontend/initializers.tw) and [replacement logic](../../../compiler/frontend/values.tw) already support nested value copies. Zero fill currently makes an array of `Result(i32,i32)` contain `Ok(0)`. The candidate intentionally changes this. A compiler may elide copies with proof of equivalent observations and should report expensive transfers on request.

---

[Types, identity and inference](05-types.md) ← · [Contents](README.md) · → [Expressions, conversions and operators](07-expressions.md)
