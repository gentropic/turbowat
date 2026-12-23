# Current implementation limits

The [Unladen WAT tracker](UNLADEN.md) records how to retire these limits.
The full historical inventory, including earlier project tools, is available
with `git show 19c4baa:docs/LIMITS.md`.

## Where a program can run out of room

| Resource | Current boundary | What consumes it |
| --- | --- | --- |
| Parameters | 0–8 | i32 only, each also charges a local slot |
| Function storage | 24 scalar slots total | Parameters, locals, constants, views, flattened values, loop bindings, counters and write temporaries |
| Type and field declarations | 24 names **combined** per unit | A two-field Point uses three. Two types with a field called x each pay for x. |
| Structure depth | At most 12 | Derived from 24 names and at least one field per type. Wider records reduce this. |
| Structure width | 24 i32 leaves | Checked at declaration, even for unused types. A function can have less room to instantiate one. |
| Source expression stack | 31 pending entries | Operators, open parentheses and calls compete. Total expression length can be much larger. |
| Source control stack | 31 open entries | Nested if, while, scan and for constructs |
| Function slots per unit | 253, including imports | Calls use a byte marker. Two values identify built-ins and one marks parentheses. |
| Import names | 127 bytes per external component | Module and field names, aliases and other symbols share 1,552 bytes. Each record header and field reserves 32 bytes from this pool. |
| Standalone native emitter | 253 functions | Restricted compiler-generated module profile |
| Native decoder per body | 24 slots, 32 control levels, 64 operand values | Generated loops and guards also use control levels. Valid Wasm can exceed this subset. |
| Generated Wasm per unit | Signed i32 offsets including 32 header bytes | The Node body buffer expands on demand. DOS patches the body on disk with 32-bit seeks. |
| Application linear memory | [Target dependent](design/MEMORY.md) | wasm32 supports 0–65,536 pages. Memory64 declarations use signed i32 page counts. Growth depends on the host. |
| DOS compiler | 23,280-byte overlay process | Includes PSP, loader, code slot, data and stack. Tests enforce the 23,504-byte process budget. |

See the [binding parser](../compiler/frontend/statements.tw),
[driver](../compiler/host.js) and [native emitters](../compiler/backend).
Counts are independent. A unit
can hit the name pool or output cap before reaching its function count.


## Storage and hosting

Standalone structures flatten into local slots. A fixed array uses two
local slots and four bytes per scalar leaf per element.
Counts occupy 26 bits in a positive type ID, subject to the remaining frame and code
budgets. Elements can be i32 or a named record. Nested arrays and array
fields still require a more general layout.
By default arrays reserve module memory. Mixing them with raw memory
or views fails with diagnostic 26. Array storage remains reserved per
declaration. Opt into [frames](design/TYPES.md#frame-ownership) for a
configurable aligned array region with scope reuse and separate raw bytes.
This mode supports one final export and no imports. Private functions
have up to seven source parameters and 23 source slots including them.
Native call stack space limits recursion independently of array storage.
Dynamic access checks bounds. Constant out-of-range
indices fail at compile time. Explicit literals emit code per element.
An empty initializer `[]` clears the array with a single loop.

The resident seed accepts up to 61,440 input bytes. The modern emitters
grow their workspace up to signed byte addressing. The x86-64 emitter
and ELF packager retry with larger output buffers. Near 8086 code must
still fit one segment. The streaming frontend reads in blocks of 1 to 176 bytes.
The JS host holds the input and result in memory. Its process footprint
does not measure the DOS working set.

The DOS overlay image is 29,269 bytes on disk. Its 19,120-byte code slot
holds the resident pair plus the largest overlay. The binary requires
matching gates and loader. Rebuild them together and measure both
working storage and disk space. The compiler process budget excludes
DOS and the memory needed to run programs it produces.

## Boundary checks

Run `node --test tests/compiler.test.js tests/memory.test.js` and `uv run --locked python -m pytest -q`.
The [toolchain tests](../tests/test_toolchain.py) check function indices,
scope reuse, nested values, array traversal, bounds, traps and diagnostics.
Track wider target addressing separately under [Memory64](../ROADMAP.md#memory64).
