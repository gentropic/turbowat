# TurboWAT

**Language and compiler suite · Design draft 0.7 · 22 December 2026**

Geoscientific Chaos Union · Proposed independent project · Review draft for Arthur Endlein Correia

**The portability test.** Compile the same source on a small host and a workstation. Compare the Wasm files byte for byte. Feed either file to the same target backend on either host. Compare the native images byte for byte. Repeat with the compiler's own source.

This document defines a proposed bootstrap language, a portable module profile, a compilation contract and tests for those claims. “Must” denotes a requirement on a future conforming implementation. Experiments E01 through E07 run on deliberately smaller subsets. Results are recorded in §8. No platform has qualified yet.

**Revision 0.7.** The first backend component written in TurboWAT decodes the import-free frontend profile. See §8.9 and DESIGN.md for the report and experimental bounds.

**Revision 0.6.** E06 extends the 8086 code generator and DOS packaging. See §8.8 and E06-DESIGN.md. The frontend source, grammar and portable binary are unchanged.

**Revision 0.5.** E05 emits complete modules and reproduces the frontend from source. See §8.7 and E05-DESIGN.md. The fixed point covers the implemented subset. Neither the general Tool interface nor the native backend has reached that gate.

**Revision 0.4.** The E04 compiler emits complete function records. See §8.6 and E04-DESIGN.md for the actual grammar, instance layout and measurements.

**Revision 0.3.** E03 adds the first TurboWAT-written expression compiler and its bootstrap inventory. See §8.5 and E03-DESIGN.md for the implemented subset and memory contract.

**Revision 0.2.** This revision records mutable let and immutable const, the Wasm32 address model, actual E02 scanner measurements and the first application host contract. It supersedes draft 0.1 for planning. The E01 archive remains a historical snapshot. Native annotations and general C linkage remain proposals.

## 1. Charter

TurboWAT names both language and suite. Source uses **.tw**. Standard WebAssembly Text Format keeps **.wat**. Binary WebAssembly is the exchange format. DOS may use **.was** for the same bytes. Never infer binary validity from a suffix.

The language gives ordinary names and expressions to operations a human could write in WebAssembly. A geoscientist should be able to read a kernel without knowing stack notation. A maintainer should be able to rebuild a backend with the specification, test vectors and a target manual.

TurboWAT owns its source tree, tests, formats and releases. Once bootstrapped it must build without Auditable, AIR, LLVM, a JavaScript engine, a registry, a network or a model. Auditable may embed it via the same byte streams as any host. Retain a readable seed and rebuild instructions. Prefer a C99 seed and a small C runtime. A browser edition can run the resulting compiler Wasm.

| Tool | Reads | Writes | Knows |
|---|---|---|---|
| TURBOWAT | UTF-8 source stream | Standard Wasm | Language and portable profile |
| TWGEN | Wasm binary stream | Object or executable | Wasm semantics, ISA, ABI, image and host services |

Each backend can be a separate executable. Neither stage may inspect the other's private state. Backends accept conforming modules from other producers. Publish narrower profiles and resource limits under distinct names.

## 2. Meaning of single pass

Each tool reads its **primary input in increasing byte order once**. It must work on a pipe. Bounded token lookahead is allowed. No rewinding, second parse, retained syntax tree, whole-function instruction list, AIR graph or whole-program optimizer in the baseline.

Permitted state includes signatures, symbols, indices, control stacks, virtual operands, output positions, pending branches and relocation records. Constant folding and delayed emission are allowed when they preserve exact target semantics, trap order and effects. Materialize pending values before conflicting writes and at control joins.

**Patching is output work.** A seekable temporary image may receive fixed-size replacements. For append-only output, spool sections or an image to scratch storage, patch there and stream the result to the destination. Copying encoded output is allowed. Saving the input to parse again violates the contract.

For fixed symbols, operand depth, nesting and live fixups, resident memory must be independent of the number of statements. Many distinct identifiers, signatures or unresolved calls are separate stress cases. Publish a limit or spill policy for each. Single pass alone guarantees no constant bound.

### 2.1 Embedding and failure

Supply input read, append, patch by absolute byte offset, scratch creation, diagnostic write, commit and abort. Adapters may use caller-owned buffers, files or block devices. Use at least 32-bit logical offsets even on a 16-bit host. Check additions before conversion to host offsets.

Success commits one complete product. On error, invalidate temporary output and preserve a previous good product. Where atomic rename is unavailable, use separate files and a completion marker. Discard interrupted products on restart. Never execute partially validated images.

Proposed release commands follow. E01 has its own invocation.

```sh
turbowat sum.tw -o sum.wasm --profile boot1
twgen sum.wasm --target x64-linux-sysv --emit object -o sum.o
twgen cmd.wasm --target i86-dos --emit exe -o cmd.exe
```

