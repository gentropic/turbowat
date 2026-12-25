# TurboWAT language design draft 0.8

**Review draft.** This document records language direction.
It introduces no new compiler mode. The [0.7 bootstrap draft](TurboWAT-0.7.md)
remains available for recovery, including its own unimplemented proposals.
The E51 charter supplies the design criteria.

Historical evidence labels refer to the [archive](../DEVELOPMENT.md#historical-builds).

## 1. Reading the draft

| Status | What a programmer can rely on |
| --- | --- |
| **Implemented** | The named tool accepts this today. Older seeds can have a smaller vocabulary. |
| **Experimentally demonstrated** | A specific experiment exercised the stated subset. Use its tools and restrictions. |
| **Proposed** | A candidate rule for future implementation and testing. Examples illustrate intent. |
| **Open for discussion** | A choice still needs evidence or agreement. |

Status applies to a whole subsection unless a paragraph or table says otherwise.
The [roadmap](../../ROADMAP.md) tracks work order separately.

| Question | Start here |
| --- | --- |
| What compiles today? | [Baseline and experiments](#2-baseline-and-experiments) |
| What does a type cost? | [Profiles](#3-profiles-and-portability) and [values](#4-bindings-and-values) |
| How does a call resolve? | [Calls and interfaces](#5-calls-and-interfaces) |
| When is an access safe? | [Iteration](#6-iteration-and-checked-access) and [storage](#7-storage-and-lifetimes) |
| How do we adopt a change? | [Evidence and compatibility](#10-evidence-and-compatibility) |

## 2. Baseline and experiments

### Implemented

The [TurboWAT frontend](../../compiler/frontend) compiles this complete unit.
[tw.js](../../tw.js) is one host for the compiler.
It returns 9 for input 3.

~~~text
export fn run(n: i32) -> i32 {
    let i = 0
    let total = 0
    while i < n {
        total = total + i + i + 1
        i = i + 1
    }
    return total
}
~~~

Use ASCII identifiers, braces, whitespace and `//` comments. Declare locals
in the block that uses them. Parameters and `let` bindings are mutable. A `const`
binding accepts a runtime initializer and forbids reassignment. Calls take
positional arguments followed by labels in any order. Functions require a final return
with one or more results and allow earlier returns in nested blocks. Private functions can return typed integers, records or fixed arrays.
Direct imports and exports return i32. Experimental [area32 entries](../design/ABI.md#generated-cross-unit-area32)
can also return records, fixed arrays and result lists. A unit can export several functions.
Framed wasm32 units support [private calling convention overrides](../design/ABI.md#mixed-private-calls)
with `fn direct32 name(...)` and `fn area32 name(...)`.
Use [`frames auto`](../design/ABI.md#automatic-private-calls) to select
unannotated private calls by estimated code size and available storage.

The core supports [i32 arithmetic](#i32-operations), bitwise operations,
comparisons, `if`/`else` and `while`.
Use `load8`, `load32`, `store8` and `store32` for linear memory. A checked
memory operation can still reach the wrong object within that memory.
See the [current limits](../LIMITS.md) and [examples](../../examples).

~~~text
import "LEFT" "add" fn sum(a:i32,b:i32) -> i32
export fn run(n:i32) -> i32 { return sum(n,1) }
~~~

Here `sum` is a local alias. The linker resolves the external unit,
field and signature. The old eight-argument and 253-function ceilings
belong to archived tools. The [compiler tests](../../tests/compiler.test.js)
exercise both boundaries. Host signature limits, target file names and
[workspace limits](../LIMITS.md) are separate from source rules.

### Implementation review

The table covers current source support. Check the target restrictions before
assuming the same program can be packaged on every host. Historical
experiments below record first demonstrations.

| Draft sections | Working today | Boundaries and remaining decisions |
| --- | --- | --- |
| 2 and 3. Profiles | The frontend emits Wasm. [Memory64 tests](../../tests/memory.test.js) access bytes above 4 GiB. | Native emitters use wasm32. The three proposed profiles are design goals. Floating point and SIMD remain open. |
| 4. Values | [Integers](../../tests/wide.test.js), bool, nested records, fixed arrays, packed layouts and [aggregate constants](../../tests/initializers.test.js). | `isize` and `usize` are 32-bit aliases. An empty array needs a contextual type. Use a local copy to index a module constant dynamically. Enums and validated Unicode text remain open. |
| 5. Calls | [Named arguments, defaults, receiver calls and result lists](../../tests/memory.test.js). Private methods can receive nested values. | Positional arguments come first. The caller supplies defaults. Multiple source results use storage and one physical Wasm result. |
| 6. Iteration | [Byte strings, checked subslices and indexed loops](../../tests/slices.test.js), plus [private borrowed inputs](../../tests/borrow.test.js). | Borrow a named owner. Mutable, stored, returned and cross-unit slice descriptors remain open. |
| 7. Storage | Scoped frames, fallible growth, [arenas and an optional heap](../LIBWAT.md#caller-owned-allocation). | Arena epochs are library checks. The compiler does not prove that a reset has no live borrowers. Raw operations require programmer care. |
| 8. Errors and numerics | [TWBox cat](../../src/twbox/cat.tw) uses typed errors, `try` and `errdefer`. [Fixed-point tests](../../tests/fixed.test.js) exercise integer math. | Expression `try` and [cleanup blocks](../../examples/scoped.tw) work. Floating-point semantics remain open. |
| 9 and 10. Tooling | [Diagnostics](#compiler-diagnostics), typed interfaces, [native builds](../DEVELOPMENT.md) and reproducible compiler checks. | The Node host uses `.twi` sidecars. Embedding development metadata in Wasm and structured editor diagnostics remain proposals. |

### Experimentally demonstrated

| Evidence | Scope |
| --- | --- |
| E50 | A 48 KiB PC recovered DOS tools and cross-built Linux x86-64 tools from staged media. |
| E51 | Existing operations protected a fixed four-byte view across a 64 KiB boundary. |
| E52 | Separate emitters handle unsigned i32 comparison and a restricted terminal trap. |
| E53 | Hand-built loops isolated the cost of a redundant guard. |
| E54 | The streaming frontend compiled a fixed-base byte sum and tracked one index/view pair in two workspace bytes. |
| E56 | A 48 KiB PC built two native DOS filters. The XT ran the sum and trapped on a read beyond the view. |
| E63 | The experimental frontend distinguishes byte views from i32 locals. It requires `view s = [base,count]`, exposes `s.len` and rejects scalar/view mismatches. |
| E65 | Local structures support ordered i32 fields, literals, inferred and annotated mutable bindings, copies and field updates. The current compiler also supports [record parameters by value](../design/TYPES.md#record-parameters) and [private aggregate results](../design/TYPES.md#private-aggregate-results). |
| E67 | Local fields can use earlier structure types. Nested literals, field paths, whole-field copies and assignments preserve value semantics. |
| E68 | Fixed local arrays of i32 or structures support independent copies, `.len`, checked literal and named indices, and read-only element bindings in `for p in points`. |
| E69 | Static array frames in closed modules, block-local declarations, const structures and arrays, and decimal −2147483648. The current compiler supports partitioned frames alongside raw access and views, with imports in area32 mode. |

The archived E54 fixture uses `view s = n`,
`scan i,s` and `total += s[i]`. The programmer increments the index.
These spellings are local to the experiment. Its DOS process needs 25,456
bytes against 23,504 available in E50. E55 reduced
the process to 23,408 bytes with a separate 8086 emitter. The recovery
path remains independent.

## 3. Profiles and portability

### Proposed

Each compilation unit
must have a complete standard WebAssembly representation. Declare required
features and imports. A backend may stream the bytes and a workstation may
use additional internal representations. With equivalent host services,
an independent Wasm engine must reproduce observable results, effects and
traps. Optional metadata may disappear without changing execution.

| Profile | Intended use | Memory and computation |
| --- | --- | --- |
| Bootstrap (BOOT1) | Rebuild the tools | wasm32, scalar i32 operations and a bounded streaming path |
| Systems | Applications, libraries, drivers | wasm32 by default, optional Memory64, floating point and SIMD |
| Scientific | Numerical kernels | Systems safety rules, f32/f64 and numerical arrays, optional Memory64 and SIMD |

Select arithmetic precision, memory width and native CPU independently
where supported. A wasm32 program may calculate with i64 and execute on
x86-64. An explicit vector operation requires a SIMD-capable reader.
A backend may vectorize scalar Wasm when it preserves access bounds, effects
and numeric semantics. Keep a scalar recovery build.

Represent hardware operations through explicit imports. A backend can lower
a port write directly to an instruction. A test host can record the write.
Diagnose unsupported requirements before publishing a native image.

## 4. Bindings and values

### Implemented integer types

Use `i32`, `u32`, `i8`, `u8`, `i16` and `u16` in module constants, local
bindings, private parameters, defaults, fields, arrays and private result
lists. Each scalar up to 32 bits uses one Wasm i32. Public direct32 requires i32 leaves.
`bool` checks for 0 or 1 and accepts `false` and `true`. Comparisons still
produce i32. The current `isize` and `usize` aliases mean i32 and u32.
Do not infer a memory64 pointer width from these aliases.
See [channel extraction](../../examples/integers.tw).

~~~text
const High:u32 = 0xffffffff
fn half(x:u32, divisor:u8 = 2) -> u32 {
    return x / divisor
}
export fn run(n:i32) -> i32 {
    let q = half(High)
    return i32(q >> 24) + i8(n)
}
~~~

* A binding without an annotation keeps its initializer's type. An
  annotation chooses the destination type after evaluating the expression.
  For example, `let q:u32 = n / 2` still divides a signed i32 parameter
  as signed. Write `u32(n) / 2` to select unsigned division.
* `i32(x)` and `u32(x)` preserve the bits and select their interpretation.
  Use hexadecimal for full-width bit patterns above 2147483647.
* Narrow destinations and casts check the i32 value against the target
  range. The signed check interprets bit 31 as the sign, so `i8(0xffffffff)`
  gives −1. The unsigned check accepts 0 through 255 or 65535. An invalid
  module constant or default fails compilation. A failed runtime check
  traps. For deliberate truncation use `wrap8`, `wrap16`, `sign8` or `sign16`.
* Operators promote 8- and 16-bit inputs to i32. A u32 operand selects
  unsigned division, remainder and ordering, and propagates u32 through
  arithmetic and bitwise results. For shifts only the left input selects
  the result type. `>>` zero-fills a u32 and sign-fills an i32. `>>>`
  always zero-fills. Comparisons and logical negation yield i32.
* Numeric intrinsics such as `div_u` operate on bits and return i32.
  The same rules apply during constant evaluation.

### Wide integer locals

`i64` and `u64` are available for local `let` and `const` bindings and
expressions. [Unsigned square](../../examples/wide.tw) and [fixed-point
multiplication](../../src/libwat/fixed.tw) use the same lowering on Wasm,
8086 and x86-64. A wide value takes two i32 locals. Both `sizeof` and
`alignof` report eight. Public [area32](../design/ABI.md#integer-interfaces-version-3) preserves both words.

~~~text
let a:i64 = n
let b = a*0x100000001i64
let lo = wrap32(b)
let hi = wrap32(b>>32)
~~~

* Unsuffixed literals retain their i32 rules. Append `i64` or `u64`
  directly to decimal or hexadecimal digits. Decimal accepts the full
  range including `-9223372036854775808i64` and `18446744073709551615u64`.
  Hex accepts any 64-bit pattern. Unary minus wraps.
* Widen the operand before arithmetic. An annotation converts the
  initializer after evaluation. Signed operands extend the sign, unsigned
  operands extend with zero. Casting between wide types preserves bits.
* Addition, subtraction, multiplication, unary minus, bitwise complement,
  AND, OR and XOR wrap to 64 bits. With a wide operand, u64 wins over
  i64, and i64 wins over u32. Ordering follows that signedness.
  Comparisons and logical negation yield i32.
* Shifts use the left operand width. Wide shifts mask the count to six
  bits. `>>` propagates the sign on i64 and zero-fills on u64. `>>>`
  always zero-fills.
* `i32(x)` and `u32(x)` trap if a wide value is outside the destination
  range. `wrap32(x)` takes the low word as i32. For further narrowing,
  convert to a 32-bit value first.
* Division truncates toward zero. Remainder follows the dividend's sign.
  Both trap on zero divisors. Signed minimum divided by −1 traps, while
  the corresponding remainder is zero.
* A module constant with an explicit `i64` or `u64` type and a parameter
  default of either type evaluate integer operators at the declared
  width. For example, `const Scale:i64 = 1 << 32` is 4294967296.
  This context also applies inside parentheses. A wide suffix or a
  referenced wide constant must match the declared signedness.
  Earlier narrow constants widen by value. Comparisons and logical
  negation produce zero or one. Division errors are compile-time errors.
* With no annotation, a module constant uses the runtime expression
  rules. A suffix, a previous wide constant or a conversion can supply
  the width. For example, `const Scale = 1i64 << 32` gives 4294967296.
  An unsuffixed literal still needs to fit the ordinary i32 literal rules.
* Conversion arguments use their own expression types even inside an
  explicitly wide initializer. Consequently `i64(1 << 32)` gives 1 and
  `i64(1) << 32` gives 4294967296. Checked narrowing fails at compile
  time for out-of-range constants. Use `wrap32` to take the low word
  deliberately. Array dimensions and narrow defaults require a
  narrow result. [Wide defaults](../../examples/wide-defaults.tw)
  combines inferred constants, conversions and named arguments.
* [Measure](../../examples/measure.tw) combines packed records, arrays,
  private calls and multiple results. Use `frames auto` or `frames area32`
  for wide calls. Memory64 selects address width independently.

### Packed storage

In [Sample](../../examples/packed.tw), the fields start at offsets 0, 1,
3, 5 and 6. `sizeof(Sample)` is 7, `alignof(Sample)` is 1 and
`offsetof(Sample, count)` is 3. Queries take a type name or a local name.
Use a local to query an array. `sizeof(samples)` is 14 for two samples.

Store bool and 8-bit integers in one byte, 16-bit integers in two and
32-bit integers in four and 64-bit integers in eight, little endian. Fields follow declaration order
without padding. Arrays use the element size as their stride. Scalar
alignment equals width. Records with typed leaves other than i32 have
byte alignment. Frame reservations and argument slots round up separately
to a word. Use `frames auto` or `frames area32` to pass packed records
or arrays by value. Check the destination range before modifying any byte.

### Current values and proposed extensions

Preserve existing binding meanings for compatible source. Infer local
types from initializers and spell out public signatures. Evaluate operands
once from left to right. Keep allocation and potentially lossy conversions
visible. Check narrowing before truncation.

| Source form | Status and representation |
| --- | --- |
| `i8` through `i64`, `u8` through `u64` | Implemented. Fixed 8, 16, 32 or 64 bits. Use signedness to select operations and extension on load. |
| `isize`, `usize` | Implemented as i32 and u32. Address-width semantics on Memory64 remain proposed. |
| `bool` | Implemented. Logical value, lowered to 0 or 1 in i32 expressions. |
| `f32`, `f64` | Proposed. Corresponding Wasm floating-point types. |
| `[N]T` | Implemented. Fixed array of N elements. Index from zero. |
| `[]T` | Implemented for local slices and private framed inputs. A wasm32 base and count take two words. |
| `str`, `rune` | Proposed. Immutable validated UTF-8 view and Unicode scalar. Byte lengths, scalar counts and display widths are distinct. |
| `struct`, `enum` | Implemented. Records and tagged enums have nominal identity and checked layouts. |

### Tagged enums and exhaustive matching

```tw
enum FileError { NotFound, PermissionDenied, InvalidPath }
enum ReadResult { Success(i32), Failure(FileError), EndOfFile }

fn describe(result:ReadResult) -> i32 {
    match result {
        Success(n) => n,
        Failure(err) => match err {
            NotFound => -1, PermissionDenied => -2, InvalidPath => -3
        },
        EndOfFile => 0,
    }
}
```

Declare at least one variant. Give each a unique name and optionally
one owned payload of an already known type. Use a record to group
several fields. Construct values with `ReadResult.Success(42)`,
`ReadResult.Failure(FileError.NotFound)` or `ReadResult.EndOfFile`.
Constructors work in constants and parameter defaults too. Use framed
functions for aggregate signatures and area32 for public enum values.

A match can finish a function or control arm, follow `return`, initialize
a single `let` or `const` local, or supply another match arm. It evaluates
its subject once. Each variant must occur exactly once, in any order.
Qualifying a pattern with the enum name is optional. A payload binding
is immutable and scoped to its arm. Write `Success(_)` to discard it.
Only the selected expression runs. The return type or local annotation
supplies the result type. An inferred binding uses the first result to
choose its representation. Use a local for a match inside arithmetic or
a call argument. Wildcard arms and pattern guards are outside this syntax.

See the [runnable example](../../examples/enums.tw) and
[wire layout](../design/ABI.md#tagged-enum-interfaces).

### Value copies

Copying an array of integers produces an independent value. Copying a
read-only view shares the underlying storage and retains its lifetime.
Copy structure fields according to their types. Make expensive copies
visible in compiler reports. Use explicit fixed widths for file formats.
Keep arbitrary bytes separate from text. Convert legacy encodings at I/O
boundaries.

### Open for discussion

One future edition could use `var` for mutable bindings, `let` for immutable
bindings and `const` for compile-time values. Another could retain today's
meanings and introduce `comptime`. A change needs explicit edition selection,
a source migration and a recovery test. Never reinterpret existing files
silently. Examples below retain today's binding meanings.

## 5. Calls and interfaces

### Implemented

#### Named arguments and defaults

~~~text
fn weighted(x: i32, scale: i32 = 1, offset: i32 = 0) -> i32 {
    return x * scale + offset
}
~~~

| Source | Positional call emitted or diagnostic |
| --- | --- |
| `weighted(2)` | `weighted(2, 1, 0)` |
| `weighted(2, offset = 3)` | `weighted(2, 1, 3)` |
| `weighted(x = 2, scale = 4)` | `weighted(2, 4, 0)` |
| `weighted(offset = 3)` | Missing required `x`. |
| `weighted(2, x = 3)` | Duplicate `x`. |
| `weighted(x = 2, 4)` | Positional argument after a label. |
| `weighted(2, offset = 3, scale = 4)` | `weighted(2, 4, 3)` |

A required parameter can follow a defaulted one. Positional arguments
fill consecutive parameters from the left, including optional ones.
For `fn f(scale:i32=1, x:i32)->i32`, write `f(x=42)` to use the default.
The call `f(42)` binds `scale` and leaves `x` missing.

An integer default accepts
a [constant expression](../../examples/constants.tw). Record and array
defaults accept nested literals and earlier module constants. Supply all
fields in declaration order and exactly the declared number of elements,
or use `[]` to zero the entire array. The compiler checks defaults even
on unused functions. Each omitted argument gets a fresh value.
An empty call is valid when every parameter
has a default. Labels work on scalars, records and arrays.
After the first label, every remaining argument needs a label. Labels
can appear in any order. The receiver and positional arguments already
occupy their slots. Unknown and repeated labels are errors.

Evaluate the receiver first, then each written argument exactly once,
left to right. In `weighted(offset=next(), x=next())` the first result
becomes the offset and the second becomes x. The callee still receives
x, scale and offset in declaration order. See [labels.tw](../../examples/labels.tw).

Names and defaults are part of the source interface. Renaming a parameter
can break callers. Changing a default requires rebuilding callers that
omitted it. An already compiled caller retains its old constant.
Generated interfaces record names and defaults in `sourceParams`.
Explicit imports supply the caller's declaration. Native TWMAKE tracks
source dependencies per export. A bare Wasm signature alone permits
positional calls only.

#### i32 operations

The following operations work in function bodies, module constants,
dimensions and scalar defaults. See [byte extraction](../../examples/numbers.tw).
All operands and results use i32 storage. Unsigned operations interpret
the same bits as values from 0 through 4294967295.

| Expression | Result |
| --- | --- |
| `a / b`, `a % b` | Signed quotient rounded toward zero, remainder with the dividend's sign or zero |
| `div_u(a,b)`, `rem_u(a,b)` | Unsigned quotient and remainder |
| `a << b`, `a >> b`, `a >>> b` | Left, type-directed right and zero-filling right shift by `b & 31` |
| `lt_u`, `le_u`, `gt_u`, `ge_u` | Unsigned comparisons of two arguments, yielding 0 or 1 |
| `wrap8(x)`, `wrap16(x)` | Keep the low 8 or 16 bits and zero-extend |
| `sign8(x)`, `sign16(x)` | Keep the low 8 or 16 bits and sign-extend |

Multiplication, division and remainder bind more tightly than addition
and subtraction. Shifts come next, then `&`, `^`, `|` and finally comparisons.
Equal precedence groups associate left. Parenthesize nested comparisons.
Addition, subtraction and multiplication wrap modulo 2^32.

Division and remainder by zero trap. So does `-2147483648 / -1`, while
`-2147483648 % -1` is zero. A trap in a required constant is a compile
error. In runtime expressions a declared function takes precedence over
a numeric intrinsic of the same name.

#### Module constants and byte literals

~~~text
const Digits = 2 * 5
const Zero:i32 = '0'
fn decode(c:i32 = Zero + 7, table:[Digits]i32 = []) -> i32 {
    if c < Zero { return -1 }
    return c - Zero + table[0]
}
~~~

Interleave module constants and types after memory and frame directives
and before functions. Only earlier declarations are visible.

~~~tw
struct Point { x:i32, y:i32 }
const Origin = Point{x:0,y:0}
const Points:[2]Point = [Origin,Point{x:3,y:4}]
fn height(p:Point=Points[1])->i32 { return p.y }
~~~

An unannotated array binding or module constant takes its length from the
literal and its element type from the first element. The rule applies at
each dimension. In `let a = [[1,2],[]]` the first row determines the
second row's type, so `[]` supplies two zeros. A bare `let a = []` or
`let a = [[],[1,2]]` lacks that information. Specify the array type in
those cases. Later elements use the usual assignment checks for the
inferred type. They never widen an earlier element.

Write `Point{x,y}` for `Point{x:x,y:y}` when the values are in scope.
The constructor name can be omitted when the surrounding declaration,
argument, return, assignment or containing value supplies the record
type. Keep fields in declaration order. For example, in
`let points = [Point{x,y}, {x:0,y}]` the first constructor gives both
elements their type. See [inferred.tw](../../examples/inferred.tw).

Aliases and selections can infer their type. Select fields,
`.len` and elements using decimal indices or earlier 32-bit integer constants.
For a runtime index, first copy the array into a local with `let a=Points`.

On local arrays and typed slices each index can be a 32-bit integer
expression. Evaluate indices once, left to right, checking each bound
before proceeding. A mutable integer place supports `+=`, `-=`, `*=`,
`/=`, `%=`, `&=`, `|=`, `^=`, `<<=`, `>>=` and `>>>=`. In
`a[next()].x += f()+g()`, select and read the destination once before
calling `f` and then `g`. Apply the operator to the old value and the
whole right side, then check the store as for ordinary assignment.
See [paths.tw](../../examples/paths.tw).

Function calls are runtime operations. See the
[aggregate example](../../examples/initializers.tw).

A module constant shares the declaration namespace with types, functions and bindings.
Local `const` still accepts a runtime initializer.

Use decimal and hexadecimal i32 literals, ASCII bytes such as `'0'`,
escapes `\n`, `\r`, `\t`, `\0`, `\\`, `\'` and two-digit `\xFF`.
Byte literals produce i32 values. Constant expressions use parentheses,
unary `-`, `!`, `~` and the same binary operators and precedence as
runtime integer expressions. Literal range checks apply before evaluation.
The numeric intrinsics below also work in constant expressions. User
function calls, local bindings and parameter references are excluded.

Array dimensions accept constant expressions. The folded value must
be positive and the layout must fit. A single module constant can
also serve as a checked static index. The compiler keeps evaluation
state in paged records, with one entry per suspended operation.

#### Function namespaces and visibility

Declare a namespace alongside constants and types, before imports or
function bodies. Write the qualifier at each declaration and use.

~~~tw
namespace text
private fn text.lead(b:i32)->i32 { return (b&192)!=128 }
export fn text.startsScalar(b:i32)->i32 { return text.lead(b) }
~~~

A client can select its own local qualifier, for example
`namespace bytes` followed by
`import "LIB" "text.startsScalar" fn bytes.startsScalar(b:i32)->i32`. The quoted name
identifies the export. The local spelling only affects this unit.

`private fn` and plain `fn` have identical visibility inside the unit.
Only `export` exposes a function across units. Namespace qualification
adds no receiver or runtime object. It shares the type-name index and
cannot double as a type, constant or binding. Functions in different
namespaces can have the same short name. The declaration words are
contextual, so existing functions named `private` still work. This syntax
supports a single qualifier on functions. See [text.tw](../../examples/text.tw).

#### Associated functions and uniform function call syntax

~~~text
struct Point { x: i32, y: i32 }

fn Point.new(x: i32, y: i32) -> Point {
    return Point { x: x, y: y }
}

fn Point.shift(p: Point, dx: i32, dy: i32 = 0) -> Point {
    return Point.new(p.x + dx, p.y + dy)
}

fn height(p: Point) -> i32 { return p.y }
~~~

For `p.shift(2)`, resolve the receiver's static type and prefer the
associated declaration `Point.shift`. Insert the receiver as argument one,
then apply ordinary argument rules. The result is `Point.shift(p, 2, 0)`.
An associated function needs an exact first-parameter match to accept a
receiver. `Point.new(1, 2)` is an ordinary qualified call.

If the associated name is absent, try a uniquely visible free function.
Thus `p.shift(2).height()` means `height(Point.shift(p, 2, 0))`. Evaluate
`p` once. An incompatible associated declaration is an error. Never retry
another function after an argument mismatch. Use `height(p)` to select a
free function explicitly. Field access `p.y` performs no call.

Resolve names from imports, declarations and earlier definitions. Reject
ambiguous qualification. A later definition cannot retroactively change a
call. Lower resolved calls directly. No implicit receiver conversion,
allocation, signature search or virtual dispatch is required.

Receivers can be bindings, paths, named calls, integer or byte literals
and grouped expressions such as `(n+1).twice()`. Keep the dot adjacent.
Select fields and elements directly on returned aggregates, for example
`line(n).start.x` or `points(n)[i+1].height()`. Use an explicit
qualified import declaration to give an imported function a local
associated name. See [methods.tw](../../examples/methods.tw).

#### Multiple results

~~~text
fn ordered(a: i32, b: i32) -> (i32, i32) {
    if a > b {
        let tmp = a
        a = b
        b = tmp
    }
    return a, b
}

let low:i32, high = ordered(9, 2)
const _, largest = ordered(high, 12)
low, high = ordered(largest, low)
~~~

A result list takes one call on the right. Give one position per result.
Use `let` or `const` for fresh names. Each annotation checks the exact
declared type. Within the list, `_` discards one result and can also have
an annotation. Even `_, _ = ordered(9, 2)` evaluates the call once.

Without a declaration, use distinct mutable local names or discards.
The call sees the old values of all destinations. Assignments happen
after the call completes. Fields and indexed elements cannot be destinations
in a list. See [unpack.tw](../../examples/unpack.tw).

The final return can also forward a matching call.
[Result storage](../design/TYPES.md#multiple-results) keeps the core
Wasm signature single-result. Standard Wasm multi-value lowering remains
an option for future profiles.

### Open for discussion

Decide who can add associated functions to another unit's type and how to
warn when a new associated name changes an existing fallback call.
Defer a pipeline operator while receiver
syntax covers the same examples.

## 6. Iteration and checked access

### Implemented

Use `break` or `continue` inside `while`, `scan` and `for`
loops. Both target the innermost loop. Continuing a `for` advances its
index once. A jump or early `return` must finish the current block.
A function still needs its final top-level return even when every
branch returns. See [loops](../../examples/loops.tw).

### Byte strings and local slices

~~~tw
export fn run(n:i32) -> i32 {
    const label = "id:42"
    let digits:[]u8 = label[3:]
    let result = 0
    for b in digits {
        result = result*10 + b - '0'
    }
    return result
}
~~~

A double-quoted local initializer creates a read-only `[]u8`. Literal
source characters contribute their original UTF-8 bytes. The compiler
rejects malformed raw UTF-8 with TW0043, even across source refills. Use `\n`, `\r`, `\t`,
`\0`, `\xFF`, `\\` and `\"` for escapes. The length counts decoded bytes.
Zero is data. There is no implicit terminator. For example, `"é"`
has two bytes. A hex escape may contribute any byte, including invalid
UTF-8. Indexing and slicing still use byte offsets, so a subslice may split
a character. See [UTF-8 services](../LIBWAT.md#utf-8-services). The
empty string needs no backing storage. Other strings occupy frame bytes
rounded up to a word. Declare `frames` to use them alongside raw memory.

Declare a local slice with `let part:[]T = a[lo:hi]`. The source is an
earlier array or slice binding with exactly the same element type.
Either endpoint may be absent. The defaults are zero and `a.len`.
Use `a[:]` or just `a` for the entire sequence. Endpoints are evaluated
once from left to right. The check `0 <= lo <= hi <= a.len` traps on
failure. The upper endpoint is excluded from the slice. Indexing uses
the ordinary array syntax and checks against the slice length.
An empty slice can start at the end.

The descriptor and its elements are read-only through the slice, even
with `let`. Changes through the owner remain visible.
See [fields.tw](../../examples/fields.tw) for a parser using a subrange.

### Iteration

Use `for x in items` or `for i, x in items` with an array, slice or
raw byte view binding. Each iteration binds a fresh element value and
optionally a zero-based index. Both are read-only. Rebinding a raw view
leaves the loop's initial base and length in force. The
[word counter](../../examples/words.tw) carries state between reads.

Use `for i in lo..hi` for a signed i32 range. Evaluate both bounds once
in source order. Visit increasing values below `hi`, skipping the body
when `lo >= hi`. A range binds one read-only variable.

### Borrowed parameters

~~~text
frames auto

fn sum(samples: []i32) -> i32 {
    let total = 0
    for value in samples {
        total = total + value
    }
    return total
}
~~~

With `frames`, `frames auto` or `frames area32`, a private function
can take a named array or slice as a read-only `[]T` parameter.
The element type must match exactly. Both `sum(samples)` and
`samples.sum()` borrow the same storage. Bind a string or subrange
to a local name first.

The caller keeps the storage alive until the call returns. The callee
can read the elements, copy values, take subslices and pass them to
another private call, including a recursive one. Multiple read-only
arguments may overlap. A slice cannot be rebound, returned, embedded
in another type, given a parameter default or carried across an import
or export. See [borrow.tw](../../examples/borrow.tw) for recursion.

### Proposed

For an allocation of N bytes, offset B, positive element width W and
count C, check B ≤ N and C ≤ floor((N − B) / W) using unsigned sizes.
Validate signed inputs before conversion. Check the index against C
before multiplying or adding. An empty view may start at the end.
Use address-width comparisons and trap on an invalid access.

Omit a guard only when every path establishes the same live view and
index are in range. `i < samples.len` for unsigned i can justify
`samples[i]`. It cannot justify `samples[i+1]`. Preserve earlier writes
and the first failing operation. Compare the three loop forms with a
checked reference before promising identical code.

## 7. Storage and lifetimes

**Implemented.** Optional `memory MIN [MAX]` and `memory64 MIN [MAX]`
select page counts. `memsize()` and `memgrow(delta)` expose the live size
and fallible growth. See [memory and value calls](../design/MEMORY.md)
for addressing, the explicit arena library and target constraints.

**Implemented.** An optional `frames [BYTES]` directive
gives arrays and raw data separate regions. Private functions may call
themselves. Arrays live until block exit, including across nested calls.
Use area32 for framed imports and exports across units.
See [frame ownership](../design/TYPES.md#frame-ownership) for the host
layout, calling convention and current restrictions.

### Proposed

Extend the existing scoped storage and explicit arena library. A buffer-backed arena can
use caller-provided bytes. A growing arena must expose its allocation and
failure policy. Reset invalidates its allocations. Reject a reference
escaping its owner and a reset with live borrows. When static analysis is
insufficient, require a checked handle or reject the use.

Keep raw memory and hardware operations available behind explicit
`unsafe` boundaries in safe profiles. Document each obligation at the
boundary. A proven safe access preserves language semantics. An unchecked
build such as E33 may lose protections and must
remain an explicit, separate experiment.

### Open for discussion

Compare scoped borrows with arena identity and generation checks. Reuse
the same address after reset and require the stale handle to fail. Include
generation exhaustion. Decide write permissions and overlap rules using
two views into the same array. Price each rule on both execution targets.

## 8. Errors, cleanup and scientific work

### Optional values, results and propagation

`?T` has variants `None` and `Some(T)`. `Result(T,E)` has variants
`Ok(T)` and `Err(E)`. Supply the type through an annotation, a parameter,
a field or a return type. For example, `let x:?i32 = Some(42)` and
`let y:Result(?i32,u8) = Ok(None)` are complete bindings. Payloads are
owned values. Compose wrappers with records, arrays and other wrappers.
Use `match` to handle every case explicitly.

```tw
frames auto

fn acquire(n:i32)->Result(i32,i32) {
    if !n { return Err(42) }
    return Ok(n)
}

fn increment(n:i32)->Result(i32,i32) {
    let value = try acquire(n)
    return Ok(value+1)
}
```

Apply `try` to an optional or result path or call. It evaluates the operand
once and yields the success payload. It binds before arithmetic, so
`1 + try acquire(n) * 2` doubles the payload. In `f(a(), try read(), b())`,
a failure skips `b()` and `f`. A standalone `try` discards the success
payload. On failure the enclosing function immediately returns `None`
or `Err(e)`. The wrapper families and error types must agree. The success
type may change. For explicit conversion, write a function that matches
both variants and maps the error, then use `try translate(read(n))`.
See [scoped.tw](../../examples/scoped.tw).

### Void results

A function declared `->void` can use bare `return` or reach its closing
brace. Call it as a statement. Its result cannot initialize a variable or
participate in arithmetic. For a fallible operation without a success
payload use `Result(void,E)` with bare `Ok` and `Err(e)`. Write
`try closeInput(handle)` to propagate a close failure. A successful
close supplies no value to bind. Ordinary parameters, fields and locals
still require value types.

### Scoped cleanup

`defer f(args)` registers a named call. Its arguments are evaluated at
scope exit using the then-current values of the bindings in scope at
registration. The call can return void, a scalar, a record or multiple
values. The short form discards the result and rejects a `Result` to
avoid silently losing a failure. Use a block to decide what to do with it.

```tw
defer {
    let status = match close(n) { Ok=>0, Err(e)=>e }
    report(status)
}
```

Blocks can declare locals, loop and register their own deferred work.
They must finish locally. A `return`, propagating `try`, nested `errdefer`
or jump to an enclosing loop would conflict with the exit in progress.
To let a failed close determine a function's result, check it on the
success path and use `errdefer` for earlier failures.

Registrations run once in reverse order on ordinary scope exit, return,
propagation, break and continue. A loop iteration has its own scope.
Compute the return value first. `errdefer` participates in the same
ordering only when leaving the scope by returning an error or absence.
It requires a function returning an optional or result. A registration
in a block that already exited has expired. A trap aborts execution
without unwinding. Host resources still need a host-side recovery policy.

See [cleanup.tw](../../examples/cleanup.tw) for observable ordering and
[cat.tw](../../src/twbox/cat.tw) for a handle passed to the caller on
success and closed on transfer failure.

### Proposed

Extend constant evaluation to additional types and report resource exhaustion.
For scientific work, specify literal conversion, rounding, NaNs, signed
zero, reduction order, random streams and library versions. Use exact
checks where specified and explicit tolerances elsewhere. Treat build
reproducibility and numerical reproducibility as separate tests.

### Open for discussion

Measure shared cleanup blocks for programs with many exit paths.
Explore bounded generic specialization, multidimensional
arrays, sections, reductions and element-wise operations. Explain any
temporary storage before adding array syntax.

## 9. Libraries and development tools

### Proposed

Keep source interfaces available offline. Evaluate versioned Wasm custom
sections for parameter names, typed defaults, public layouts, documentation
and optional source. Put information needed for streaming compilation
before code. A stripped library can lose development features while
remaining executable. Verify optimization claims before relying on them.
See the [custom section plan](../../ROADMAP.md#wasm-custom-sections).

#### Compiler diagnostics

**Implemented.** Desktop compilers report independent errors across
functions. Here is a source file named `bad.tw`.

~~~tw
fn first(count:i32)->i32{return coutn}
export fn run()->i32{return first(1)+missing}
~~~

The compiler reports both errors in one run.

~~~
bad.tw:1:33: error TW0003: unknown name coutn
hint: Did you mean count?
fn first(count:i32)->i32{return coutn}
                                ^^^^^
bad.tw:2:38: error TW0003: unknown name missing
export fn run()->i32{return first(1)+missing}
                                     ^^^^^^^
~~~

The compiler retains the valid signature of `first` while it checks
`run`. It reports one error per failed body. Invalid declarations and
unmatched braces can prevent further recovery. The first status remains
the exit code. With `--diagnostics=json`, read one object per line on
stderr. The optional `hint` field provides suggestions.

Byte offsets start at zero. Lines and byte columns start at one. CRLF
counts as one line break, as do CR and LF alone. Tabs occupy one byte.
For selected type, name and punctuation failures the location points at
the offending token. Other failures report where parsing stopped. The
[host contract](../design/HOSTS.md#compiler-diagnostics) keeps numeric
codes available for small hosts and leaves room for editor integration.

#### Further tooling

Use structured output for editor support. Distinguish a definite error from a retained
runtime guard. Explore `///` documentation, `@test` functions and a common
annotation syntax. Separate layout obligations from optional hints.

Publish a short, versioned reference with runnable examples and negative
cases for people and language models. Test it offline by measuring first
compilation, correctness and correction attempts with the same tasks.

## 10. Evidence and compatibility

### Proposed

For each change, show the source rule, diagnostic cases, Wasm lowering,
required profile, native ABI and expected cost. A reader should be able
to estimate the work from the source. Record compiler code, peak RAM,
scratch storage, I/O and time separately from application code, data,
stack and time. Keep the baseline single-pass for fixed resource limits.

| Next decision | Evidence required |
| --- | --- |
| Extend borrows | Specify ownership across calls and check escape, aliasing and reset failures before accepting new descriptor forms. |
| Test indexing | Preserve order and trap timing for computed indices across optimization levels. |
| Extend cleanup | Exercise normal exit, early return, loop control and failure in a real file utility. |
| Extend multiple results | Compare core Wasm multi-value lowering with the existing storage convention. |
| Extend addressing | Preserve the Wasm test above 4 GiB and demonstrate native lowering, layout checks and narrowing diagnostics. |
| Promote a bootstrap change | Rebuild from the prior recovery set, repeat both E50 trials and compare artifacts. |

Preserve old profiles and reject unsupported requirements explicitly.
Advance a feature's status only with a reproducible example and a named
tool that implements it.
