# TurboWAT E04 · Compiler design notes

22 December 2026

## Scope

Given the opening brace through the closing brace of a function with one mutable i32 parameter named n, body.tw produces a complete length-prefixed Wasm function body. The source can have whitespace and double-slash comments before and after the braces. Include exactly one return at the end of the outer block.

```js
{
    const limit: i32 = n
    let i = 0
    let total = 0
    while i < limit {
        if i & 1 { total = total + i }
        else { total = total - 1 }
        i = i + 1
    }
    return total
}
```

Leading let and const declarations require initialization. The annotation is optional and supports only i32. No duplicate bindings, declaration after the first statement, nested declarations, or implicit variables. The compiler copies a new name into its slot, compiles the initializer with the old visible count and then publishes the slot. This rejects self-reference. Assignment consults a separate const flag. There is no shadowing.

The expression subset follows E03-DESIGN.md. Variable names follow the seed's ASCII spelling and reserved word list. A statement can start immediately after an expression without a semicolon. Use braces around every branch, including an else containing another if. There are no early returns, calls, memory operations in input programs or multiple values in this experiment. The compiler implementation itself uses the seed's broader grammar.

## Lookahead and control flow

Expression parsing stops at an identifier or a brace when a value is complete, without consuming that delimiter. If a value is still needed it reports an operand error. It preserves the precedence stack and integer encoding rules from E03. Source lives in a caller-owned slice and names may be inspected more than once within the current token. A pipe reader remains future work.

The statement loop stores one tag per open block. The tags distinguish then, loop and else. Closing a then delays its end instruction by one token. An else consumes the pending branch and emits else. Any other token causes end to be emitted first. This also handles two adjacent closing braces. Closing a loop emits br 0 and two ends. Its header already emitted block, loop, the condition, eqz and br_if 1. Source nesting uses the explicit stack. No recursive descent through statement blocks is required.

There are two output patches. Reserve the first 12 bytes, emit the instructions and final end, then fill in the following record.

| Offset | Bytes | Meaning |
|---:|---:|---|
| 0 | 5 | Padded unsigned LEB size of everything after this field |
| 5 | 1 | One local group |
| 6 | 5 | Padded unsigned LEB count excluding n |
| 11 | 1 | i32 value type 0x7f |
| 12 | variable | Instructions through the final end |

The five-byte slots match front.c. The largest permitted memory slice fits in three significant LEB groups. The parser needs a writable sink. A stream-only target can spool the encoded body to scratch. No source-sized token array, instruction list or syntax tree is constructed. The current C seed and backend are unchanged from the E03 archive.

## Instance interface

Memory contains two fixed 64 KiB pages. All fields below are little-endian i32 except the byte arrays. The caller initializes addresses 0, 4 and 8 and writes the source bytes before calling run(source_byte_count). Calls sharing an instance must be serialized.

| Address | Meaning |
|---|---|
| 0, 4, 8 | Source address, output address, output capacity |
| 12 | Visible slots including n |
| 16 | First positive error, zero on success |
| 20 | Absolute next output byte |
| 24 | Absolute output limit while compiling, relative source cursor on return |
| 28 | Operator high-water address, subtract 800 for bytes |
| 32–799 | 24 name slots with a length byte and 31 ASCII bytes each |
| 800–861 | 31 pending expression operators, two bytes each |
| 864–887 | Binding flags, one byte per slot |
| 888–918 | Up to 31 open statement blocks |
| 920 | Control high-water address, subtract 888 for bytes |
| 928–131071 | Disjoint caller-owned source and output ranges, either order |

Unused gaps are reserved. Both buffers must start at or beyond 928 and fit in memory. The return value is the full record length on success or the negative error code. Discard partial writes on any error. The byte cursor describes the parser's position when it stopped. It may follow a scanned name or literal or point at a delimiter that caused reduction. It is not necessarily the first byte of the offending token.

| Code | Diagnostic |
|---:|---|
| 1–8 | E03 operand, continuation, name, integer, operator stack, output, comparison chain and layout errors respectively |
| 9 | Missing delimiter or invalid type |
| 10 | Duplicate, reserved or invalid declaration name |
| 11 | Slot limit |
| 12 | Assignment to const |
| 13 | Unexpected statement, misplaced declaration, missing final return or early return |
| 14 | Block stack exhausted |
| 15 | Input after the function |

The C reference shares a depth budget across recursive expressions and statements. E04 bounds these stacks independently. The two implementations may reject different programs near those resource limits.

## Measurements

| Item | E03 | E04 |
|---|---:|---:|
| Source bytes | 6,896 | 13,634 |
| Wasm bytes | 2,158 | 4,035 |
| Static instruction occurrences | 1,063 | 1,989 |
| Distinct Wasm opcodes | 28 | 28 |
| Raw x86-64 bytes | 6,980 | 13,242 |
| Raw 8086 bytes | 10,980 | 20,351 |
| Compact 8086 bytes | 10,788 | 20,063 |
| Fixed workspace before buffers | 864 | 928 |
| Deepest observed stack write below entry SP | 152 | 280 |

The 64 extra workspace bytes cover mutability, control state and padding. The native images exclude loaders, guest RAM and native stack. The harness reserves 128 KiB of guest memory separately. The stack numbers are sample measurements from different fixtures, not proven bounds. The 31 nested if example used 31 control bytes and 244 bytes of native stack. The 300-assignment example used no control bytes, two operator bytes and 280 native stack bytes. The two inventories have identical opcode names. An interpreter still needs module loading, call semantics and memory support.

Of 120 cases, 63 valid records matched front.c exactly, including patches. The 57 negative cases included 15 short output capacities, invalid layouts, invalid syntax, mutability and resource checks. Each compiler result and all 131,072 guest bytes matched across V8, Linux x86-64, baseline and compact 16-bit x86. The independent body.js wrapper supplied the Wasm section envelope. Each successful record was executed with five inputs in V8 and again as compact native code under Unicorn. Expected values came from Python. Native execution used emulation, without physical 8086 timing or instruction certification.

The editor runs each generated function in a new browser worker and terminates it after two seconds. The downloaded module has no timeout of its own. Browser tests verified a saved module, diagnostics, runaway loop recovery and layout at 390 and 1280 pixels.

## E05 decision

Move signature and section emission into TurboWAT. Start with one complete module and the current fixed profile. Then generalize to multiple functions, parameter tables, earlier-function calls and bounded argument parsing. Keep the expression and statement snapshots as regression fixtures. The growing native image makes code segment pressure worth measuring before adding another language feature. No complete self-build or minimum hardware claim follows from E04.
