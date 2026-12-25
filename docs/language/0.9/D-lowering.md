# D. Lowering examples

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Proposed.** Illustrative complete Wasm text. These examples fix observations and allow other instruction sequences. Here `guard` implements `n != 0 && 12/n > 1`. `add` implements ordinary i32 addition. `addOrTrap` illustrates a signed guard for callers that explicitly require a trap. It uses a different failure policy from `checkedAdd`, which returns absence. Both operands of the latter are already captured.

```wat
(module
  (func (export "guard") (param $n i32) (result i32)
    local.get $n
    if (result i32)
      i32.const 12
      local.get $n
      i32.div_s
      i32.const 1
      i32.gt_s
    else
      i32.const 0
    end)
  (func (export "add") (param $a i32) (param $b i32) (result i32)
    local.get $a
    local.get $b
    i32.add)
  (func (export "byte") (param i32 i32 i32) (result i32)
    local.get 0
    local.get 1
    i32.add
    local.get 2
    i32.mul
    i32.const 255
    i32.and)
  (func (export "addOrTrap") (param $a i32) (param $b i32) (result i32)
    (local $s i32)
    local.get $a
    local.get $b
    i32.add
    local.set $s
    local.get $a
    local.get $s
    i32.xor
    local.get $b
    local.get $s
    i32.xor
    i32.and
    i32.const 0
    i32.lt_s
    if
      unreachable
    end
    local.get $s))
```

A signed sum overflows exactly when both operands differ in sign from the wrapped sum. The mask tests those two sign changes. This lowering adds one scratch word and no wider operations. `add(-1,1)` returns zero. `add(2147483647,1)` returns -2147483648 and `add(-2147483648,-1)` returns 2147483647. Only `addOrTrap` traps on these inputs. `guard(0)` returns zero without division. An eager `select` with a dividing operand would trap.

## Recovering narrow operations

`byte` implements `(a+b)*c` on three u8 values. Keeping only the final low byte is equivalent to reducing after both operations because multiplication preserves congruence modulo 256. A following byte store could also absorb the last mask. A native byte instruction can perform the reduction if upper bits are unobservable. Restore the correct extension before a wider consumer sees the result.

Optional [metadata](21-wasm.md) can point to narrow arithmetic sequences. Validate the actual operations and every use. For `u16(a+b)` with byte operands 200 and 100, the widened result must be 44. Dropping the mask before widening would return 300. Likewise, `((a+b) >> 1)` must yield 22, not 150. Preserve narrowing before observable comparisons, division or shifts unless independently proved redundant.

## Reordering a call

For `pair(b=next(),a=next())`, call `next` into scratch B and then into A. Push A then B. Two consecutive successful calls yielding 1 and 2 supply 2 and 1. If the second traps, retain the first effect and skip `pair`. An aggregate temporary snapshots bytes at the same point as the scalar store. A compiler can keep values on the operand stack when their eventual order allows it.

## Checked indexing

For a validated array of four-byte elements, capture base, count and index. Check the original index against count before truncation. A prior proof of the full array extent permits scaling a valid index without overflow. Otherwise first prove the extent using [C](C-layout.md). The runtime work is independent of array length. Creating or copying the array still costs space and potentially linear time.

## Cleanup and propagation

Branch from each failure to a block that saves the outgoing tag and payload and runs exactly the actions registered along that path. Common suffixes can share code if their captured values and liveness agree. On ordinary return skip failure-only actions. Only the final successful exit copies staged results. A cleanup trap bypasses publication. A structured loop can reuse its registration space after each iteration. Computed maxima and spills belong in the build's resource report.

---

[Object and call layouts](C-layout.md) ← · [Contents](README.md) · → [Recovery subset](E-bootstrap.md)
