# F. Conformance cases

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Implemented.** Baseline observations for `2a0d175`. Compile each fenced program separately through the current frontend, validate it as core Wasm and invoke `run` with the indicated arguments. A baseline success can expose a defect. Never convert observations into required semantics automatically.

### B1 • Resolution

**Baseline** — `run(0)` yields 38. The default folds unsigned division to 3 while the ordinary call returns 8. The candidate diagnoses the declaration under [16](16-constants.md).

```tw
fn div_u(a:i32,b:i32)->i32 { return 8 }
fn f(x:i32=div_u(6,2))->i32 { return x }
export fn run(n:i32)->i32 { return f()*10+div_u(6,2) }
```

### B2 • Assignment

**Baseline** — `run(3)` yields 43. The right side must see both old values.

```tw
frames auto
fn swap(a:i32,b:i32)->(i32,i32) { return b,a }
export fn run(n:i32)->i32 {
    let x = n
    let y = n+1
    x,y = swap(x,y)
    return x*10+y
}
```

### B3 • Numeric boundary

**Baseline** — `run(2147483647)` yields -2147483648. The 0.9 rule preserves that result. An explicit checked addition instead yields absence.

```tw
export fn run(n:i32)->i32 { return n+1 }
```

### B4 • Constant result storage

**Baseline** — `run(0)` yields 0 through the success arm. The proposed initializer rule rejects this program before execution.

```tw
frames auto
export fn run(n:i32)->i32 {
    let a:[1]Result(i32,i32) = []
    let r = a[n]
    return match r { Ok(x)=>x, Err(e)=>99 }
}
```

### Repository vectors

Use a fresh instance per input. Check [cleanup](../../../examples/cleanup.tw) at 0 and 1 for 4221 and 231. Check [scoped](../../../examples/scoped.tw) at 0 and 41 for 30 and 42. Check [packed](../../../examples/packed.tw) at 0 and 1 for 42, and at 2 for a bounds trap. Check [labels](../../../examples/labels.tw) at 3 for 8 and [unpack](../../../examples/unpack.tw) at 3 for 53.

## Candidate obligations

**Proposed.** Each row is a separate test obligation. Build with Systems wasm32 unless a row specifies another contract. For negative translations require rejection in the indicated category and no published artifact. Runtime traps require successful translation of the dynamic case. Compare the effect prefix through the first failure.

