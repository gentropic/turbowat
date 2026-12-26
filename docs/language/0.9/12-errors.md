# 12. Errors, cleanup and traps

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Failure in the application domain is a value. Absence uses `?T`. A reason uses `Result[T,E]`. A trap terminates the current invocation. There is no source-level trap handler or guaranteed stack unwinding.

**Specified.** `try expr` evaluates its unary operand once. `Some(v)` and `Ok(v)` yield `v`. On `None` return absence from an optional function. On `Err(e)` return failure from a result function with identical error type. Success types may differ. Reject family changes, propagation into a product and implicit error conversion. Translate with an exhaustive match. A failed operand bypasses the rest of the expression, including pending stores.

A standalone `try f()` explicitly discards the successful value if discardable. Reject a call statement silently dropping an option or result. Inspect, propagate, bind, transfer or explicitly discard it with `_ = expr`. An unused stored failure value warrants a diagnostic. Tracking inspection along every possible path is optional analysis. A release-required owner cannot be discarded, even explicitly.

**Specified.** `value orelse fallback` evaluates an option once and unwraps success. Evaluate the fallback only on absence. It must supply the payload type or exit. `result catch err { ... }` binds the error only in the failure branch. Success passes through untouched. Neither construct handles traps.

**Proposed grammar.** Support `port orelse 8080`, `lookup(k) orelse return None` and `read() catch e { report(e); return Err(e) }`. In the initial block form every reachable handler path must exit. Use `match` to recover with an alternative success value from a result.

**Implemented in 0.9.** [wc](../../../src/wc.tw) translates an input error and continues with the next file. [grep](../../../src/grep.tw) uses `options = select(options,n) orelse return messages.usage()`. A binding, simple local assignment or call statement can use a handler with local variables, nested handlers, both branches of an `if`, and exits to an enclosing loop. A failed assignment leaves the destination unchanged. A handler that can fall through is rejected with TW0056.

Inside a loop, `value orelse break` and `value orelse continue` exit or advance the nearest loop on absence. Both skip the rest of the expression and run the normal cleanups for scopes they leave. A counted loop advances once on continue. [tee](../../../src/tee.tw) uses `let count = chunk orelse break` to stop at EOF.

Inside a larger expression, including a call argument or return, the implemented `catch` handler form is a sequence of zero or more void calls followed by a return. Arbitrary nested statements in that position remain open. The [executable cases](../../../tests/recovery09.test.js) check effect order, cleanup and traps. Explicit discards `_ = expr` and `let _ = expr` evaluate once and introduce no name. Unused stored errors and release obligations still need analysis.

## Exit protocol

**Specified.** Register a cleanup only when execution reaches it. It belongs to the innermost lexical block. On every structured exit execute eligible registrations in reverse order, inner scopes first. `defer` always qualifies. `errdefer` qualifies only for a function exit delivering outermost `Err` or `None`, including explicit returns. A normal inner block exit retires its actions permanently. `break` and `continue` are normal exits.

A deferred call saves its receiver and arguments immediately. A deferred block observes captured places at exit. Check that each is available when needed. Forbid outward control transfers, propagation and further registration inside cleanup.

An `errdefer` releasing an owned binding registers a conditional obligation. The owner remains usable. It must still be available for every failure exit from that scope. Successful transfer retires the action. Reject an intervening move if failure could still reach the action without a live owner. Never release a transferred resource twice.

**Proposed implementation rule.** For `errdefer release(file)`, reserve the original owner in place, capture other ordinary arguments by value and consume the owner only on failure. Reject replacing the reserved binding, registering a second consuming action or leaving a loan live across release. Initially require a direct owner binding for this form. An inner scope retiring its failure action still has to account for the owner on normal exit.

Handle cleanup errors explicitly. Stage the return value before cleanup and publish after success. A trap at any point stops remaining cleanup. Completed host effects persist.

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

**Implemented.** [cleanup.tw](../../../examples/cleanup.tw) encodes the traces as 4221 and 231 at inputs 0 and 1. Edition 0.9 evaluates the receiver and arguments of a deferred call at registration. Direct arguments occupy hidden locals and area arguments keep their own frame storage. A deferred block reads the places at exit. Edition 0.8 retains late evaluation. An ordinary call may ignore an integer result. A discarded option or result requires explicit handling. [scoped.tw](../../../examples/scoped.tw) demonstrates error translation. [cat](../../../src/twbox/cat.tw) uses failure cleanup. [Tests](../../../tests/cleanup.test.js) cover current lowering. The proposed checking obligation is stronger.

---

[Control flow and iteration](11-control.md) ← · [Contents](README.md) · → [Memory, loans and lifetimes](13-borrows.md)