Exit codes are 0 success, 1 source or module error, 2 unsupported feature, 3 resource limit, 4 I/O failure and 5 internal failure. Diagnostics carry a stable code, phase and input byte offset. Source errors add one-based line and byte column. Report actual and permitted sizes on limit errors. Keep paths and diagnostic text out of the product.

## 3. BOOT1 language

The proposed self-hosting subset has one value type, i32. Section 9 describes scientific extensions. The grammar uses braces for repetition, brackets for optional elements and quoted text for tokens.

```text
unit       = { import } { forward } { definition } EOF
import     = "import" string string "fn" signature
forward    = "declare" "fn" signature
definition = [ "export" ] "fn" signature "{" { binding } { statement } [ result ] "}"
signature  = name "(" [ parameter { "," parameter } ] ")" [ "->" "i32" ]
parameter  = name ":" "i32"
binding    = ( "let" | "const" ) name [ ":" "i32" ] "=" expr
statement  = name "=" expr | call | "while" expr block | "if" expr block [ "else" block ]
block      = "{" { statement } "}"
result     = "return" expr
call       = name "(" [ expr { "," expr } ] ")"
expr       = prefix { operator prefix }
prefix     = ( "-" | "!" | "~" ) prefix | literal | name | call | "(" expr ")"
```

- Source is UTF-8 without a leading BOM. Syntax and identifiers are ASCII. Names match `[A-Za-z_][A-Za-z_0-9]*`, case-sensitive. Keywords and intrinsic names are reserved. Space, tab, LF and CR separate tokens. Treat CRLF as one line break. Double slash begins a comment through line end or EOF. Comments may contain UTF-8.
- Import strings contain one or more printable ASCII bytes other than double quote and backslash, within double quotes, without escapes. They identify the module and field. The signature gives a local name. Reject duplicate import pairs.
- Decimal literals denote 0 through 2147483647. Hexadecimal `0x` followed by one to eight hex digits denotes a bit pattern. Write the most negative integer as `0x80000000`. Reject a letter or underscore immediately after a literal. Use longest-match tokenization.
- No statement terminators. A binary operator continues the preceding expression across whitespace. A name followed by an opening parenthesis starts a call. A statement call must be void. Only value calls may occur in expressions.
- Assign function indices to imports then declarations then previously unseen definitions in encounter order. A forward declaration reserves a final index. Require exactly one matching definition with identical argument types and result. Parameter names may differ. A definition installs its signature before its body. Direct recursion needs no forward.
- **Define declared functions first and in declaration order.** This makes body order and function indices agree even for mutual recursion. Export on the definition. No overloading or implicit forward references.
- Parameters and locals share one function-wide namespace. Parameters and let bindings are mutable. A const binding is initialized exactly once and cannot be reassigned. Its initializer may run at runtime. An immutable binding to an address does not freeze the memory it designates. No shadowing, duplicate names or use before initialization. Bindings occur at the start, in order. A name becomes visible after its initializer. Bare names denote locals. Calls resolve in the function namespace.
- A typed function ends with exactly one return. A void function falls through without one. Blocks have no value. No early return, break or continue in BOOT1. Any nonzero condition is true. Assignment yields no value. Check arity statically. Evaluate operands and arguments left to right, once each.

### 3.1 Values and operators

Groups below run from tightest to loosest. Prefix operators associate right. Binary groups associate left. Chained comparisons require parentheses.

| Operators | Meaning |
|---|---|
| `- ! ~` prefix | Zero minus operand, eqz, complement |
| `* / %` | Multiply, signed division toward zero, signed remainder |
| `+ -` | Wrapping addition and subtraction |
| `<< >> >>>` | Left, arithmetic right, logical right |
| `&` then `^` then `|` | Bitwise AND, XOR, OR with decreasing precedence |
| `== != < <= > >=` | Bit equality and signed ordering |
| `&&` then `||` | Short-circuit logical operators |

Ordinary integer results wrap modulo 2^32. Shift counts use the low five bits. Predicates and logical operations return zero or one. Division and remainder by zero trap. Signed minimum divided by minus one traps, while its remainder is zero. Intrinsics `lt_u(a,b)`, `div_u(a,b)` and `rem_u(a,b)` supply unsigned operations. Host signed overflow, shifts and promotion rules must never select a source result.

### 3.2 Explicit memory

The portable address model is Wasm32. Guest addresses are always 32 bits. Future usize and isize types follow the guest, regardless of host register width. A native pointer is never presumed to fit. A build selects a fixed page count P from 0 to 65535. Default to zero for leaf kernels and one for commands. P=0 omits memory and forbids memory intrinsics. Otherwise define one unshared Wasm32 memory with minimum and maximum P, exported as `memory`. Reject an export-name collision. Initial bytes are zero. Addresses are unsigned i32 byte offsets including zero. There is no hidden allocator, guard region or language stack inside that memory.