| Case | Fixture or mutation | Required observation |
| --- | --- | --- |
| C01 | Call `emit(1)` before a dynamic out-of-bounds load | One emission, then trap in optimized and plain builds |
| C02 | Lex `0..3`, `1__0`, `b"\xFF"`, `"\xFF"` separately | Range tokens, lexical error, one byte, text error |
| C03 | Parameter `private` versus modifier `private fn` | Accept identifier, reject modifier |
| C04 | Change omitted exported default from 2 to 3 | Reject stale consumer, rebuilt caller supplies 3 |
| C05 | Pass `a.Id` as unrelated `b.Id` with equal layout | Type error at argument, relate both declarations |
| C06 | `a[index()] += delta()` with invalid index | Index once, bounds trap, zero calls to delta |
| C07 | [Guard and sum](D-lowering.md) with zero and both overflow directions | False with no division, both sums wrap, both explicit guards trap |
| C08 | `pair(b=next(),a=next())` from [8](08-calls.md) | Effects 1 then 2, result (2,1). Duplicate label rejected |
| C09 | Omit `None` from `price` | Exhaustiveness error. Full example returns 3 for absence |
| C10 | Iterate `"é!"`, validate bytes from index 1 | Offsets 0 and 2, invalid suffix yields absence |
| C11 | Loop `3..2` then `0..3` with a deferred log and continue | No first-loop effects, then logs 0, 1, 2 |
| C12 | [save](12-errors.md) at 0 and 1, then trap in log(3) | 21, 31, then only attempted 3 and no publication |
| C13 | Return `head(a[:])` from a local array | Lifetime error traces local, call and return |
| C14 | Rewind then recover a pre-mark checked handle | Stale handle rejected even after address reuse |
| C15 | Instantiate `identity` at i32 twice, check unconstrained `first` | Same identity, missing copy constraint diagnostic |
| C16 | Required `false && 1/0 == 1` versus `true && 1/0 == 1` | False, then constant error |
| C17 | Scientific, divide 1.0 by each signed zero | Positive then negative infinity |
| C18 | Optional shared cells, two atomic increments | Old values {0,1}, final 2 |
| C19 | Bind a raw console function without permission | Capability error before invocation |
| C20 | Compile `sizeof(usize)` at both widths | 4 then 8, independent of host |
| C21 | Strip custom sections and invoke with equivalent bindings | Same effects. Missing required typed link evidence rejected separately |
| C22 | Use `fn f() {` then CRLF then `let x = q }` with the [diagnostic rules](22-conformance.md) | Unknown name `q` at [18,19), line 2, column 9 |
| C23 | Provider writes half an `area32` output then returns failure | Destination unchanged, unrelated host effects retained |
| C24 | Pass a seven-byte packed record as L1 without conversion | Interface mismatch before access |
| C25 | After `let x = 2` place `p.* = x` on the next line with `p:&mut i32` | Store 2. A second line starting with `*3` is a syntax error |
| C26 | `a:u8` equal to 200 with `a+100`, `a+300`, `a+300u16` | 44 as u8, literal error, 500 as u16 |
| C27 | Mix `u8` and `i8`, then `u64` and `i64` | i16, then reject without explicit conversion |
| C28 | `false & probe()` versus `false && probe()` with a boolean probe | One call versus none, both false |
| C29 | [Byte kernel](D-lowering.md) at 200, 100, 3 with verified, absent or misleading width hints | 132 in every case. Widening the intermediate sum alone yields 44 |
| C30 | Narrow `u8(300)` versus `let x:u8 = 300` | 44 versus literal error |
| C31 | A local `geometry/vector.tw` with `export fn size() -> i32 { return 2 }` | A manifest-free client importing `geometry.vector as v` can call `v.size()`. Removing `export` rejects access |
| C32 | Keyword-only `truncate` in [8](08-calls.md) | Accept labelled argument, reject second positional argument |
| C33 | `Some(0) orelse next()` with expected `?i32` on the left | Return zero without calling next |
| C34 | Acquire an owner, register `errdefer release(r)`, then fail initialization or return `Ok(r)` | One release on failure, none before successful handoff |
| C35 | `"é!".slice(0,2)` and `"é!".slice(1,1)` | Valid borrowed prefix, then absence |
| C36 | [Square default](16-constants.md) and explicit override `limit(3)` | 256 then 3 |
| C37 | Resolve an old handle after slot reuse and after pool replacement | Reject both stale lookups |
| C38 | Infer `identity(3)` and explicitly call `identity[i32](3)` | Same type and specialization key |
| C39 | [Scale](02-source.md) with LF, CRLF or a trailing comment after multiplication | Store 6. Remove the semicolon between declarations on the same line and reject |
| C40 | [Flags](C-layout.md) from 0x12F5, set ready to one | 0x12FD with gaps intact. Writing mode 8 traps before changing the word |
| C41 | Overlap two bit ranges, cross the backing width, use an empty range or borrow a member | Reject each. Full-width u8 range 0..8 accepts 255 |
| C42 | Two seven-byte packed samples versus two L1 samples, then raise L1 alignment to 16 | 14, 16 and 32 total bytes. Reject a mismatched public layout |
| C43 | Request i64 on a narrower processor, then require unavailable hardware acceleration | Accept with an equivalent software path. Reject unmet hardware requirement |
| C44 | Build identical source under different editions using a warm cache | Distinct entries. A failed parse never retries another edition |
| C45 | Split `return` from its value in a non-void function, then wrap the value in parentheses opened on the return line | Reject bare return, accept parenthesized continuation |
| C46 | Put `else` on the next line, then insert an explicit semicolon before it | Accept attached else, reject detached else |
| C47 | Decode a module with misleading width hints, then strip all custom sections | Same values and trap order. No safety check removed solely by metadata |

For host parity, repeat eligible runs through an independent Wasm engine and the standalone Windows and Linux toolchains. Compare diagnostics by code and span, application values by declared type, and ordered external effects with deterministic host doubles. Track unsupported cases apart from passing cases. Measure recovery separately under [E](E-bootstrap.md). No row here claims an executed 0.9 suite.

---

[Recovery subset](E-bootstrap.md) ← · [Contents](README.md) · → [Compiler gaps](GAPS.md)
