# 11. Control flow and iteration

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** Blocks execute their statements in order. `if` evaluates the condition once and executes the selected block, if any. `while` tests before each iteration. `break` exits the nearest enclosing loop. `continue` skips to its next iteration. Both require an enclosing loop in the same function. Leaving scopes runs the applicable [cleanup](12-errors.md).

**Proposed.** Conditions are boolean. A missing `else` completes normally on false. An `else if` tests only when preceding conditions failed. There is no implicit switch fallthrough. Match is defined in [9](09-data.md).

## Iteration

For `for i in lo..hi`, evaluate endpoints once, left first. Require a common integer type using [7](07-expressions.md), with an unsuffixed endpoint literal contextualized by the other endpoint. Bind successive values beginning at `lo` while strictly below `hi`. Reversed bounds give zero iterations. Advancing the last valid value reaches at most `hi`. Never compute `hi+1`. A range is loop syntax only.

For `for element in sequence` or `for index,element in sequence`, evaluate the sequence once. Borrow its storage shared for the loop, extending a temporary through loop exit. Visit array or slice elements in increasing order, copying each at iteration entry. Reject noncopyable elements in this form. For text, decode the next scalar into `rune` and bind its starting byte offset as the index. Other indices count elements. All index bindings have type `usize`. Loop bindings are fresh immutable locals. Use explicit indexed assignment when mutating an array.

```tw
fn count(s:str) -> usize {
    let n:usize = 0
    for r in s {
        if r == rune(0) { break }
        n += usize(1)
    }
    return n
}
```

For `"é\0x"` the result is one. An iteration's body cleanups precede stepping, retesting or leaving. No loop implicitly materializes a range or stores all decoded runes.

## Completion

**Proposed.** Check all statements for type correctness including unreachable text. Track normal completion, return, propagation, break and continue separately. A sequence can complete only along a path that completes every statement. Join alternatives by union. Treat loops as possibly empty except `while true`, which can complete normally only through a reachable break targeting it. Other than literal booleans, assume both condition outcomes possible. Never require a redundant trailing return after two returning branches.

**Open.** User iterators, mutable element iteration and labels need precise borrowing and exit rules. A library operation named `scan` grants no special control flow.

---

[Arrays, slices and Unicode](10-text.md) ← · [Contents](README.md) · → [Errors, cleanup and traps](12-errors.md)
