# 2. Source representation and tokens

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** Source files use `.tw`. Wasm text uses `.wat`. Identifiers are case-sensitive. Ordinary identifiers start with an ASCII letter or underscore and continue with those characters or decimal digits. `_` alone denotes a discard or wildcard only in contexts listed in [A](A-grammar.md). There is no case folding.

**Proposed.** Decode UTF-8 strictly. Reject invalid sequences, raw NUL and an interior byte order mark outside literals or comments. Ignore one leading UTF-8 signature when tokenizing. Preserve original byte offsets. Treat CRLF as one line break, as well as isolated CR and LF. Space and horizontal tab are the other separators. `//` consumes through the byte preceding the line break or EOF. No nested comment syntax. No preprocessing.

Select the longest legal token at each position. Reserve `..` before considering a decimal point, so `0..3` starts a range. A decimal fraction requires digits on both sides of its point. A minus is an operator. Reject a numeric token immediately followed by an identifier continuation other than an exact suffix. Do not split a bad suffix into the next statement.

## Literals

**Proposed.** Integer tokens use decimal, `0x` hexadecimal or `0b` binary. No implicit octal. A single underscore may separate adjacent digits in the same part. A fixed-width integer suffix selects the type. Unsuffixed integers start as exact magnitudes for [5](05-types.md). For a directly negated literal, range-check the signed result. `-128i8` succeeds and `128i8` fails. Decimal floating literals use [17](17-numerics.md).

Single quotes encode exactly one byte. Inside either quote, allow printable ASCII other than the active quote and backslash, and the escapes `\0`, `\t`, `\n`, `\r`, `\\`, the escaped active quote and `\xHH` with exactly two hex digits. Double quotes also admit raw Unicode scalars except line breaks and controls U+0000 through U+001F and U+007F. Preserve encoded bytes without normalization. A byte-string prefix `b` must touch the opening double quote. In an ordinary string the resulting bytes must also form valid UTF-8. See [10](10-text.md).

`'A'` is byte 65. `'é'` is invalid because its UTF-8 representation takes two bytes. `b"\xFF"` has one byte. `"\xFF"` is invalid in the candidate edition.

## Where statements end

**Specified.** Braces delimit blocks. Indentation has no semantic effect. A newline after a complete statement, import or declaration ends it. Use a semicolon to separate two on one line. The last item before a block close or EOF needs no terminator. Blank lines and comment-only lines add none. Preserve the newline after a line comment.

**Proposed details.** Normalize a terminating newline or explicit semicolon to `SEP` in [A](A-grammar.md). At an item boundary consume one separator, ignoring adjacent whitespace and line breaks. An explicit trailing semicolon is allowed. Reject empty semicolon statements. Insert no separator inside a parenthesized expression, argument or parameter list, bracketed construct, field list, record literal or match arm list. Their own delimiters and commas still apply. A statement block nested in any of those contexts starts its own separator context.

Continue after an incomplete expression (including a trailing binary operator), an incomplete header awaiting its block or a comma. Attach `else` to the preceding conditional across newlines unless an explicit semicolon intervenes. A bare `return` at end of line always ends the statement. Reject it in a non-void function. To wrap a return expression open parentheses on the return line. A leading operator on the next line cannot extend a completed statement.

```tw
fn scale(p:&mut i32) {
    let x = 2; let y = 3
    p.* = x *
        y
}
```

This stores 6. Moving the multiplication sign to the start of the next line is a syntax error. `p.*` is a postfix dereference. A bare `*` still multiplies or marks keyword-only parameters. Reject prefix dereference.

**Implemented.** [Lexer](../../../compiler/frontend/lexer.tw), [literal decoder](../../../compiler/frontend/numbers.tw) and [slice tests](../../../tests/slices.test.js) cover existing source spellings. Today plain double quotes produce bytes and allow arbitrary escaped bytes. The text distinction and expanded numeric grammar are proposals.

---

[Charter and design principles](01-charter.md) ← · [Contents](README.md) · → [Names, scopes and visibility](03-names.md)
