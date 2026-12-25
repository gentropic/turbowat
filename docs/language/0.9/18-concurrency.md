# 18. Concurrency, atomics and suspension

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** The baseline execution model is sequential. Calls may synchronously re-enter through a host only if the binding permits it and all live access restrictions remain satisfied. No implicit thread, event loop, parallel iterator or scheduler is required.

**Proposed.** Start with isolated instances communicating by copied messages. Sending a value snapshots its transferable contents before publication. No raw offset, reference, slice or host handle crosses this boundary by copying its bits. A binding can explicitly serialize bytes and rebuild a view over new storage. Message queues declare ordering and how they report capacity exhaustion. Completion and cancellation are explicit outcomes.

## Optional shared memory contract

**Proposed.** In a shared-memory extension, designate shared cells at creation. Initially allow only naturally aligned 32-bit or 64-bit integer atomics in shared regions. Require validated memory and synchronization capabilities. Reject overlapping mixed widths and ordinary access to these cells, including via a host adapter. Private data remains isolated. No safe sharing of ordinary mutable records.

Loads, stores and read-modify-write operations are sequentially consistent in one total order respecting each participant's program order. A load sees the most recent preceding write to that cell or the initial value. Compare-exchange returns the old value and updates exactly on equality. Atomic addition wraps at cell width and returns the previous bits. Two increments from zero return 0 and 1 in some order, leaving 2. Separate load and store can lose an increment.

Reject a target without a conforming implementation before execution. Splitting a 64-bit atomic into ordinary half-width accesses is unsound. No fairness, scheduling or lock-free progress guarantee.

## Suspension

**Proposed.** A synchronous function cannot silently suspend. Keep asynchronous adapters outside it, returning an explicit pending handle when necessary. Persist owned state across polls. No outstanding frame loan may survive suspension. Model cooperative cancellation as a declared failure at a poll boundary, subject to ordinary cleanup. Forcible termination has trap-like cleanup guarantees. A host must reclaim outstanding registrations before destroying their storage.

**Open.** Surface syntax, structured tasks, shared non-atomic data, waiting, wakeups, async component adapters and cancellation races remain outside the grammar. The contracts above constrain experiments. They confer no current compiler support.

---

[Numerical computing and SIMD](17-numerics.md) ← · [Contents](README.md) · → [Unsafe operations, hardware and FFI](19-boundaries.md)
