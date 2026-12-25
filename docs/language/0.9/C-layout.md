# C. Object and call layouts

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Proposed — layout L1.** A candidate public value layout for new interfaces. Never infer it from a module version or silently apply it to existing packed data. Choose W = 4 for wasm32 and 8 for Memory64, in bytes. All integers, tags and float bit patterns are little-endian.

| Object | Size | Alignment |
| --- | --- | --- |
| `void` | 0 | 1 |
| `bool`, 8-bit integer | 1 | 1 |
| 16-bit integer | 2 | 2 |
| `rune`, 32-bit integer or float | 4 | 4 |
| 64-bit integer or float | 8 | 8 |
| Reference, size alias | W | W |
| Slice, `str` | 2W, offset then count | W |

Booleans encode 0 or 1. Validate runes before use. A reference is an offset in an agreed memory with an external lifetime contract. Zero is a possible address. Empty descriptors use offset zero. Offsets carry neither allocator identity nor authority. A descriptor cannot be transferred as an ordinary value across independent memories.

## Composition

Start a record or product at cursor zero. For each member in declaration order round the cursor up to its alignment, assign its offset and advance by its size. Round final size up to maximum alignment, defaulting to 1. An array inherits element alignment and has size count times element size. Unit elements still have bounds. Do not derive object identity from zero-sized offsets.

Use a four-byte unsigned case index starting at zero in declaration order. Reject more cases than the encoding permits for L1. Align a common payload area after the tag to the maximum payload alignment. Reserve the maximum payload size, then round the whole to the greater of four and payload alignment. No implicit niche optimization. Canonical outbound copies zero padding and inactive bytes. Never expose uninitialized local padding. Ignore inactive bytes when reading. `?i32` occupies eight bytes. `Result[void,i64]` has payload offset 8 and size 16.

**Implemented.** [Sample](../../../examples/packed.tw) uses seven bytes under the packed implementation with offsets 0, 1, 3, 5, 6. Under **proposed** L1 the offsets are 0, 2, 4, 6, 7 and the size is 8. Two elements require 16 bytes. An existing seven-byte wire record needs an explicit codec or its original layout.

## Extents and calls

**Proposed.** Use exact arithmetic or equivalent checked operations. Sizes and offsets must fit `usize`. For capacity C in bytes, base B and size S require `B <= C` and `S <= C-B` and appropriate alignment. C can be 2^32 on wasm32. Checking a single byte at 0xffffffff then succeeds. Checking two fails. Never compute a wrapping end.

Keep the [ABI v1](../../design/ABI.md) subset separate. `direct32` passes i32 leaves in declared order and returns one data word. `area32(out,args)->status` takes disjoint private aligned result and argument areas in the callee's memory. Empty areas pass zero. The caller snapshots and packs input leaves in declaration order, four bytes each. On status zero validate every output before committing the ordered tuple. On nonzero discard the staging area. A trap returns no status. An ordinary `Err` is application data in a convention supporting that type. A raw callee may already have touched staging memory.

**Open.** Negotiate a new identifier before extending those physical forms to arbitrary L1 values, Memory64, ownership or shared loans. No universal platform C layout is implied.

---

[Words and precedence](B-words.md) ← · [Contents](README.md) · → [Lowering examples](D-lowering.md)
