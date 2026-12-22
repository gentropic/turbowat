# TurboWAT E03 · Design notes

22 December 2026 · Expression compilation on small hosts

## What runs where

The seed front.c still compiles expr.tw. That module reads an expression on demand, resolves already bound locals and writes standard Wasm instructions. It uses no imports. The caller supplies the module envelope, local declarations and final end opcode. The editor uses a fresh three-argument function. The native round trip creates run(a), initializing the other locals from the test vector. Neither wrapper parses the expression.

The same parser runs under V8 and as generated native code. The native backend reads Wasm directly. Its raw test images contain no Wasm interpreter. The development harness still uses a C compiler, Python, Node and Unicorn. The 8086 paths run in Unicorn's 16-bit x86 mode. This checks arithmetic, stack and segmented memory behavior. It cannot certify instruction availability or timings on original silicon.

## Parser contract

Call run(n) with the UTF-8 input length in bytes. Memory is two fixed 64 KiB pages. Fields are little-endian i32 values. The caller initializes the first four words and binding slots before each call.

| Address | Role |
|---|---|
| 0 | Input address |
| 4 | Output address |
| 8 | Output capacity in bytes |
| 12 | Number of bindings, 0 through 24 |
| 16 | First positive error code or zero |
| 20 | Absolute next output byte |
| 24 | Output limit while running, input cursor relative to start on return |
| 28 | Absolute high-water address just beyond the operator stack, subtract 800 for bytes used |
| 32–799 | 24 binding slots, one byte of length followed by up to 31 ASCII name bytes in each 32-byte slot |
| 800–861 | 31 pending operators, two bytes each |
| 862–863 | Alignment padding |
| 864–131071 | Caller-owned, disjoint source and sink, either order |

Both addresses must be at least 864 and all ranges must fit. Keep empty ranges outside the other range. The caller binds unique legal identifiers in local-index order. E03 resolves by length and exact spelling, first match wins. It does not validate declarations. State is per instance and calls on one instance must be serialized.

Success returns the byte count. On failure discard all bytes, including a partially written LEB. A sticky flag prevents subsequent emission. Error offsets are zero-based byte cursors. For a bad name or literal this points just past the scanned part, for a missing operand at EOF it equals n, and for output exhaustion it can be the later token that triggered reduction.

| Return | Meaning |
|---:|---|
| -1 | Expected operand |
| -2 | Unexpected continuation or mismatched parenthesis |
| -3 | Unknown or oversized name |
| -4 | Malformed or out-of-range integer |
| -5 | Operator stack exhausted |
| -6 | Output exhausted |
| -7 | Chained comparison |
| -8 | Invalid memory layout or binding count |

## Why an explicit stack

Each pending operator has a byte of opcode and a byte of precedence. An opening parenthesis has rank zero. Prefixes accumulate until a value is available. On a binary operator, emit prior operators of equal or higher rank up to the nearest parenthesis. Two comparisons at equal rank are an error. A closing parenthesis flushes to its opener. EOF flushes the rest. Each operator is pushed and popped once. No recursive calls, source-sized token list, tree or intermediate instruction list are required.

The parser reads from a resident slice. It peeks ahead and revisits a just-scanned identifier to compare its spelling. The 512-byte and 64 KiB boundaries in the broader suite do not establish a refillable stream implementation. A future stream reader needs to retain up to 31 name bytes and preserve comment and lookahead state across refills. E03 itself exercises noncontiguous 64 KiB physical page mappings and bounds checks on the final byte.

The C reference uses recursive precedence climbing. Its nesting budget includes recursive right operands. The E03 limit counts pending operators, including parentheses and prefixes. Near the resource ceiling, these are different budgets. Compare bytes for expressions accepted by both. The 24-binding test exceeds the three-argument reference fixture and uses independent evaluation.

## Language and machine changes

The E03 seed and expr.tw implement decimal 0 through 2147483647, hex 0x with one to eight digits, parentheses, ASCII names, whitespace and double-slash comments. The decimal token limit is 31 bytes. Prefix - ! ~ bind most tightly. Binary groups in descending order are multiplication, addition/subtraction, signed right shift, bitwise AND, XOR, OR, then six comparisons. This corrects the old seed's comparison precedence. Earlier code mixing unparenthesized comparisons and masks may change meaning. The historical lexer test explicitly selects --e02-tokens. The normal seed scanner recognizes hex literals and >>.

The 8086 multiply keeps the full low-word product and adds the low halves of both cross products to its upper word. Higher terms vanish modulo 2^32. Arithmetic shift uses a masked count and a SAR/RCR pair. Logical negation yields i32.eqz. The backend keeps one byte of lookahead to distinguish that instruction from the existing fused loop exit. Complement emits constant -1 then xor. The parser emits xor but does not itself require xor to run.

Division, remainder, other shifts, short-circuit operations, calls, loads, declarations and statement syntax are outside expr.tw. The seed additionally supports the earlier function, memory and statement subset. HOST.md preserves the E02.5 platform binding decisions.

## Bootstrap ledger

| Measurement | Result |
|---|---:|
| Source | 6,896 B |
| Standard Wasm | 2,158 B |
| Raw Linux x86-64 code | 6,980 B |
| Raw baseline 8086 code | 10,980 B |
| Raw compact 8086 code | 10,788 B |
| Reserved guest memory | 131,072 B |
| Fixed layout within guest memory before input and output | 864 B |
| Measured 8086 stack below entry SP on four probes | 152 B |
| Static Wasm instruction occurrences | 1,063 |
| Distinct instructions in parser module | 28 |

The raw images exclude loaders, the caller, reserved memory and native stack. The 864-byte layout includes the entire symbol table and two padding bytes. The stack measurement is the deepest observed write, not a proven maximum. See opcodes.txt for the exact instruction inventory, produced with WABT 1.0.37. A bootstrap interpreter must also implement the relevant module sections, memory initialization and call semantics.

The 1,501-term sum used one two-byte pending operator and produced 4,502 bytes. The 31 nested parentheses used 62 bytes and produced two bytes. Compact mode saved 192 bytes. Future size work should measure frame setup and memory costs before adding more local peepholes.

## E04 and the recovery manual

E04 should let a statement parser take over at expression boundaries without losing lookahead. Add declarations, assignments and structured control, then measure a small compiled function against the seed. Keep the independent expression harness. Track compiler code size separately from target image size and reserved RAM.

For the manual, keep distinct recovery paths from C, from a small interpreter and from a documented FPGA computer. Each path needs an inventory of external tools, hand-entered bytes and trusted inputs. Front-panel loading remains optional. Today's measurements describe the parser only. They do not establish self-hosting or a minimum complete machine.
