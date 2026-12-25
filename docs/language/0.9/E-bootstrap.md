# E. Recovery subset

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Recovery must be described independently of the workstation toolchain. Keep an inspectable source route, a frozen starting point, host requirements, exact inputs and intermediate comparisons. The machine doing recovery need not have a native generator for itself if it can execute the required Wasm and supply the bindings.

**Specified.** Keep the recovery language stable as application editions evolve. Use a bridge when the current compiler source exceeds the preceding stage. Each stage names its input edition, required operations, host services and expected outputs. A language change alone never requires rewriting the frozen seed. A changed bridge requires a fresh comparison from the preceding trusted stage.

Aim for an offline distribution containing source and frozen routes, interpreter, complete tool sources, dependency inventory, independent vectors, expected comparisons and printable recovery instructions. Record which artifacts require an existing OS or toolchain. A bitwise match demonstrates reproducibility for those inputs.

**Implemented.** Follow the [Linux seed runbook](../../runbooks/SEED.md). The frozen [module source](../../../bootstrap/module.tw) uses historical integer conditions and comparisons. The source route rebuilds its Wasm using [front.c](../../../seed/front.c). [recover.c](../../../seed/recover.c) interprets trusted compiler modules. Check the seed fixed point, then the bridge, the [frontend inventory](../../../tools/twc.units), the native toolchain and successive generations. Use a fresh output directory and compare exact artifacts. The runbook defines required utilities and failure handling. Do not compile that historical source under new arithmetic defaults.

## Candidate BOOT1 floor

**Proposed.** Define a small testable subset of [A](A-grammar.md). This is a proposed porting floor. Sufficiency to rebuild the current frontend from converted sources remains to be demonstrated.

- Admit private or exported functions with named `i32` or `bool` parameters and a single explicit result of either type. Admit quoted function imports with the same signatures and supplied host contracts. No defaults or generic parameters. Require declaration before use except self-recursion.
- Admit initialized single-name locals, assignment, direct positional calls, explicit discard, `if`, `while`, `break`, `continue`, `return` and `unsafe`. Use decimal and hex i32 literals, bool literals, parentheses, integer and boolean operations including comparisons and explicit conversions between i32 and bool. For raw word access additionally permit `usize` conversion of offsets and `bits[usize]` from i32. Preserve modular arithmetic and required traps as in [7](07-expressions.md).
- Use one wasm32 memory, i32 parameters, locals and results, structured branches, direct calls, constants, comparisons, bit operations, integer arithmetic, loads, stores, drop and trap. Require no tables, implicit allocation, floating point, i64, multivalue, SIMD or component runtime. A host may expose byte streams through explicit imports.
- Supply stable input bytes, a repeatable read or spool, indexed scratch records, workspace ownership, explicit inter-module bindings, diagnostic output and commit-or-fail artifact output. Identify each module's private state and any shared ranges before execution.

```tw
export fn count(n:i32) -> i32 {
    let i = 0
    while i < n { i = i + 1 }
    return i
}
```

Expect 0 for negative inputs and 3 at 3. Reject a floating signature for this floor. A new interpreter should test a scalar program, a multi-module exchange and a reproducible compiler generation in that order. Report interpreter bytes, resident workspace, guest memory, stack, scratch traffic and time separately.

**Open.** Audit actual historical opcodes and service calls against any new minimal runner. TW0 may be a research vehicle. It has no required role in the interchange format.

---

[Lowering examples](D-lowering.md) ← · [Contents](README.md) · → [Conformance cases](F-cases.md)
