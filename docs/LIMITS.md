# TurboWAT implementation limits at E68

This is the E68 baseline. Follow the [Unladen WAT tracker](UNLADEN.md)
for changes since this audit, including the [E69 results](experiments/E69.md).

Use this inventory to plan changes and test boundaries. It covers the
[E68 frontend](../tools/build68.py), its two DOS builds, the experimental
native emitters and the separate application toolchain. Older seeds,
the default Node commands and the [0.8 proposal](language/TurboWAT-0.8.md)
have different capabilities. A language feature working in the E68
compiler does not by itself establish support in every linker or runtime.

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
| Standalone native emitter | 48 functions and 48 types | Requires a specific single-module shape. Separate linkers have other limits. |
| Native decoder per body | 24 slots, 32 control levels, 64 operand values | Generated loops and guards also use control levels. Valid Wasm can exceed this subset. |
| Generated Wasm per unit | 65,535 bytes in the E68 JS and DOS drivers | Prefix and all bodies together. The underlying streaming frontend accepts a capacity up to 65,536. |
| Application linear memory | Exactly two 64 KiB pages | One fixed wasm32 memory, including any regions managed by the program. No growth. |
| Compiler host | 23,072-byte overlay process on the tested DOS setup | Separate from all application storage. More host RAM alone does not change the compiled-in tables. |

See the [compiler builder](../tools/build67.py), [binding parser](../src/frontend/binding68.tw),
[driver](../tools/struct65.js), [native emitters](../src/backend/emit86.tw)
and [E45 encoding](experiments/E45.md). Counts are independent. A unit
can hit the name pool or output cap before reaching its function count.

## Arrays, structures and views

* [Fixed arrays](experiments/E68.md) are nonempty, local, one-dimensional
  values. Write an explicit type for a literal. Copies can infer it.
  Elements can be i32 or an earlier structure. Arrays inside structures,
  arrays of arrays, dynamic lengths, slices of these arrays and passing
  them to functions remain open.
* A local array of N elements of width W costs N × W slots. In
  `run(n:i32)`, eleven two-field Points fit with one slot left. Twelve
  cannot fit. A view takes two slots. An array copy repeats its full cost.
* The [four-point example](../tests/fixtures/array68.tw) uses 22 slots.
  Count one parameter, eight original leaves, eight copied leaves, one
  total, one dynamic write temporary, one loop counter and two iteration
  leaves. The same source can cross the limit merely by replacing a
  literal write index with a named index.
* [Indices](../src/frontend/index68.tw) are decimal literals or named
  i32 values. Bind `i+1` first. A source constant used by name still
  follows the runtime path. Bad literal indices fail compilation.
  Runtime checks use unsigned comparison, so negative values trap too.
  Array `.len` is a constant. The parser currently accepts spaces inside
  this suffix, even `a.l e n`. Treat that as a parsing defect.
* Wasm local numbers are immediate operands. A literal selects a slot
  directly. A variable read compares against every index and sums masked
  candidates. A variable write branches over all destinations. For fixed
  element width this costs O(N) time **and emitted code per access**.
  A full [for loop](../src/frontend/for68.tw) costs O(N²) time.
  Whole-array copies take O(N × W) code and work.
* Each loop reserves a counter and one element copy. The binding is
  read-only. It expires at the brace but its slots stay allocated.
  Sequential loops therefore accumulate costs. A later iteration observes
  changes made to the array before that iteration. Only direct named-array
  iteration works. Ranges, index/value pairs, break and continue remain open.
* [Dynamic writes](../src/frontend/assign68.tw) reserve a destination-sized
  temporary to evaluate the right side once. A later wider write can reserve
  another full block. The old block stays charged.
* [Structures](experiments/E67.md) are nominal and declared before imports
  and functions. Fields use i32 or earlier types. There are no recursive
  or forward types. Literals require all fields exactly once in declaration
  order. Bindings are mutable. There is no const aggregate, addressable
  layout, associated function, method dispatch or aggregate calling convention.
* [Byte views](experiments/E63.md) are a separate mechanism. Construct
  or replace a view with `[base,count]`. Only the count is exposed as
  `.len`. No general view copy, view argument, conversion from a local
  array or general-purpose view subscript. The special `scan i,s` and
  `total += s[i]` forms track at most one index/view proof. The program
  increments the scan index itself. Raw loads and stores remain available,
  so a checked view does not guarantee isolation from other code.

## Language and frontend

* One scalar type, i32. Every function returns exactly one i32, including
  functions used for effects. No void, multi-return, defaults, named
  arguments, overloads, indirect calls, closures, recursion or forward
  calls. The lookup table contains earlier functions and imports only.
  A call used for effects normally assigns its result to a local.