| Intrinsic | Result |
|---|---|
| `load8(p)`, `load32(p)` | Zero-extended byte or little-endian word |
| `store8(p,v)`, `store32(p,v)` | Write low byte or whole word, void |
| `pages()` | Current page count |

Allow unaligned access. Check the whole range before modifying memory, even across physical pages. Compute bounds using a wider sum or equivalent subtraction check. Explicit source-level address arithmetic still wraps. A 16-bit implementation may use pairs of words. Never truncate pointers to fit a host. Wasm memory bounds do not protect individual allocations. The bootstrap compiler uses offsets into explicit arenas.

### 3.3 Reference program

```text
export fn run(n: i32) -> i32 {
    let i = 0
    let total = 0
    while i < n {
        total = total + i + i + 1
        i = i + 1
    }
    return total
}
```

Expect zero for negative n, 121 for 11, 65536 for 256 and zero for 65536 because of wrapping. E01 executes the smaller cases. Each expression emits its operands followed by an operation. Assignment consumes the result.

## 4. Portable binary contract

The exchange boundary is a [WebAssembly Core 1.0 binary](https://www.w3.org/TR/wasm-core-1/). BOOT1 is a subset. Validate before publishing any native result. A general Wasm module can be well-formed yet outside this profile.

- Permit type, function import, function, memory, export and code sections only, in standard order. Skip well-formed custom sections after checking their framing and names. Indices must be in range. Reject duplicate export names, unknown standard sections and unsupported types. No start section. The host calls a named export.
- Function signatures take zero or more i32 and return zero or one i32. No tables, globals, data segments, indirect calls, multi-value, reference types, shared memory, exceptions, SIMD or memory growth. These limits keep the first compiler small. Third-party applications may need a larger profile.
- Accept i32.const, local.get/set, call, drop, nop, i32.eqz, i32 comparisons, and the i32 arithmetic, bit and shift operations of §3.1. Memory instructions are i32.load8_u, i32.load, i32.store8, i32.store and memory.size on memory zero. Check static offsets without 32-bit wrap and validate alignment hints. Support block and loop without results, if with void or i32 result, else, end, and br/br_if to explicit void labels. The outer function ends with end. No explicit return opcode required by this profile. Validate unreachable stack states after unconditional branches.
- Decode legal signed and unsigned LEB forms within the Wasm width limit. Check unused high bits, length arithmetic, function body bounds, section counts, UTF-8 and final EOF. Never allocate from a declared size without a resource check. An adapter with a narrower grammar must advertise that restriction.

### 4.1 Deterministic producer convention

Write magic and version 1. Intern signatures by first use including imports. Order imports, function indices and bodies by §3. Memory, if present, is first in the export vector, then exported functions in definition order. Omit empty sections and all custom sections by default. Emit no host paths, clocks or hash iteration order.

For the **canonical draft writer**, use five-byte zero-extended unsigned LEB slots for every section payload length, body length and local count within a local group. Use shortest legal LEB elsewhere, including vector lengths. Emit one i32 local group even at count zero. This permits patching at fixed offsets. Consumers must accept other legal encodings within the profile. E01 uses minimal lengths for its fixed header and patches the variable lengths only, so its bytes are experimental.

Use separate scratch streams for section entries whose counts are unknown. At EOF prepend vector counts, compute payload lengths, and concatenate in order. Alternatively reserve headers when counts are already fixed. Each function begins with a body length slot and a single local group. Emit initializers directly, patch the local count when bindings end and the length at function end. No second instruction traversal.

### 4.2 Lowering rules for reproducible seed builds

Use a precedence parser. Emit constants as signed i32 bit patterns, names as local.get and bindings and assignments as expression then local.set. Arguments precede a call. Translate arithmetic directly. Lower unary minus as zero then operand then sub, complement as operand then minus one then xor, and logical negation as eqz. Convert a value to boolean with two eqz operations.

- While becomes `block void / loop void / condition / i32.eqz / br_if 1 / body / br 0 / end / end`.
- Statement if becomes condition, void if, true body, optional else and false body, end.
- Logical AND becomes left, i32-result if, normalized right, else, zero, end. OR becomes left, i32-result if, one, else, normalized right, end.
- A final return leaves the value on the stack preceding function end. Explicit memory intrinsics use offset zero and alignment exponent zero. Never constant-fold in the baseline frontend.

Tie byte identity to a pinned writer revision and options. Two independent conforming implementations may choose different legal instruction sequences outside this baseline. Record intentional writer changes in fixture history.

## 5. Single-pass native generator

Combine validation and emission. Track the current signature, local slots, abstract operands and a structured control stack. Each control frame records entry stack height, result kind, loop head, incoming fixups and reachability. At an else, restore the input shape. At a join, both reachable paths agree on canonical locations. An implementation may spill to its own machine stack, separate from guest linear memory.

Validate stack types before emitting each operator. Preserve local.get snapshot semantics. For example, a delayed read of x must materialize before a following local.set to x. Do not defer a possibly trapping load across a call. Reject a malformed late section even if all code is already emitted.

Use fixed-size call and jump slots. On 8086 invert a short condition over a near jump when the destination is unknown. For other targets use a maximum-size transfer or planned veneers. Patch calls by function index and branches by label. Keep unresolved chains in output slots or scratch when necessary. A range failure must never silently wrap. Maintain a separate cap for executable size, relocations and scratch storage. No instruction relaxation requiring a second pass.

### 5.1 Targets and ABI

| Target | Initial boundary | Principal test |
|---|---|---|
| x86-64 Linux | SysV AMD64 callable code then ELF | Differential tests on a desktop |
| 8086 DOS | Near integer kernel then MZ with far procedures | Word carries, 64 KiB crossings, legal 8086 encodings |
| RV32I / ILP32 | Freestanding, software helper routines for missing ops | No accidental M extension |
| ARMv6-M | Thumb, AAPCS32, bare-metal board adapter | RP2040 build, bounded stack and flash execution |
| ARMv8-M / RV32 | Separate Pico 2 board builds | Cross-rebuild between core architectures |
| Later | i386, AArch64, RV64, Z80, other hosts | Separate qualification per ABI |

An ISA name is insufficient. Every target manifest fixes word size, endian order, CPU features, calling convention, object format, system bindings, allocator and limits. Bare-metal builds require a board map and startup contract. Object output may use a documented external linker during bring-up. Claiming independent executable production requires an in-suite image writer or a source-bootstrapped linker.

On 8086 an i32 occupies low and high words. Use ADD/ADC and SUB/SBB. Signed compares must account for overflow. Guest address bits 31…16 can select a page descriptor and 15…0 a byte offset. Segment selection alone cannot handle a word at offset 65535. Validate the entire range before split loads or stores. Preserve DS and other registers as required by the selected ABI. Reject missing memory at instantiation. Banked storage must implement the same observable bytes.

On targets without hardware division, implement integer helpers including precise traps. Before publishing a native executable for external modules, enforce operand, call and memory bounds including recursion. Imports are explicit capabilities. Validation alone does not sandbox the host runtime.

## 6. Host services and WASI

Keep the language independent of OS calls. Select one import contract per build. These contracts describe guest modules. A host running TURBOWAT or TWGEN must also provide that tool's own I/O.

**Leaf.** No imports. Use exported calls and optional exported memory. This is the preferred scientific kernel boundary.

**Tool.** Minimal synchronous stream interface sufficient for a seed compiler. Imports come from module `tw1`. All arguments and results are i32. The entry is an exported `run() -> i32` returning the tool status. Preopen handles 0 input, 1 temporary output and 2 diagnostics. The launcher binds files by role rather than guest pathname. Additional scratch handles are private. The host commits output only after zero status and successful final flush.

| Field | Function and result |
|---|---|
| read | (handle, address, length) → bytes read, zero at EOF |
| write | (handle, address, length) → bytes accepted |
| seek | (handle, absoluteOffset) → zero on success |
| scratch | () → new handle ≥3 opened for reading and writing |
| close | (handle) → zero, releasing a scratch handle |

All errors are negative. Reserve −1 I/O, −2 invalid handle, −3 unsupported operation, −4 resource limit. Bound each request and offset to 0…2147483647. Guest address ranges must be checked against memory before host access. Loop on short transfers. Zero progress writing a nonempty request is an error. Only output and scratch can seek. No filename, time, entropy, network or ambient path access. Adapters must reclaim scratch on error. One-page compiler builds may split the guest memory into arenas for interned names, tables, parser state and I/O. That budget excludes guest code and the runtime.

**WASI command.** Target [WASI Preview 1](https://github.com/WebAssembly/WASI/tree/main/legacy/preview1) for CLI interoperability. Use module `wasi_snapshot_preview1`, exported memory and `_start() -> ()`. Initially admit only args_sizes_get, args_get, fd_read, fd_write, fd_close and proc_exit with their published signatures and errno semantics. Use preopened handles as agreed with the launcher. No promise that general WASI SDK binaries fit BOOT1. Additional imports must be declared and supported or rejected at link time.

**The seek problem.** Preview 1 fd_seek takes an i64 offset. BOOT1 cannot express that signature. The first stream-based self-host is intended to use the Tool interface. E05 uses a resident input and output slice. For a pure Preview 1 build, add a separately tested adapter with i64 support or use a later scalar profile. Never replace the standard fd_seek signature with an i32 lookalike. A command on a pipe can still use scratch behind the host boundary. WASIX processes, threads and sockets are deferred. None is a bootstrap dependency.

### 6.1 Application host experiment (E02.5)

Applications may opt into a named host contract. E02.5 defines **platform**, separate from Tool and WASI. The launcher instantiates two zeroed memory pages, then invokes run(0). Treat its low result byte as a process exit status. The harness uses 2 for guest memory traps. Insufficient information for debugging a trap is a known limitation of this simple convention.

```text
import "platform" "write" fn write(p: i32, n: i32) -> i32
import "platform" "visit" fn visit(value: i32) -> i32

export fn on_visit(mark: i32) -> i32 {
    store8(65536, mark)
    return write(65536, 1)
}

export fn run(seed: i32) -> i32 {
    return visit(33 + seed) - 1
}
```

- **write** receives an unsigned guest offset and a byte count from 1 through 255. Validate offset ≤ 131072 − count and all bytes in ASCII 32…126 before output. Borrow only for this call. Return count on success or −1 on failure. The consumer may have observed partial output on an I/O error.
- **visit** requires a matching export on_visit(i32) → i32. Invoke it exactly once, synchronously, on the same instance. Preserve arguments and result bits. Re-entry must work even when the callback calls another host service. The prototype assumes bounded callback depth, a single execution thread and no concurrent mutation.
- Resolve each binding by module, field and signature. A local alias or declaration order cannot affect resolution. Reject missing, duplicated or unrecognized bindings before publishing an image. Never infer a raw native address from an i32 argument.
- The standard Wasm import and export sections carry all portable names and signatures. Target adapters provide calling conventions. No private metadata is required for this profile. An implementation may synthesize veneers or link them externally. A final self-hosted target must account for those dependencies.

### 6.2 Native interface design direction

A future Native profile should describe the ABI, foreign symbol, widths, signedness, layout, ownership, lifetimes, error and callback policy separately from the portable function signature. A declaration is meaningful only with a target manifest. File paths, DLL names, BIOS numbers and hardware ports belong to platform packages. A compiler must diagnose incompatible targets.

Distinguish guest linear offsets, opaque native pointers and typed handles. A 64-bit host can keep an opaque resource behind a checked handle table. Never truncate a system handle just because the guest uses Wasm32. For buffers document direction, extent, encoding, alignment and duration. If an API retains a pointer, demand explicit ownership or a stable native copy. Returning an address into a temporary conversion buffer is invalid.

Callbacks require ABI-specific entry code, stable instance identity, a lifetime policy and re-entry tests. A true Win32 window profile must demonstrate creation-time callbacks and pointer-sized parameters in addition to an ordinary DLL call. A DOS register binding must define segment translation, preserved registers, carry handling and partial transfers. E02.5 implements one hard-coded adapter per platform. General @abi, @interrupt and @callback declarations are deferred until more than one real binding exercises each abstraction.

## 7. Bootstrap and independence

A host runs a compiler. A target receives generated code. A board and an OS are separate from an ISA. Supporting a target never automatically qualifies that machine as a host.

1. **Seed.** Build readable stage-zero TURBOWAT and TWGEN tools. Freeze their inputs, language subset and test vectors. A cross-built executable alone is insufficient as a seed archive.
2. **Self-source.** Implement both tools in BOOT1, split into independent compilation units if needed. The first build may concatenate ordered source fragments with one LF between them. No macros or graph resolver. Use explicit byte arenas, two-word arithmetic where required and bounded recursion. Build the frontend source F and backend source B to F1.wasm and B1.wasm using the seed.
3. **Fixed point.** Run F1 on F and B to get F2 and B2, then run F2 on the same inputs to get F3 and B3. Require byte identity F2=F3 and B2=B3. Run the corpus with both generations. Equality alone does not establish correctness.
4. **Native closure.** Use B2 to translate F2 and B2 to native executables for host H, including its Tool runtime and image writer. On H rebuild both Wasm files from source and both native images. Compare bytes with the previous generation. Record any remaining external assembler, linker, runtime blob or host tool as a dependency.
5. **Cross-host closure.** On hosts A and B rebuild identical Wasm and generate the same target T. Compare target bytes with identical flags. A stronger test has A build B's tools, B build A's and A reproduce the originals. Compare only images for the same target, ABI and options.

Reproducibility fixtures specify literal source bytes, writer revision, target manifest and ordered inputs. Zero padding, fixed alignment, stable symbol order and absent timestamps are mandatory. Never serialize host structs. Compare bytes directly. Digests are convenient indices.

### 7.1 Resource accounting

Publish peak resident compiler code, initialized data, zero-fill, stack, heap, file cache, scratch, firmware, user workspace and output sizes separately. Record run time and input bytes on real hardware or a named emulator. A bare-metal machine executing code in flash differs from a DOS COM file sharing one memory space with its data. Count resident code accordingly.

| Qualification | Proposed acceptance criterion |
|---|---|
| Desktop reference | Differential tests including independent Wasm producer, diagnostics and fixed point |
| Small resident | Desktop implementation with bounded allocator, explicit stack instrumentation and disk-backed sections |
| Pico | Compiler plus actual board services fit the device, no development PC during rebuild |
| XT | Build both stages on a 256 KiB DOS host with disk, with 640 KiB as the first bring-up tier |
| Z80 challenge | 64 KiB physical RAM, CP/M, block storage, no coprocessor or remote compilation |

These are goals. The Z80 target requires a native backend and runtime. A Wasm page is 65,536 bytes, leaving no room in a flat 64 KiB machine for code, stack or OS. A conforming one-page guest therefore needs banking or backing storage, or a proven equivalent representation. A special smaller-address dialect must be labeled separately. No byte-for-byte claim can depend on silently narrowing address arithmetic.

On an RP2040, one illustrative envelope reserves 72 KiB for the monitor, stacks, USB, video and storage, leaving 192 KiB for three Wasm pages **only if** every other allocation fits the reserve or resides in flash. Prefer a one-page compiler first. Measure scanout and keyboard service during a build and test interruption while publishing firmware. A machine that can only build from a remote PC is a target.

## 8. Acceptance suite

A release manifest must specify exactly which language, module, environment and native profiles passed. Unsupported valid features get a feature diagnostic. Invalid modules get a validation diagnostic when the relevant profile is implemented. No short test suite confers full Wasm conformance.

| Gate | Required evidence |
|---|---|
| Source | Positive and negative grammar corpus, line and byte offsets, arity and declaration order |
| Writer | Pinned binary fixtures, length transitions at 127/128 and 16383/16384, independent engine validation |
| Decoder | Independent producer, truncated input at every byte, illegal LEB high bits, wrong stack types, section lengths, unknown locals, broken joins |
| Semantics | Wrap, signed and unsigned compare, shift masking, division traps, short-circuit side effects, recursion and local snapshots |
| Memory | Last legal byte, cross-page unaligned load/store, address overflow and unchanged memory after trapped store |
| Targets | Compare exports, memory, trap class and effect sequence against a reference Wasm engine on identical inputs |
| Space | Independently vary length, unique names, locals, depth, pending calls and patch count. Record high-water marks and the first controlled failure |
| Recovery | Short reads and writes, full scratch volume, aborted publish, restart, intact previous build |
| Independence | Fixed point, native rebuild, cross-host byte comparison, documented seed recovery |

### 8.1 Experiment E01 — completed 22 December 2026

Can a fused parser/emitter and a fused decoder/generator exchange one standard binary, with storage independent of straight-line function length? The companion archive contains two small C99 tools, one shared header, a source example, a differential harness and recorded results. See README.md for its exact grammar.

| Case | Source bytes | Wasm | x86-64 | 8086 |
|---|---:|---:|---:|---:|
| Sum of odds | 211 | 95 | 143 | 231 |
| 1,000 increments | 6,041 | 7,051 | 18,020 | 32,028 |
| 200,000 increments | 1,200,041 | 1,400,051 | 3,600,020 | code limit |

For nine small programs, 662 input/program cases agreed across Python reference calculations, V8 WebAssembly, native System V AMD64 execution and emulated x86 in 16-bit mode. Two identical runs produced matching bytes per fixture. Five source rejection cases and five malformed binary cases per backend passed. The scaling fixtures check validity and emission. Compact 8086 outputs that fit also run against twelve boundary inputs each.

During straight-line scaling the frontend reported one symbol and depth three. The backend reported two live operands and no loops. The implementation uses fixed arrays and bounded recursion. These counters measure algorithm state. They exclude standard library buffering, file storage, runtime and the test driver. No peak RAM measurement for a device is available.

The 8086 result is callable code. No DOS executable, physical XT test, complete validator, general optimizer, standalone runtime or self-hosted compiler has been demonstrated. E01's single header shape, fixed small grammar and trusted test driver are explicitly provisional. Production release rules take precedence.

### 8.2 E01b — does a small local change move the segment limit?

Yes. Mode 86c recognizes only `local.get k / i32.const 1 / i32.add / local.set k`. Delay up to three operations, verify the destination and emit ADD on the low word followed by ADC on the high word. A mismatch emits the pending prefix in order. No input rewind or IR is needed.

| Fixture | Baseline 8086 | Compact 8086 |
|---|---:|---:|
| Sum of odds | 231 B | 207 B |
| 1,000 increments | 32,028 B | 8,028 B |
| 2,048 increments | rejected | 16,412 B |

The repeated increment falls from 32 bytes to 8. The complete sum-of-odds function shrinks by about 10%. Use the latter as a warning against extrapolating from an ideal pattern. The 662 tests above include both modes on the same inputs, with carry, wrap and incorrect-destination cases. This measures space, not speed.

### 8.3 E02 — scanner completed

The 2,724-byte lexer.tw compiled to 737 bytes of Wasm and scanned its own source into 581 tokens. The C scanner agreed on every class, start and length. The 8086 compact image used 3,265 bytes and the measured stack low point was 96 bytes below entry SP on that input. The memory layout reserved 128 KiB separately. A WABT-produced fixture tested an independent producer. All 168 test cases, including cross-page stores and full-memory comparisons, passed again after E02.5.

### 8.4 E02.5 — first host boundary completed

One 374-byte module produced a browser application, a Linux ELF, a 1,632-byte DOS MZ and a 2,048-byte i386 Windows PE32. The greeting begins at offset 65532. Four bytes precede a page boundary and thirteen follow it. run calls visit, which re-enters on_visit, which calls write. The payload and punctuation come from guest memory.

Twelve programs ran on four execution paths using V8, native Linux and two emulated x86 environments. Two injected host failures and sixteen binding rejection checks passed. Browser integration and redirected DOSBox output were checked separately. The PE file ran against simulated MessageBoxW and ExitProcess imports. Verification under a Windows loader is outstanding. Fixed-base PE32, GNU assembler and linker dependencies, externally supplied adapters and no general native structure marshaller are explicit limitations.

### 8.5 E03 — expression compilation completed

The 6,896-byte expr.tw compiles to 2,158 bytes of standard Wasm. The C seed still builds the parser. The parser emits raw expression instructions into caller-owned memory. A separate wrapper defines the function and module. It resolves existing i32 locals and handles decimal and hexadecimal literals, parentheses, all three prefix operators, multiplication, addition, subtraction, signed right shift, bitwise AND, XOR and OR, and six comparisons in §3.1 precedence order. Its explicit bounded stack holds 31 pending operators. The E03 seed corrects the earlier comparison precedence. No statement parser or complete module writer has been ported to TurboWAT yet.

All 264 fixtures matched in return value and complete memory across V8, native Linux x86-64 and both emulated 8086 modes. Of these, 27 checked errors, 236 matched seed expression bytes and one used a separate 24-local fixture. All 237 valid outputs were evaluated in fresh Wasm modules and recompiled and run as compact 8086 code. See results.txt for evidence and DESIGN.md for offset semantics and limits.

The raw compact 8086 parser occupied 10,788 bytes. In four probes, including 31 nested parentheses and a 1,501-term flat sum, the measured native stack reached 152 bytes below entry SP. The harness reserves two guest pages. Its 864-byte header, names and operator area are separate from source and output. Crossing a guest page has been tested. Pipe refills and compilation on physical hardware remain untested.

### 8.6 E04 — function body compilation completed

The TurboWAT-written compiler consumes one braced body with an implicit mutable i32 parameter n. It handles leading initialized let and const declarations, optional i32 annotations, assignment, if/else, while and one final outer return. One token of deferred branch closure permits nested else handling without rewinding. The local count and body length use fixed five-byte output patches. Function signatures, calls in input programs and module sections remain outside this compiler.

All 63 successful records matched the C seed byte for byte. Another 57 cases exercised diagnostics and limits. Each compiler case agreed across V8, native x86-64 and two emulated 8086 paths including all guest memory. The 63 generated functions ran on five inputs each in both V8 and compact 8086 mode. The host supplied their module envelope.

The parser grew to 4,035 Wasm bytes and 20,063 compact 8086 bytes. The opcode set remained the same 28 instructions as E03. Fixed workspace rose to 928 bytes before source and output, within two reserved 64 KiB pages. The deepest observed native stack write was 280 bytes below entry SP. The input is still a resident slice. No physical machine or self-hosting qualification is implied.

### 8.7 E05 — complete modules and frontend fixed point

The 20,666-byte module.tw frontend emits standard Wasm directly, including signatures interned in encounter order, earlier-function calls, up to eight parameters, memory operations and one final exported run(i32) returning i32. The other export is memory. The caller supplies buffers. The compiler patches lengths and relocates encoded body records within one writable output slice. No host code supplies the module envelope.

The C seed produced 6,132 bytes. Applying that compiler to the same source twice more in successive generations produced identical modules. A changed compiler also regenerated the original. The frontend still uses the same 28 distinct Wasm instructions. Its fixed layout occupies 2,624 bytes before buffers in a two-page guest memory. The 30,807-byte compact native 8086 image used 404 observed stack bytes below entry on the self-build fixture.

All 37 valid modules matched the C seed. Another 35 cases checked failures. The three frontend generations, native Linux and both 8086 paths agreed on the full memory image and return value. Generated programs were checked over 155 calls each in V8 and compact 8086 mode. A 31,008-byte DOS MZ rebuilt the frontend and three earlier compilers under DOSBox. The C backend, GNU tools and external image writer still build that executable. Physical hardware and full self-hosting remain open.

### 8.8 E06 — code segments and density

Near displacements use IP arithmetic modulo 65,536. A single complete 64 KiB segment now passes, including a long loop and call. Larger functions are rejected. The DOS writer checks the aligned load image including startup, excluding the file header.

The 86d generator reduced the raw compiler from 30,807 to 15,401 bytes using writable parameter slots, shorter constants and shared arithmetic and memory routines. Its DOS executable is 15,600 bytes. The self-build still yields the same 6,132-byte Wasm module. In Unicorn it executes 2.15% more instructions than 86c and many more calls. No hardware speedup is inferred.

86m emits relocatable functions in one input pass. A separate development-host linker packs whole functions and writes DOS MZ fixups. One 115,696-byte program needed three generated code segments at normal capacity. A 21,104-byte compiler deliberately split across six generated segments rebuilt the frontend under DOSBox. Imported host services are outside this segmented experiment. The C backend, Python image writer and GNU tools are still bootstrap dependencies.

### 8.9 E07 — decoder implemented in TurboWAT

The 10,603-byte decoder source compiles to 3,157 bytes of Wasm with both the C frontend and the TurboWAT frontend. It uses the same 28 instructions as the compiler and additionally recognizes i32.xor in input. It checks the import-free profile, decodes earlier-function calls, validates the supported control shapes, and tracks live operands and control frames in a 768-byte workspace. Both input and output remain resident.

The frontend report contains 31 functions, 3,046 instructions, 194 calls and 143 memory operations. Its peaks are five operand values and eight control frames. The decoder also reports its own 17 functions and 1,548 instructions. All 29 positive fixtures matched the WABT-based report and the C backend comparisons. Another 89 rejection fixtures passed across the five execution paths. A separate mutation check is recorded in DESIGN.md.

The dense raw decoder occupies 8,030 bytes. The 8,224-byte DOS executable produced identical reports under DOSBox on the frontend module and on decoder Wasm just produced from source by the DOS frontend. The machine-code emitter is still C. General Wasm validation, actual XT performance and full native self-hosting are open.

### 8.10 Next experiment — E08

Use the checked decoder path to emit a first native function from TurboWAT. Begin with straight-line i32 expressions, parameters, local slots and return. Verify bytes against one named backend mode and compare execution independently. Preserve the E07 report oracle and extend the emitter in later steps through control, calls, checked memory and target image packaging.

## 9. Scientific edition and open decisions

After the fixed point, propose i64, f32, f64, unsigned surface types, layout-defined records, arrays, checked slices, explicit unsafe pointer operations, useful diagnostics and small standard libraries. These are proposals. Every addition must explain its one-pass lowering, ABI, code-size cost and behavior on a host without hardware floating point.

A future numerical profile must specify rounding, NaN policy, signed zero, reproducible literals, seeded random streams and math-library versions. Compare exact integer results, defined floating-point bit patterns and separately stated statistical tolerances. Never conflate a compiler rebuilding byte-identically with an arbitrary scientific simulation reproducing bit for bit.

Open decisions include the seed license, machine-readable target manifest, final source syntax, whether to require a one-page bootstrap compiler despite the two-page experimental harness, minimum supported host and which board peripherals ship in the reference monitor. Keep release governance and licensing with the project owner.

## 10. Standards and prior art

- [WebAssembly Core 1.0](https://www.w3.org/TR/wasm-core-1/) defines the binary and execution semantics. See binary integer encoding, control validation and modules.
- [WebAssembly test suite](https://github.com/WebAssembly/spec/tree/main/test/core) provides independent vectors. Pin a revision and filter by declared profile. Record exclusions.
- [WASI Preview 1](https://github.com/WebAssembly/WASI/tree/main/legacy/preview1) defines system imports. Check the ABI against a pinned interface before implementation.
- [T3X/0](https://www.t3x.org/t3x/0/) and [Cowgol](https://github.com/davidgiven/cowgol) are precedents for small self-hosting compilers. Neither proves the board budgets above.
- [WABT](https://github.com/WebAssembly/wabt) is a useful independent producer and disassembler for development. Keep it out of the required self-build path.
