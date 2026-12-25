# A. Grammar

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Proposed.** Candidate surface grammar. Quoted strings are terminals. Braces repeat zero or more times, brackets mark optional material and parentheses group alternatives. Uppercase token names come from [2](02-source.md) and [B](B-words.md). Apply the [separator rules](02-source.md) before matching `SEP`. End the unit at EOF. Ignore leading blank lines. In this grammar `item` order requires all imports before other declarations.

```ebnf
unit       = [ item, { SEP, item }, [ SEP ] ] ;
item       = importDecl | declaration ;
importDecl = "import", ( path, [ "as", ID ] | STRING, STRING, "fn", ID, signature ) ;
path       = ID, { ".", ID } ;
declaration = [ "export" ], ( function | record | bitfield | variant | constant ) ;
constant   = "const", ID, [ ":", type ], "=", expr ;
function   = [ "comptime" ], "fn", [ ID, "." ], ID, [ generic ], signature, block ;
generic    = "[", parameter, { ",", parameter }, "]" ;
parameter  = ID, [ ":", ( "Copy" | "Integer" ) ] ;
signature  = "(", [ formals ], ")", [ "->", type, [ "from", ID ] ] ;
formals    = "*", ",", params | params, [ ",", "*", ",", params ] ;
params     = formal, { ",", formal } ;
formal     = ID, ":", type, [ "=", expr ] ;
layout     = "packed" | "align", "(", expr, ")" | "extern", "(", ID, ")" ;
bitfield   = "bitfield", ID, ":", ID, "{", bit, { ",", bit }, "}" ;
bit        = ID, ":", INT, "..", INT ;
record     = [ layout ], "struct", ID, [ generic ], "{", [ field, { ",", field } ], "}" ;
field      = ID, ":", type ;
variant    = "enum", ID, [ generic ], "{", case, { ",", case }, "}" ;
case       = ID, [ "(", type, ")" ] ;
type       = named | "?", type | "&", [ "mut" ], type
           | "[", ( expr, "]" | "]", [ "mut" ] ), type
           | "(", type, ",", types, ")" ;
named      = path, [ "[", types, "]" ] ;
types      = type, { ",", type } ;

block      = "{", [ statement, { SEP, statement }, [ SEP ] ], "}" ;
statement  = binding | assignment | invocation | "try", invocation
           | "return", [ expressions ] | conditional | "while", expr, block
           | "for", ID, [ ",", ID ], "in", expr, [ "..", expr ], block
           | "break" | "continue" | "unsafe", block
           | ( "defer" | "errdefer" ), ( invocation | block ) ;
binding    = ( "let" | "const" ), slot, { ",", slot }, "=", expr ;
slot       = target, [ ":", type ] ;
target     = ID | "_" ;
assignment = unary, assignOp, expr | target, { ",", target }, "=", expr ;
assignOp   = "=" | "+=" | "-=" | "*=" | "/=" | "%=" | "&=" | "|=" | "^="
           | "<<=" | ">>=" | ">>>=" ;
conditional = "if", expr, block, [ "else", ( block | conditional ) ] ;
invocation = primary, { suffix }, call ;

expressions = expr, { ",", expr } ;
expr       = unary, { binary, unary }, [ recovery ] ;
recovery   = "orelse", ( expr | "return", [ expr ] ) | "catch", ID, block ;
unary      = prefix, unary | primary, { suffix } ;
prefix     = "-" | "!" | "~" | "&", [ "mut" ] | "try" ;
binary     = "+" | "-" | "*" | "/" | "%" | "<<" | ">>" | ">>>"
           | "&" | "|" | "^" | "&&" | "||" | "==" | "!="
           | "<" | ">" | "<=" | ">=" ;
primary    = ID | INT | FLOAT | BYTE | STRING | BYTES | "true" | "false"
           | "(", [ expressions ], ")" | "[", [ expressions ], "]"
           | literal | selection | query | "comptime", "(", expr, ")" ;
literal    = named, "{", [ init, { ",", init } ], "}" ;
init       = ID, ":", expr ;
suffix     = ".*" | ".", ( ID | INT ) | call | "[", ( expr | [ expr ], ":", [ expr ] ), "]" ;
call       = [ "[", types, "]" ], "(", [ argument, { ",", argument } ], ")" ;
argument   = [ ID, "=" ], expr ;
selection  = "match", expr, "{", arm, { ",", arm }, "}" ;
arm        = ( "_" | path, [ "(", target, ")" ] ), "=>", expr ;
query      = ( "sizeof" | "alignof" ), "(", type, ")"
           | "offsetof", "(", type, ",", ID, ")" ;
```

## Disambiguation

1. Read postfix chains maximally. In an invocation statement the last suffix must be a call. Parse a prefix once and use the following assignment token or comma to select assignment. For a single name both assignment productions have the same meaning. Validate places under [6](06-values.md). One slot receives a whole value. Multiple slots unpack one matching product.
2. In a condition, loop header or match subject, an unparenthesized outermost `{` starts the body or arms. Parenthesize a record literal there. Inside delimited expressions use normal literal syntax. A qualified path followed by braces in a value position names a record.
3. A product projection uses an unsuffixed decimal index. The contextual word `from` introduces a return origin only after a result type. Resolve a generic type followed by a bracketed type list in a type position, record literal or qualified variant constructor as a specialization. Thus `Option[i32].Some(1)` uses the type `Option[i32]`. A scalar type called with a value is a conversion. A function followed by brackets immediately before a call takes type arguments. For a value, brackets index or slice. There are no callable array elements in this draft.
4. Read `return` according to the enclosing result in [2](02-source.md). `try` as a statement requires a final call. A range admits one loop binding. Two loop bindings require a sequence. Bare blocks occur only where explicitly produced. No trailing commas. Separate statements on one line with `;`. For example, `let x = 2; p.* = x` has two statements. A complete block statement also requires separation from its successor.
5. Enforce lexical longest match. Separate adjacent operators with whitespace if they would merge, including nested reference types `& &T`. A single `&` begins a borrow in operand position and denotes eager AND after an operand. Tokenize `.*` as one postfix operator. In `p.*.x` the field belongs to the dereferenced record. The contextual layout words select declarations only where a layout or bit field can begin. [C](C-layout.md) restricts the backing type and ranges.

This grammar omits legacy directives, raw memory declarations, open extensions and manifest syntax. Consult [E](E-bootstrap.md) for historical input.

---

[Diagnostics, conformance and evolution](22-conformance.md) ← · [Contents](README.md) · → [Words and precedence](B-words.md)
