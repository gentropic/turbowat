# 14. Allocation and resources

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** No ordinary expression selects a global allocator. Local storage, explicit caller-provided buffers and static constants suffice for the core. A callee may need frames and temporary areas. Document those separately from user allocation. Allocating library calls make the source of storage and the failure path visible.

**Proposed.** A storage request identifies an allocator instance, size in bytes and positive power-of-two alignment. Reject zero size in the byte allocator. Check multiplication, alignment rounding and range ends before narrowing. Return an explicit error on invalid layout, unavailable storage or denied growth. Failure leaves existing owners valid and publishes no allocation. A host may retain pages grown while satisfying an ultimately unsuccessful request.

An allocation owns a disjoint live extent until consumed by release or transfer. Typed access requires initialization and valid representation first. No safe operation reads allocator headers or stale bytes. Release requires the exact live owner and originating allocator, with no outstanding loans. A release-required owner cannot be silently discarded, overwritten or left live on a normal exit. Move it to a caller, release it, or register its release. No implicit destructor. A fallible close needs an explicit error policy.

## Regions

**Proposed.** An arena allocates monotonically within an exclusive extent. A mark records the next allocation position and the arena's identity and epoch. Rewind accepts only a live mark from the same epoch and restores that position. Invalidate **all** outstanding handles and marks from that epoch, including those below the mark. Rewind is forbidden while a statically tracked loan remains live. A dynamic checked handle validates identity, epoch and extent on every recovery. Never wrap an epoch into reuse. Refuse the operation or retire the identity.

For example, allocate A, mark, allocate B and rewind. B's space can be reused. A's bytes remain reserved but the old checked handle fails. Preserving earlier handles would require more precise lifetime tracking. A raw numeric offset cannot provide this guarantee.

An optional heap may recycle individual extents. Its search strategy is a library property. Memory growth must preserve guest offsets and active loans. Host adapters must refresh cached host mappings before access following possible relocation.

**Implemented.** [Arena](../../../src/libwat/arena.tw) uses offsets, a private header and a frame bias. [Heap](../../../src/libwat/heap.tw) uses first fit and requires exact starts. [Request adapters](../../../src/libwat/alloc.tw) collapse several failures to absence. These low-level facilities alone cannot enforce the proposed ownership protocol.

**Specified direction.** Support generational handles in libwat for pools and graphs. Resolving a handle checks pool identity, slot occupancy and generation before lending the value. A loan prevents deletion during use. Reusing a slot invalidates its old handle, even if the address repeats. Retire a slot before generation reuse. A recycled pool identity must never validate stale handles. No generation checks are required for unrelated static borrows.

**Open.** Surface owner types, region splitting, reallocation and scoped access to uninitialized storage need a library contract before stabilization.

---

[Memory, loans and lifetimes](13-borrows.md) ← · [Contents](README.md) · → [Generics, constraints and interfaces](15-generics.md)
