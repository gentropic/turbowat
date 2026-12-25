# 2. Source representation and tokens

[TurboWAT 0.9](README.md) · Review draft · [Decisions](DECISIONS.md)

**Specified.** Source files use `.tw`. Wasm text uses `.wat`. Identifiers are case-sensitive. Ordinary identifiers start with an ASCII letter or underscore and continue with those characters or decimal digits. `_` alone denotes a discard or wildcard only in contexts listed in [A](A-grammar.md). There is no case folding.

**Proposed.** Decode UTF-8 strictly. Reject invalid sequences, raw NUL and an interior byte order mark outside literals or comments. Ignore one leading UTF-8 signature when tokenizing. Preserve original byte offsets. Treat CRLF as one line break, as well as isolated CR and LF. Space and horizontal tab are the other separators. `//` consumes through the byte preceding the line break or EOF. No nested comment syntax. No preprocessing.

Select the longest legal token at each position. Reserve `..` before considering a decimal point, so `0..3` starts a range. A decimal fraction requires digits on both sides of its point. A minus is an operator. Reject a numeric token immediately followed by an identifier continuation other than an exact suffix. Do not split a bad suffix into the next statement.

## Literals

**Proposed.** Integer tokens use decimal, `0x` hexadecimal or `0b` binary. No implicit octal. A single underscore may separate adjacent digits in the same part. A fixed-width integer suffix selects the type. Unsuffixed integers start as exact magnitudes for [5](05-types.md). For a directly negated literal, range-check the signed result. `-128i8` succeeds and `128i8` fails. Decimal floating literals use [17](17-numerics.md).

Single quotes encode exactly one byte. Inside either quote, allow printable ASCII other than the active quote and backslash, and the escapes `\0`, `\t`, `\n`, `\r`, `\\`, the escaped active quote and `\xHH` with exactly two hex digits. Double quotes also admit raw Unicode scalars except line breaks and controls U+0000 through U+001F and U+007F. Preserve encoded bytes without normalization. A byte-string prefix `b` must touch the opening double quote. In an ordinary string the resulting bytes must also form valid UTF-8. See [10](10-text.md).

`'A'` is byte 65. `'é'` is invalid because its UTF-8 representation takes two bytes. `b"\xFF"` has one byte. `"\xFF"` is invalid in the candidate edition.

## Where statements end

**Proposed.** No semicolon token. Line breaks normally act like spaces. Parse an expression until the next token cannot continue it. Delimiters, a comma, a block boundary and a following declaration can end it. Thus `let a = 1 let b = 2` is two statements. A leading infix operator on the next line continues an expression except for a line-leading dereference assignment as defined in [A](A-grammar.md). In a void function `return` takes no operand. Other functions require the operand even after a newline. [A](A-grammar.md) resolves brace and call ambiguities.

**Implemented.** [Lexer](../../../compiler/frontend/lexer.tw), [literal decoder](../../../compiler/frontend/numbers.tw) and [slice tests](../../../tests/slices.test.js) cover existing source spellings. Today plain double quotes produce bytes and allow arbitrary escaped bytes. The text distinction and expanded numeric grammar are proposals.

---

[Charter and design principles](01-charter.md) ← · [Contents](README.md) · → [Names, scopes and visibility](03-names.md)
