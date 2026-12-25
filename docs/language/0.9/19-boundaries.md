# 19. Unsafe operations, hardware and FFI

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Proposed.** An `unsafe` block authorizes locally listed low-level operations. It grants no additional host capability. Name resolution, type checking, evaluation order, memory extent checks and ordinary trapping conversions still apply. A safe wrapper must establish the remaining invariants for every caller satisfying its signature. Violating an unchecked precondition leaves that execution outside the safe contract. Optimizers may not assume the violation unreachable to eliminate explicit checks or earlier effects.

## Raw storage

`load32(offset)` and `store32(offset,value)` access four little-endian bytes at a `usize` byte offset, producing or consuming `i32`. Permit unaligned ordinary linear access. `view(offset,count)` creates a shared byte slice. All three require `unsafe`. Check the entire extent before access using [C](C-layout.md). The author must justify allocation membership, lifetime, initialization, absence of competing access and permission. An in-bounds offset into someone else's stack frame fails that obligation. Do not manufacture a safe reference with a longer life than the backing storage.

```tw
fn getWord(pos:usize) -> i32 {
    unsafe { return load32(pos) }
}
```

This illustrates syntax. As a public safe wrapper it lacks proof of authority for arbitrary `pos`. Prefer a checked slice and explicit byte decoding. Hardware registers require a distinct capability with specified widths, alignment, volatility, barriers and faults. Ordinary memory access cannot substitute.

## Imports

**Proposed.** A foreign binding names both its module and external field, plus a local signature.

```tw
import "console" "put" fn emit(b:u8) -> i32
```

The build must supply an explicit binding contract including calling convention, memory identity, rights, access direction, retention, re-entry, traps, required services and ownership on every exit. Deny unresolved imports. Verify agreement before instantiation. Calls through an audited safe adapter use ordinary syntax. A raw binding requires an unsafe context. A label or default is source information and cannot change a foreign binary contract.

Validate incoming booleans, tags, lengths and text before exposure. Copy when storage is disjoint or lifetime cannot be guaranteed. A retained host pointer into movable memory needs a pin or owned copy. A C string adapter must separately address embedded zero and termination. A foreign failure status becomes a declared value or trap according to the adapter. No foreign exception may unwind through arbitrary guest frames.

**Open.** Exact binding-file syntax, pointer types, volatile operations and target calling conventions need separate specifications. Existing [platform bindings](../../design/HOSTS.md) do not imply these proofs.

---

[Concurrency, atomics and suspension](18-concurrency.md) ← · [Contents](README.md) · → [Profiles and capabilities](20-targets.md)