* Put parameters and all local bindings before executable statements.
  No general block declarations or shadowing of visible bindings.
  A single final top-level return closes a function. No early return.
  A condition is an integer. Boolean operators and a separate bool type
  are absent. Bitwise AND and OR evaluate both operands.
* The [expression parser](../tools/build68.py) inherits integer add,
  subtract, multiply, bitwise AND/XOR/OR, arithmetic right shift, signed
  comparisons, equality, negation, complement and logical zero test.
  No division, remainder, left shift or logical right shift in this
  grammar. Chained comparisons fail. Parenthesize mixed operations,
  especially comparisons with bitwise operators. No general compound
  assignment. The view accumulation form is special.
* Decimal tokens stop at 2,147,483,647 and 31 digits. The minus sign
  is a separate operator, so `-2147483648` fails before negation.
  `0x80000000` represents the same i32 bits. Hex takes at most eight
  digits after lowercase `0x`. No numeric separators or floats.
* Identifiers use ASCII letters and underscore, then digits too. Names
  are case-sensitive and limited to 31 bytes. Keywords are reserved.
  Use line comments. Quoted external names occupy a separate grammar.
  Diagnostics generally expose a numeric status and sometimes an offset.
  The compiler stops at its first failure.
* The stream keeps 32 bytes of lookbehind. Long paths work because
  the parser consumes each component once. Stream input length uses
  signed offsets and must satisfy `n <= 2147483646 - base`. The DOS
  adapter seeks to determine length and rewinds. Use redirected files.
  The Node test driver buffers input and output in memory.
* [Names](experiments/E45.md) share 1,552 bytes in the E68 compiler.
  Function names and import aliases cost length plus one. Each type or
  field uses 32 bytes regardless of spelling, growing from the opposite
  end. The [128-byte disk cache](experiments/E62.md) saves RAM and can
  cause substantial rereading. Paging does not lift that pool limit.
* Imports must precede definitions. Each external module and field
  string takes 1–127 printable ASCII bytes, excluding backslash and
  the delimiting quote. No escape syntax. Their length-prefixed pairs
  share 512 bytes **inside** the name pool. Duplicate external pairs
  are rejected even with different aliases. At least one function must
  be exported. The export name `memory` is reserved.

## Wasm and native code

* Wasm is an interchange format with a deliberately narrow executable
  subset. The standalone [8086](../src/backend/emit86.tw) and
  [x86-64](../src/backend/emit64.tw) readers expect the compiler's
  section sequence, one two-page memory, memory and run exports, and a
  final unary run function. General imports, extra exports, arbitrary
  custom sections, tables, globals, data segments, memory growth and
  arbitrary control flow cannot simply be fed to those readers.
  Precompiled WASI or WASIX needs a separate compatibility path.
* The native subset uses direct backward calls and restricted structured
  control. Load/store widths are byte and i32. The experimental
  [guard emitters](../tools/build52.py) recognize specific unsigned checks
  and terminal traps. E68 adds the exact void guard pattern above live
  operands. An older emitter can reject a valid E68 module.
  In particular the [E58 multi-unit tools](experiments/E58.md) lack
  the checked single-module path's unsigned comparison and trap support.
  Splitting a checked program into libraries can therefore expose an
  instruction-set mismatch even if it solves a function count problem.
* The flat 8086 DOS filter has a 65,535-byte output budget. The
  [near linker](experiments/E60.md) uses 16-bit code offsets. The
  [segmented DOS linker](experiments/E47.md) allows 65,536 bytes per
  function, 32,768 load paragraphs (512 KiB), 16,377 relocations and a
  64 KiB header. Its logical intermediate stream is capped at 640 KiB.
  Disk, DOS and runtime memory may constrain it earlier.
* The [Linux x86-64 application packager](experiments/E46.md) guards
  raw size at 0x7fb00000 bytes (2,043 MiB). The demonstrated example is
  a 162,914-byte ELF. It uses a fixed-address ELF layout and the linker
  needs O_TMPFILE support in /tmp. Piping into the packager can require
  two raw-image copies in scratch space plus the final destination.
  A tmpfs charges those copies to memory. A 64-bit CPU alone gives
  the program no larger Wasm address space.
* Native output can be a raw callable image, a DOS executable or a Linux
  ELF depending on the path. Each requires the matching adapter, stack,
  calling convention and trap handling. DOS status 253 is also a possible
  ordinary application exit code. The harness can distinguish more cases
  than a caller seeing only that byte. No portable guarantee of a safe
  native call depth follows from the decoder's operand limit.

## Projects, tools and recovery

