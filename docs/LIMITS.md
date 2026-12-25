# Current implementation limits

The [Unladen WAT tracker](UNLADEN.md) records how to retire these limits.
The full historical inventory, including earlier project tools, is available
with `git show 19c4baa:docs/LIMITS.md`.

## Where a program can run out of room

| Resource | Current boundary | What consumes it |
| --- | --- | --- |
| Parameters and live values | Growable descriptors and Wasm indices | [Record and array arguments](design/TYPES.md#record-parameters) default to one i32 per leaf. Generated area32 calls use two offsets and a status word. Result lists use checked aggregate storage with no fixed arity. Labels can appear in any order after positional arguments. Reordered direct calls use scratch locals for the labeled values. Defaults accept integer expressions, records and fixed arrays made from constants. Indexing a module constant directly requires a static index. Raw `view` parameters remain open. The engine can reject oversized signatures or bodies. Automatic private calls use the [target hint](design/HOSTS.md#signature-policy). [Node signature probes](design/REVIEW.md#limits-and-error-quality) include hidden frame parameters. |
| [Method calls](design/TYPES.md#associated-functions-and-receivers) | Paged call and path descriptors | Receivers include paths, named calls, literals and grouped arithmetic. Select fields or elements directly on aggregate calls. Borrowed arguments still require named owners. |
| [Slices and byte strings](design/TYPES.md#local-slices) | Read-only locals and private framed inputs | Borrow a named array or slice with matching elements. String data occupies rounded frame storage and emits one store per four bytes. No public borrows, results, defaults or stored descriptors. |
| Integer types | [i32 physical slots](design/TYPES.md#integer-checks) | Private calls support typed leaves and result lists. Packed by-value parameters require area32. Public direct32 requires i32 leaves. [Typed area32](design/ABI.md#integer-interfaces-version-3) supports packed and wide values. Module constants infer integer widths. Wide defaults and constants support checked 32-bit conversion and explicit wrap32. Narrow in two steps for smaller types. |
| Types, fields and literal depth | [Paged records](design/STORAGE.md) | Record widths and array byte sizes use checked signed i32 arithmetic. |
| Names | Source file offsets and Wasm section sizes | Imported module and field strings retain the printable ASCII grammar. Only the near linker needs one to eight uppercase letters, digits or underscores. [System V plans](design/ABI.md#native-area32-linking) can map logical names to separate file stems. |
| Expression and statement depth | One record per active level plus one per active area call | Generated Wasm is also subject to engine validation. |
| Functions, imports and exports | Full indices and variable-length section counts | Each function needs a signature, code and metadata. The standalone emitters still require the supported import-free profile and a final run export. |
| Generated interfaces | [Node-hosted direct32](design/ABI.md#generated-direct32-interfaces) | Validation holds the typed graph in host memory. [Native TWMAKE](design/HOSTS.md#native-twmake-on-linux-x86-64) checks fresh local builds in a signed-offset workspace. Its [incremental cache](design/HOSTS.md#incremental-linux-builds) assumes trusted local artifacts and one writer. A changed link reuses verified native objects and rebuilds the gates and layout. Raw near links lack nominal type checks. [Native area32 links](design/ABI.md#native-area32-linking) use TurboWAT gates on both targets. The typed DOS stream cross-builder accepts one or two fixed pages per unit. Node plans the graph and physical backing. Offline AWS packages one trusted two-page unit. DOS-side typed multi-unit verification and Memory64 interfaces remain open. |
| Native generation | Workspace, signed offsets, target instructions and stack | The 8086 code and stack segments are each at most 64 KiB. x86-64 frame offsets and allocation immediates must fit signed 32 bits. Runtime stack space is independent. |
| Generated Wasm per unit | Signed i32 offsets including 32 header bytes | The Node and [Linux](design/HOSTS.md#linux-x86-64-compiler) body buffers expand on demand. DOS patches the body on disk with 32-bit seeks. |
| Application linear memory | [Target dependent](design/MEMORY.md) | wasm32 supports 0–65,536 pages. Memory64 declarations use signed i32 page counts. Growth depends on the host. |
| [Diagnostics](design/HOSTS.md#compiler-diagnostics) | First failure, exact numeric status and byte offset | The 736-byte message suffix reuses compiler workspace. Long messages end with an ellipsis. Some errors still point to the parser cursor. |
| DOS compiler | 23,200-byte overlay process | Includes PSP, loader, code slot, data and stack. Tests enforce the 23,504-byte process budget. The separate AWL linker now uses all 23,504 bytes. |

See the [binding parser](../compiler/frontend/statements.tw),
[driver](../compiler/host.js) and [native emitters](../compiler/backend).
The old fixed tables have been removed from active compiler paths.
The [storage notes](design/STORAGE.md) explain the backing stores and
stress cases. The frozen seed and decoder retain their original profiles.

## Which builds need Node?

| Path | Who does the work |
| --- | --- |
| Installed Linux and Windows x64 tools | Native TWMAKE checks interfaces and builds applications without Node. [APP64](../compiler/backend/app64.tw) prunes relocatable objects and links the result. |
| Standalone Wasm pruning | [prune.js](../compiler/prune.js) rewrites closed Wasm graphs. This is separate from native object pruning. |
| Linked DOS stream applications | The cross-builder uses Node for typed graph validation, Wasm pruning, [memory analysis](../compiler/footprint.js) and WATIO configuration. [NEAR](../compiler/backend/near.tw), [APP86](../compiler/backend/app86.tw) and [STREAMS86](../compiler/backend/streams86.tw) emit code, gates and the executable. |
| Offline DOS kit | AWC and AWS build a single-unit [TWBox](TWBOX.md#single-unit-builds) without Node. The smaller linked DOS layout requires the cross-builder. |

The 48 KiB recovery budget also appears in [DISK86](../compiler/backend/disk86.tw)
and [LOADER86](../compiler/backend/loader86.tw). They check tool sizes
against a 23,504-byte DOS process block. Changing test expectations alone
cannot lift those checks. This budget does not define the language.

## Storage and hosting

Arrays and records containing arrays use three temporary locals per
binding. Storage depends on the element stride and packed layout. Other records use
the same storage under `frames` and scalar locals otherwise.
Count times stride must fit the available frame and signed byte layout.
Dimensions are positive. Indices are decimal constants or named i32
locals. Computed subexpressions still need a separate binding.
By default arrays reserve module memory. Mixing them with raw memory
or views fails with diagnostic 26. Array storage remains reserved per
declaration. Opt into [frames](design/TYPES.md#frame-ownership) for a
configurable aligned array region with scope reuse and separate raw bytes.
Ordinary frames support one final export and no imports. Private functions
use a trailing frame base by default. With [area32](design/ABI.md#generated-private-area32-calls)
the input snapshot doubles as the frame base. Area imports and exports
can precede one optional final direct entry. Framed wasm32 modules
can [override the default per private function](design/ABI.md#mixed-private-calls).
Optional [automatic selection](design/ABI.md#automatic-private-calls)
estimates size and storage from the signature before seeing the caller.
Native call stack space limits recursion independently of array storage.
Computed indices run once and check bounds before access. Plain decimal
indices and named constants on fixed arrays are checked at compile time. Explicit literals emit code per element.
An empty initializer `[]` clears a stored array with a single loop.
Replacement literals need space for a temporary copy. Flat aggregate arguments
expand into individual words. Packed arguments use area32 snapshots.

The resident seed accepts up to 61,440 input bytes. The modern emitters
grow their workspace up to signed byte addressing. The x86-64 emitter
and ELF packager retry with larger output buffers. Near 8086 code must
still fit one segment. Input blocks must fit the compiler workspace.
The Node and DOS compiler drivers default to 64-byte refills.
The JS host holds the input and result in memory. Its process footprint
does not measure the DOS working set.

The DOS overlay image is 86,980 bytes on disk. Its 16,288-byte code slot
holds the resident pair plus the largest overlay. The [cross-builder and
DOS packagers](design/HOSTS.md#dos-overlay-cross-build) support larger
images with 32-bit file offsets. The DOS-hosted AWL linker uses two
scratch files and seekable input and output. Each overlay must still
fit beside the resident code and gates within the process budget. The binary requires
matching gates and loader. Rebuild them together and measure both
working storage and disk space. The compiler process budget excludes
DOS and the memory needed to run programs it produces.

## Boundary checks

Run `node --test tests/compiler.test.js tests/memory.test.js` and `uv run --locked python -m pytest -q`.
The [toolchain tests](../tests/test_toolchain.py) check function indices,
scope reuse, nested values, array traversal, bounds, traps and diagnostics.
Track wider target addressing separately under [Memory64](../ROADMAP.md#memory64).
