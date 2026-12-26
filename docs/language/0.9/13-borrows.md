# 13. Memory, loans and lifetimes

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Safe code must be unable to observe uninitialized, freed or out-of-range storage. An address alone carries no authority. A borrow grants access to a live object for a bounded period. The implementation may prove the bound or check an explicit runtime handle.

**Specified.** A shared loan `&x` grants reads and excludes writes. An exclusive loan `&mut x` requires writable storage and excludes competing access including reads through the original binding. `p.*` denotes the borrowed place. A write through it requires an exclusive loan. Postfix dereferencing evaluates its operand once. An exclusive loan permits reborrowing with equal or weaker permission, suspending incompatible uses of its parent. No nullable references. Use an option. At a parameter expecting a reference, a place of the exact referent type may borrow for the call. Passing a compatible exclusive reference to such a parameter reborrows it. An array place implicitly lends its full extent to a matching slice parameter. An exclusive slice requires writable storage. This borrows without copying elements. No temporary survives its full expression except as explicitly provided for iteration.

## Checking

Track each reference, slice and text value back to possible storage roots, including through aggregates, copies, calls, matches and returned products. Different record fields and distinct constant array indices are disjoint. Otherwise assume overlap within a root unless a checked library operation proves disjoint ranges. A loan lasts through its last possible use on each path, including deferred actions and uses through derived values. At joins union possible origins and outstanding loans. Iterate loop facts to stability. Reject a conflicting access or escape, identifying both the origin and the use.

An exported signature conservatively ties each returned borrow to all input borrows, including those inside parameters. With no input borrow only static shared storage may escape. An exclusive result must derive from exclusive input. Multiple returned exclusive loans must be provably disjoint. Unless the interface records such a proof, the caller treats their possible roots as overlapping and cannot use them concurrently. Check the body against this contract. Taking a reference to a by-value parameter's own local storage cannot satisfy it. A caller must retain all possible roots. Infer a single input origin without annotations. For multiple possible origins, keep the conservative rule unless a narrower contract is proved.

**Proposed spelling.** `fn lookup(table:&Table,key:str) -> str from table` permits the result to depend only on the table loan or static data. Verify every return path and publish the relation. Reject returning `key`. The key loan may end at the call if it has no other use.

```tw
fn head(a:[]u8) -> []u8 { return a[:1] }
fn bad() -> []u8 {
    let a:[2]u8 = []
    return head(a[:])
}
```

`head` traps on empty input. Reject `bad` even though the access is in bounds.

## Moves

**Proposed.** Moving an affine value consumes its binding. Use, copy or a second move requires definite reinitialization on every incoming path. Initially move whole bindings only, including whole products during destructuring and whole subjects during matching. Do not implicitly move out of indexed storage. Ending a loan costs no runtime operation. Ending ownership has the explicit obligations of [14](14-allocation.md).

**Implemented.** [Borrow regressions](../../../tests/borrow.test.js) cover existing slice restrictions. In 0.9 a named local shared slice prevents writes to its source array through the end of its scope. Nested scopes release only their own loans. Array iteration also protects its source for the loop body. [TW0053 tests](../../../tests/recovery09.test.js) check rejection inside the scope and allow writes afterwards. This broader analysis needs independent tests for loops, stored descriptors, cross-module return origins and deferred uses. Small compilers can spill control-flow facts and revisit loops.

---

[Errors, cleanup and traps](12-errors.md) ← · [Contents](README.md) · → [Allocation and resources](14-allocation.md)
