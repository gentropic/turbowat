# 12. Errors, cleanup and traps

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** Failure in the application domain is a value. Absence uses `?T`. A reason uses `Result(T,E)`. A trap terminates the current invocation. There is no source-level trap handler or guaranteed stack unwinding.

**Proposed.** `try expr` evaluates its unary operand once. `Some(v)` and `Ok(v)` yield `v`. On `None` return absence from an optional function. On `Err(e)` return failure from a result function with identical error type. Success types may differ. Reject family changes, propagation into a product and implicit error conversion. Translate with an exhaustive match. A failed operand bypasses the rest of the expression, including pending stores.

A standalone `try f()` explicitly discards the successful value if discardable. A direct optional or result cannot silently disappear. Require inspection by match, propagation, transfer to another checked binding, call or return, or explicit `_ = expr`. Track the obligation on each normal path until one such use. Reject overwriting or leaving an unconsumed binding, including a parameter. A copy to another binding transfers the checking obligation to that binding. Returning, storing in a constructed aggregate or transferring to an ordinary parameter also consumes the obligation. Addressing an array of results creates no fresh obligation until an element is read. Merely taking an address does not discharge it. This rule checks direct fallible values, without recursively proving that a collection's elements were inspected.

## Exit protocol

**Proposed.** Register a cleanup only when execution reaches it. It belongs to the innermost lexical block. On every structured exit execute eligible registrations in reverse order, inner scopes first. `defer` always qualifies. `errdefer` qualifies only for a function exit delivering outermost `Err` or `None`, including explicit returns. A normal inner block exit retires its actions permanently. `break` and `continue` are normal exits.

A deferred call resolves and saves its receiver and arguments immediately, extending loans until execution or retirement. Invoke a void function at exit. A deferred block observes its captured places at exit. Those places must remain initialized and accessible then. Forbid outward control transfers, propagation and further registration inside cleanup. A failure-only deferred call cannot own a release-required argument unless the normal path also disposes of it. If capture would move the only owner into a conditional action, reject it. Use a deferred block borrowing the binding on failure and transfer ownership explicitly on success. Handle cleanup errors explicitly. Stage the return value before cleanup and publish after success. A trap at any point stops remaining cleanup. Completed host effects persist.

```tw
fn save(x:i32) -> ?i32 {
    defer log(1)
    errdefer log(2)
    if x == 0 { return None }
    defer log(3)
    return Some(x)
}
```

With a void logger, zero logs 2 then 1. Otherwise log 3 then 1. A host reclaiming an entire instance after a trap must account separately for external resources.

**Implemented.** [cleanup.tw](../../../examples/cleanup.tw) encodes the traces as 4221 and 231 at inputs 0 and 1. It permits an ignored integer from a deferred call. [scoped.tw](../../../examples/scoped.tw) demonstrates error translation. [cat](../../../src/twbox/cat.tw) uses failure cleanup. [Tests](../../../tests/cleanup.test.js) cover current lowering. The proposed checking obligation is stronger.

---

[Control flow and iteration](11-control.md) ← · [Contents](README.md) · → [Memory, loans and lifetimes](13-borrows.md)