* [Project lists](experiments/E41.md) use one to eight uppercase ASCII
  letters, digits or underscores per stem. Avoid DOS device names and
  ON/OFF. The [named linker](experiments/E43.md) resolves earlier units
  only, uses exact case for fields, reserves platform and unit namespaces
  and requires the last unit to export unary run. The frontend's long
  external names can exceed the linker's 8-byte module and 31-byte
  field limits. Native platform services cover read, write and arg.
  The [argument interface](experiments/E39.md) accepts a 1–255 byte
  destination. DOS command-tail limits still apply. DOS quoting removes
  double quotes and treats backslashes literally.
* The E45 DOS public directory holds 1,392 bytes. Each unit and public
  function costs five bytes plus its name. The 253-slot allowance resets
  per unit. The public directory spans the project. E46 Linux instead
  has 61,440 bytes and charges six bytes plus the name per record.
  The [library selector](experiments/E48.md)
  has separate limits of 161 DOS or 3,913 Linux members including the
  root. It rejects cycles, rescans headers and selects whole objects.
* [MKWAT](experiments/E49.md) generates a script. Regenerate before use,
  list maintained sources, keep inputs unchanged during execution and
  clear snapshots after compiler or option changes. Snapshots duplicate
  source and object bytes. Explicit reuse trusts the existing object.
  Selection, linking and packaging still run on a warm build.
* DOS requires a writable trusted work directory and matching EXE/BIN
  pairs. [DOS 2](experiments/E20.md) needs a fresh TW18 directory for
  its spool. Later versions use exclusive file creation. Do not trust
  partial redirected output after failure. Fixed-size loader slots
  generally require a spare byte to detect EOF.
* [E68](experiments/E68.md) reserves 22,016 bytes for the two-phase
  compiler's code, giving a 25,856-byte process. The 21,637-byte parser
  leaves 378 usable bytes there. Paired overlays instead reserve 19,136
  code bytes and use 23,072 bytes total, including a 1,024-byte stack.
  The 23,504-byte free DOS block and 432-byte margin were measured in
  one 48 KiB DOS 2 configuration. The DOS emitter has just 53 usable
  bytes left in its 16,384-byte slot.
* The 48 KiB figure describes a build host. A packaged program may
  require the full 128 KiB linear memory plus its own code, adapter,
  stack and DOS. The tiny E68 COM example uses register and local
  operations. It does not allocate a full Wasm runtime.
* E68's two-phase and overlay compilers reproduce their respective
  six and five Wasm units under guarded emulation. Workstation tools
  still generate the overlay map and call gates. [E64](experiments/E64.md)
  remains the full two-generation PC recovery baseline. The default
  seed compiler, experimental staged frontends and standalone native
  application tools have different feature sets. Keep their artifacts
  versioned together.

## Boundary checks

I ran these probes with the E68 one-byte refill driver. The function
count probes also passed through the standalone DOS-profile 8086 emitter.
Statuses belong to the tool named in each row.

| Probe | Observed result |
| --- | --- |
| Short private functions followed by unary run, 48 total | Both tools succeeded |
| The same shape with 49 or 253 total | Frontend succeeded, emitter status 5 |
| 254 total | Frontend status 16 |
| Eleven successive empty loops over one two-i32 array in unary run | Frontend status 11. The parameter and array use three slots and the loops require 22 more. |
| Declare a local after an assignment, or return inside an if | Frontend status 13 |
| Call the current function from its own body | Frontend status 3 |
| Return `-2147483648` or `0x80000000` | Frontend status 4 for decimal, success for hex |
| Index with `a[n+1]` or write the length as `a.l e n` | Frontend status 9 for the computed index, success for the malformed suffix |

For executable regression cases see the [array](../tests/backend/test_array68.py),
[nesting](../tests/backend/test_nested67.py) and [structure](../tests/backend/test_struct65.py)
tests. The staged host command is `node tools/struct65.js 1 build/e68`
with source on standard input after running `tools/build68.py`.

## What to tackle first

1. **E69** should separate local values from their physical storage.
   Define a checked frame region that cannot silently collide with
   existing raw memory or views. Measure stack exhaustion, constant-time
   indexing, linear traversal and overlap-safe copies across targets.
2. **E70–E71** should specify the cross-unit aggregate calling convention
   before adding associated functions and receiver syntax.
3. **E72** should address independent capacity limits. Prioritize the
   emitter slot, overlay recovery, simultaneous live locals versus total
   declarations, name and symbol budgets, and per-unit output. Preserve
   explicit diagnostics and small-host regression tests.

A 16 GiB array requires both a wider or segmented addressing design and
a suitable target runtime. Changing the local layout alone cannot supply
that capacity. Track [Memory64](../ROADMAP.md#memory64) separately.
