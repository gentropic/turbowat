# C. Object and call layouts

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Use natural alignment by default and support explicit packing, raised alignment, bit-level representation and named foreign layouts. Preserve declaration order. Layout identity travels with the interface. Existing binary layouts retain their identifiers.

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

## Layout declarations

**Proposed syntax and encoding.** An unqualified record uses L1. `packed struct` places fields consecutively with record alignment one. Nested values retain their own internal padding. Lower unaligned field reads and writes safely. Reject forming an ordinary reference unless alignment is guaranteed. `align(N) struct` raises record alignment to a constant power of two at least as large as natural alignment. Keep field offsets and round the stride up. Check size and rounding before committing layout.

`extern(C) struct` requests the selected target's C ABI. Require a supported, identified ABI and representable fields. Reject an unavailable contract rather than guessing native packing. The three modifiers are mutually exclusive. Arbitrary byte offsets and foreign bit-field conventions remain open. Use named padding or an explicit codec where necessary. None of these declarations grants device access or selects a network byte order.

## Bit fields

**Specified.** Define bit positions independently of host compiler conventions. Include backing width and member ranges in interface compatibility checks. Require explicit hardware access rules under [19](19-boundaries.md).

**Proposed.** A nominal bit field occupies one unsigned fixed-width storage word with that word's L1 alignment. Each field names a nonempty half-open range of unsuffixed decimal bit indices. Use `u8`, `u16`, `u32` or `u64` as the backing type. Bit zero is the least significant bit of the decoded integer. Require distinct names, no overlap and endpoints within the word. No automatic spill to a second word.

```tw
bitfield Flags:u16 { mode:0..3, ready:3..4, channel:8..16 }

fn activate(p:&mut Flags) {
    p.*.ready = 1
}
```

Read a field as a zero-extended value of the backing type. A write checks the value against the field width, trapping before storage if it does not fit. Replace just that range. Construct with record syntax, supplying every field once and zeroing unnamed bits. When decoding all bit patterns are valid and gaps survive field updates. For a full-width field use the entire word mask. Shifting by the word width would give the wrong mask under [7](07-expressions.md).

For `Flags{mode:5,ready:0,channel:18}`, the initial word is `0x1205`. Activating gives `0x120D`, stored as bytes `0D 12`. Attempting to write 8 into `mode` traps. A bit field member has no separate byte address. Reject borrowing it and applying `offsetof` to it. Treat the backing word as one place for loan conflicts. Ordinary read-modify-write provides no atomic or volatile guarantee.

## Extents and calls

**Proposed.** Use exact arithmetic or equivalent checked operations. Sizes and offsets must fit `usize`. For capacity C in bytes, base B and size S require `B <= C` and `S <= C-B` and appropriate alignment. C can be 2^32 on wasm32. Checking a single byte at 0xffffffff then succeeds. Checking two fails. Never compute a wrapping end.

Keep the [ABI v1](../../design/ABI.md) subset separate. `direct32` passes i32 leaves in declared order and returns one data word. `area32(out,args)->status` takes disjoint private aligned result and argument areas in the callee's memory. Empty areas pass zero. The caller snapshots and packs input leaves in declaration order, four bytes each. On status zero validate every output before committing the ordered tuple. On nonzero discard the staging area. A trap returns no status. An ordinary `Err` is application data in a convention supporting that type. A raw callee may already have touched staging memory.

**Open.** Negotiate a new identifier before extending those physical forms to arbitrary L1 values, Memory64, ownership or shared loans. No universal platform C layout is implied.

---

[Words and precedence](B-words.md) ← · [Contents](README.md) · → [Lowering examples](D-lowering.md)
