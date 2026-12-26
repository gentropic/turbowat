# 8. Functions, receivers and results

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Functions have ordered typed parameters and ordered results. An associated function has an explicit receiver parameter if used as a method. There is no implicit `self`, inheritance, constructor execution, virtual lookup or signature-based overload search.

```tw
struct Point { x:i32, y:i32 }

fn Point.shift(p:Point, dx:i32, dy:i32=0) -> Point {
    return Point{x:p.x+dx, y:p.y+dy}
}
```

`p.shift(2)` and `Point.shift(p,2)` select the same declaration. The latter is also how a caller can disambiguate a receiver. An associated function without a suitable first parameter may be called through the type, never through a value.

**Specified.** Only the type's defining module may add associated declarations. Resolve `v.f(args)` first against the receiver's static type. If absent, try the unique visible ordinary function `f` with `v` occupying position zero. An incompatible associated declaration is an error. No implicit dereference chain. Ordinary borrowing conversions in [13](13-borrows.md) still apply. Apply this resolution to statement calls, deferred calls, temporary values, nested fields and expressions alike. Changes to an associated set invalidate dependent fallback resolutions. A dependency update that redirects an existing call should identify its old and new targets.

## Binding arguments

**Specified.** Resolve the function before executing operands. Bind the receiver first, then the consecutive positional arguments from the left. After the first label require labels for all remaining arguments. Each label matches exactly one parameter name. Reject unknown, duplicate, already supplied or missing required positions. A required parameter can follow an optional one. Reject a default that is ill-formed even for an unused function.

A bare `*` in a parameter list makes every following parameter keyword-only. It occupies no argument slot. Allow one marker followed by at least one parameter. For `fn open(path:str, *, truncate:bool=false)`, accept `open(path,truncate=true)` and reject `open(path,true)`. Preserve the boundary in the public interface.

Evaluate the receiver once, then supplied arguments once in written order. Capture each value at its own evaluation point. Fill unoccupied positions with fresh copies of the provider's typed constant defaults. Transfer in declaration order. A failure suppresses later evaluations and the invocation. An aggregate default is an independent value on each call. Default expressions use [constant evaluation](16-constants.md).

**Proposed extension.** Allow pure dependent defaults such as `end:usize=data.len` after `data:[]u8`. Evaluate only omitted defaults, in parameter order after capturing all supplied arguments. Read earlier captured parameters without moving them or evaluating their sources again. Initially allow projections, length and pure primitive operations. Reject later references, mutation and arbitrary calls. A trap prevents invocation. Publish the typed expression and its dependencies. A consumer lacking support must reject the interface.

For `fn pair(a:i32,b:i32)->(i32,i32)` returning `(a,b)`, `pair(b=next(),a=next())` returns `(2,1)` if the calls return 1 then 2. `pair(1,a=2)` fails. A direct backend may need argument scratch for reordered values.

## Results

**Specified.** An omitted result type means void. A non-void function must not reach its closing brace on a reachable normal path. Multiple results form a product. `return a,b` abbreviates `return (a,b)`. A single matching product can be forwarded, stored and later destructured. A typed destructuring position requires exact identity. Parameters, loop variables and match binders cannot use `_` except where the grammar explicitly admits a discard. `_` explicitly consumes one permitted discard. See [12](12-errors.md) for fallibility.

Ordinary calls may stand alone, with an optional unused-value warning. Enforce [failure handling](12-errors.md) and release obligations even when a result is ignored. Products can be passed, stored in arrays and returned as single values. **Proposed spelling.** `p.0` projects the first component. Require an unsuffixed decimal position in range. The ordinary rules on moving from a place still apply.

**Specified.** Recursive functions have complete signatures before body checking. Stack exhaustion is a reported resource failure or trap, never an implicit change of result.

**Implemented.** [Call parsing](../../../compiler/frontend/calls.tw), [labels](../../../examples/labels.tw) and [unpacking](../../../examples/unpack.tw) demonstrate ordinary binding. Edition 0.9 adds [stored products](../../../examples/products09.tw), zero-based positional projections and keyword-only parameters. Both the provider and the generated consumer binding preserve the keyword-only boundary. A stored product may be destructured after the original call. A projection such as `(left(),right()).0` evaluates both calls in order. A typed destructuring position must match the component exactly, including signedness. Bare integer literals can still take their type from the destination. A typed destination can widen a whole stored product losslessly. Both ordinary and compile-time functions accept comma returns. [Statement parsing](../../../compiler/frontend/statements.tw) rejects some receiver calls that work in qualified form. Export and frame choices still affect recursion. These restrictions are absent from the proposal.

---

[Expressions, conversions and operators](07-expressions.md) ← · [Contents](README.md) · → [Records, variants and matching](09-data.md)
