# Memory and value calls

## Declaring the application memory

~~~tw
memory 1 8
frames 4096
export fn run(n:i32) -> i32 {
    let a:[1024]i32 = []
    a[0] = n
    let old = memgrow(2)
    if old!=-1 { store32(65536,a[0]) }
    return memsize()
}
~~~

Write `memory MIN [MAX]` or `memory64 MIN [MAX]` first. The decimal
counts refer to 65,536-byte Wasm pages. Omit MAX to request fixed
storage. Omit the declaration for the original fixed two pages.
Zero is valid. The module still exports its memory. Diagnostic 29
covers malformed limits, incompatible address operations and bad
partitions. The minimum must fit at instantiation. The maximum bounds
future growth. Neither number measures RAM used by the compiler.

`memsize()` returns the current page count. `memgrow(delta)` interprets
delta as unsigned and returns the previous size or -1. A zero delta
queries size. Growth can fail below the maximum. Failed growth preserves
the size and data. Newly accessible bytes start at zero. Host code must
refresh views after growth. In the example a successful call from a
fresh instance returns 3. A host with fixed storage returns 1.

### Layout

The optional `frames BYTES` directive follows the memory declaration.
BYTES defaults to 65,536 and must be positive, four-byte aligned and
within initial memory. Arrays and temporary copies own [0, BYTES).
Raw offset zero refers to physical byte BYTES. Growth extends only
the raw region. Views check their entire extent against the current
size. See [frame ownership](TYPES.md#frame-ownership) for recursion.
Without frames, raw addresses start at zero and legacy array allocation
still excludes raw operations.

A program can reserve raw offsets [0, 256) for static state, [256, 4096)
for an I/O buffer and [4096, end) for an arena. These are example
choices. The program owns the partition and initializes its static data.
The compiler has no global static-data allocator. The existing byte
filter adapters require raw origin zero and two initial pages for the
ABI header, input and output. Use an unframed module with those adapters.

### Target contracts

| Target | Storage and growth |
| --- | --- |
| Wasm32 | 0 through 65,536 pages. The engine supplies backing and can reject a reservation. |
| Memory64 | Wasm host only. Counts currently fit positive signed i32 or zero. The host may impose a smaller limit. |
| Raw x86-64 | RSI points at a zeroed reservation covering MAX pages. For growable memory the host also provides a persistent writable u32 at RSI minus four, initially zero. It holds the number of added pages. Preserve both across calls. |
| Linux ELF | The loader maps a demand-zero region for the maximum and the growth counter. The adapter relocates data beyond code as the image grows. A reservation can fail at load time. |
| Raw 8086 | Supply MIN pages. Two pages retain separate DS and ES mappings. Other sizes use contiguous memory starting at DS. The host must keep the region inside real-mode address space and separate from code and stack. |
| DOS MZ | The loader reserves the initial pages plus code and stack. The adapter clears the pages. Positive growth fails on both 8086 paths. The decoder rejects 16 or more initial pages because they alone fill the 20-bit address space. Actual conventional memory is smaller. |

The 8086 near-call image must fit a code segment. The overlay compiler
and streaming emitter have separate workspace contracts. The frozen
bootstrap decoder and near linker retain their original input profile.
Native raw code assumes a trusted caller. The CLI rejects Memory64
during native emission.

Memory64 widens addresses in Wasm. Ordinary raw operations zero-extend
their i32 offset. For a full address use `load8p(hi,lo)`,
`load32p(hi,lo)`, `store8p(hi,lo,value)` or `store32p(hi,lo,value)`.
Both halves are unsigned. For example `store32p(1,4,n)` writes at
4 GiB plus four bytes relative to the raw origin. General i64 source
types and wide view descriptors remain open. Cross-compilation can
exceed the local engine's page limit. If validation fails, the driver
checks the declared bounds separately and validates the same code
against a zero-page Memory64 declaration in a temporary copy. Execution
still requires a capable engine.

## Explicit arena lifetimes

[arena.tw](../../src/libwat/arena.tw) supplies private functions for
a wasm32 unit. Include them before the entry function. Initialize an
aligned region once with `arenaInit(a,end,bias)`, where end is exclusive
and bias is the frame partition size or zero. The 16-byte header stores
the cursor, limit, epoch and bias. Protect it from application writes.

* `arenaAlloc(a,n,align)` allocates nonzero bytes at a power-of-two
  alignment and grows on demand. Failure returns -1 without advancing
  the cursor. Reused bytes may retain old contents.
* Save `arenaMark(a)` and `arenaEpoch(a)`. Pass that pair to
  `arenaRewind(a,mark,epoch)`. A successful rewind invalidates every
  checked handle, including earlier allocations. Epoch wrap fails.
* Check `arenaLive(a,p,n,epoch)` before use. It checks the epoch and
  allocated prefix. It cannot establish individual object bounds,
  prevent forged offsets or enforce checks on raw loads. Marks and
  the correct bias are caller responsibilities.

## Cross-unit value ABI v1

This section describes the current Node bridge. The [ABI v1 review
draft](ABI.md) proposes a portable convention for generated interfaces.
Its [worked example](ABI.md#worked-example) reuses this bridge explicitly.

Run `node examples/geometry/link.js` for a call returning 42. Each
[unit](../../examples/geometry) supplies Wasm, a signature map and
optionally an aligned half-open scratch range in its own memory.
[The linker](../../compiler/link.js) compares qualified names and ordered
field descriptions recursively, then checks actual Wasm arities and
i32 types. Keep descriptors consistent with source declarations.
A module supplies its own memory and uses unframed physical offsets.

An i32 passes directly. A record occupies consecutive little-endian
i32 leaves in declaration order. The caller passes its address. The
bridge copies it into a private callee region and passes the new
address. A record result uses a leading destination parameter and an
i32 status. Status zero commits the staged result. Failure or a trap
leaves the caller's destination untouched by the bridge. Input and
result can alias. Reentry reserves further space and unwinding restores
the cursor. A call with insufficient space traps before copying.
The callee must keep these offsets private to the call.

This address convention remains the default for existing manual wrappers.
For [source-level record parameters](TYPES.md#record-parameters), declare
`passing: 'flat'` on both sides of the signature map. An array is
described by `{count: 2, element: {count: 3, element: 'i32'}}` for
`[2][3]i32`. The Node linker
checks identical descriptors, one i32 result and the total leaf count
against both Wasm signatures. The call passes values directly without
scratch allocation. Bare Wasm and the 8086 near linker see only the
lowered signature. A single i32 could encode either a pointer or a
one-field value. Map authors must describe the actual source types.
[Generated direct32 interfaces](ABI.md#generated-direct32-interfaces)
can replace manual flat maps on the Node host. The automatic path
does not yet cover record results or address wrappers.

## Resource evidence

The [tests](../../tests/memory.test.js) exercise Memory64 beyond 4 GiB,
larger arrays, growth failure, stale handles and nested value calls.
The [DOS tests](../../tests/test_toolchain.py) compare emitted bytes
with Node. See the [record store](STORAGE.md) for the current disk
layout, working set and stress tests.

At 0b9b8ab, relative to 64cc2d5, frontend Wasm grew from 16,836 to 18,617 bytes.
AWC.BIN grew from 26,055 to 29,269 bytes. The DOS process uses 23,280
bytes including the PSP, 1,248-byte loader, 1,632 bytes of data, a
19,120-byte overlay slot and 1,024-byte stack. The 23,504-byte process
budget has 224 bytes left. Stack peaks for points, rectangle, views and
frames remained 476, 448, 392 and 420 bytes in the DOS 2 emulator.
