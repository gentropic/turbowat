# Type system and layout

This is the implementation plan. Today's lexer and statement modules still
mix name lookup, shape, slot arithmetic and emission. The first change is
to give the existing types a common description while preserving the
programs in [the toolchain suite](../../tests/test_toolchain.py).

## Semantic operations

A type ID identifies a declared type within a compilation unit. Reserve
IDs for i32 and byte views. Give each structure declaration its own ID,
even when its fields match another declaration. Intern fixed arrays by
element type and count. Use a compact, append-only descriptor table with
a lookup interface that can read from bounded storage or a disk window.
A streaming implementation may walk prior records again. Measure the
cost of a lookup before adding a cache.

Keep these questions separate in the compiler.

| Operation | Result |
| --- | --- |
| Resolve a type name or array description | Type ID or a diagnostic at the source position |
| Look up a member | Field type and ordinal, with the declaring type checked |
| Check assignment | Type compatibility, writable destination and value-copy requirement |
| Select a layout | Checked size, alignment, field offsets, element stride and representation for a target |
| Locate a value | Local range, memory address or temporary, with lifetime and mutability |
| Lower an operation | Wasm instructions, checks and explicit copies |

Local IDs never cross a unit boundary. An exported signature needs stable
type identity, versioned interface information and a defined calling
convention. A public structure name must include its defining unit. Check
signatures before linking, even when two lowered parameter lists are i32.
Keep executable behavior in Wasm. Optional custom sections may carry
diagnostics and interface information. If linking requires missing type
information, diagnose that before linking.

## First changes and evidence

1. Route declaration, lookup, copying and field selection through the same
   queries in LEX. Start with i32, views and named structures. Preserve
   nominal rejection, nested paths, diagnostic positions and identical
   application Wasm. Exercise the last valid descriptor and exhaustion.
2. Add array descriptors. Check size products and sums before arithmetic
   wraps. Preserve constant-time indexing at fixed element width. Evaluate
   an index once. Stage overlapping assignments before committing writes.
3. Separate frame allocation from the semantic queries. Define how host
   buffers and compiler memory coexist, how recursive calls acquire and
   release frames and how exhaustion traps. Test disjoint lifetimes,
   reentry, dynamic indices and a raw buffer next to a checked view.
4. Specify structure parameters and results across units before enabling
   methods. Test a returned modified copy, an incompatible layout and a
   nested receiver with a side effect. Associated functions get static
   resolution. The receiver must evaluate once. Prefer composition.

At each step compare Wasm, 8086 and x86-64 results, code size, peak live
storage and DOS process size. Keep the general model independent of the
24-slot implementation. A capacity error should identify the exhausted
resource separately from an invalid program.
