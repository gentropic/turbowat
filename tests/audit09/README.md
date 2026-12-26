# Checks of edition 0.9 against its specification

~~~sh
sh tests/audit09/all.sh ./twc ./twmake
~~~

Run on Linux from the repository root. An optional third argument changes the
random seed. The expected results come from [the language chapters](../../docs/language/0.9/README.md)
and a Python model, never from the compiler.

| File | Checks |
| --- | --- |
| probes.py | One small program per rule. KNOWN lists open gaps. A gap that closes is reported. |
| expressions.py | Random integer expressions as constants, in `comptime fn` and at run time |
| programs.py | Random functions over records, arrays, products and enums. The same body runs as `comptime` and ordinary code. Option `b` infers types and calls a helper with labels, `t` keeps programs that trap, `m` changes values in place. |
| cache.py | Random edits to three modules and damaged cache files. A cached build must equal a clean one. |

Accepted programs run natively and in Node. A program that must be rejected
counts as correct for any error unless the probe names a code, so read the
message when adding one.

The suite includes aggregate matches inside inferred arrays and products,
provider-side compile-time functions and argument capture for deferred calls.
