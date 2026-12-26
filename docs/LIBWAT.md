# libwat

TurboWAT programs can link the standard library one unit at a time.
[WATIO](../src/libwat/stdio.tw) supplies arguments, streams, read-only
files, UTF-8 conversion, ASCII scanning and decimal conversion. [FIXED](../src/libwat/fixed.tw)
supplies fixed-point arithmetic independently of I/O. Both are ordinary
TurboWAT compilation units. A program can also use neither.

## Integer arithmetic in edition 0.9

Call these functions directly. The compiler selects the integer type at
compile time and emits the operation inline. Each operand runs once,
left to right. No library import or runtime type dispatch is required.

~~~tw
edition 0.9
frames area32 auto

export fn run(n:i32)->i32 {
    let bytes = checkedMul(u32(n),4)
    return match bytes { Some(size)=>i32(size), None=>-1 }
}
~~~

The type `T` follows the same rules as `+`, `-` and `*` for signed and
unsigned 8-, 16-, 32- and 64-bit integers. A literal must fit its typed
peer. Two typed operands need a common type that covers both ranges.
For example, `checkedAdd(1i8,255u8)` gives `Some(256)` of type `?i16`.
Combining `i64` and `u64` is a compile error.

| Functions | Result |
| --- | --- |
| checkedAdd, checkedSub, checkedMul | `?T`, absent on overflow |
| saturatingAdd, saturatingSub, saturatingMul | T clamped to its range |
| overflowingAdd, overflowingSub, overflowingMul | `(T,bool)`, low bits and an overflow flag |

For example, `let sum, overflow = overflowingAdd(255u8,1)` binds
`sum` to zero and `overflow` to true. The same operands give `None`
with `checkedAdd` and 255 with `saturatingAdd`.

To migrate from the draft `libwat.math.<width>` units, remove the import
and qualifier. If both operands were unsuffixed literals, spell out the
intended width, as in `checkedMul(12u32,4)`. The nine names are reserved
for unqualified calls in edition 0.9.

[layout.allocationEnd](../src/libwat/layout.tw) checks a nonempty array
request before committing any memory. Pass cursor, element count, stride,
power-of-two alignment and exclusive limit as u32. The result is the
exclusive end, or None for invalid dimensions, overflow or insufficient
space. This helper neither grows memory nor updates an arena. The legacy
arena separately checks remaining capacity before advancing its cursor.

[FIXED](../src/libwat/fixed.tw) retains its direct two-word accumulator
interface. The 0.9 implementation widens signed products and dividends
before shifting. Division truncates toward zero and clamps symmetrically
to ±2147483647. Zero divided by zero returns zero. Invalid shifts trap.

## First client

[double.tw](../examples/streams/double.tw) imports five functions from
WATIO, accepts a nonnegative decimal i32 and prints twice its value as
an i64. From the checkout root with a current native kit, create the
cache directory once and run the command for your host.

~~~powershell
New-Item -ItemType Directory libcache
.\twmake.exe --cache libcache double.exe WATIO=src/libwat/stdio.tw MAIN=examples/streams/double.tw
.\double.exe 2147483647
~~~

~~~sh
mkdir libcache
./twmake --make --cache libcache double WATIO=src/libwat/stdio.tw MAIN=examples/streams/double.tw
./double 2147483647
~~~

Expected output is 4294967294. Edit the client and build again to reuse
the library object. Keep caches private and separate across hosts.
[The native tests](../tests/test_compiler64.py) also change a TWBox
command and check that TWMAKE leaves the library object untouched.

For Wasm, compile once and reuse WATIO.WAS and its .twi interface across
clients. Pass the entry unit last. The separator keeps unit filenames
out of the application's argument list and file permissions.

~~~sh
node tw.js compile src/libwat/stdio.tw -o WATIO.WAS --unit WATIO
node tw.js compile examples/streams/double.tw -o MAIN.WAS --unit MAIN
node runtime/streams.js --units WATIO.WAS MAIN.WAS -- 21
~~~

## Local project imports

For a 0.9 entry file alongside a `libwat` directory, TWMAKE derives the
bindings from the providers. With `import libwat.stdio as io`, use
`io.utf8.scan(n,state)`, `io.openInput(n)` and `io.IOError` directly.
The provider pins edition 0.8 even under `--edition=0.9`.

[libwat.blocks](../src/libwat/blocks.tw) transfers owned blocks.
The caller can grow its memory while the service keeps its two pages.
For example, this program copies stdin to stdout.

~~~tw
edition 0.9
memory 2 16
frames area32 auto
import libwat.blocks as b

fn copy()->Result(i32,b.ReadError) {
    while true {
        let block = try b.next(-1)
        if block.count == 0 { return Ok(0) }
        if !b.put(block) { return Ok(2) }
    }
    return Ok(0)
}

export fn run(n:i32)->i32 {
    return match copy() { Ok(status)=>status, Err(e)=>1 }
}
~~~

`next(handle)` returns `Result(Block,ReadError)`. Pass -1 for stdin or
a handle from `io.openInput`. The caller closes the handle. A positive
`count` can be short. Only zero means EOF. The 1,024 i32 words hold
up to 4,096 bytes, low byte first, with a zeroed tail. `put(block)`
returns a boolean and retries short writes until all `count` bytes
reach stdout or a transfer fails. A stalled write fails.

Each block crosses the boundary by value. A client can keep the bytes
after the next read, at the cost of copying the record. Use the WATIO
buffer directly for scanning or formatting within the provider.

## WATIO contract

For typed input use the [WATIO imports](../src/libwat/stdio-imports.tw).
`openInput(n)` and `writeChunk(n)` return `Result(i32,IOError)`.
Success carries a handle or the count written. `closeInput(handle)`
returns `Result(void,IOError)`. `readChunk(handle,n)` returns `Result(?i32,IOError)`
with `Ok(None)` at EOF. The second argument preserves the path length
across reads. Match `OpenFailed`, `ReadFailed`, `WriteFailed` and
`CloseFailed` to distinguish failure sites. [TWBox cat](../src/twbox/cat.tw)
shows how to preserve a transfer error if closing the same handle fails.

Use `frames area32 auto` and declare the imports you call. The
[declarations](../src/libwat/stdio-imports.tw) show all signatures.
Defaults are supplied by the caller. The linker checks typed edges.
WATIO imports ten platform services. Applications such as
[TWBox](TWBOX.md) need no direct platform imports.

A WATIO instance owns **one reusable buffer** at the start of its raw
page. The build-time constant `BufferBytes` defaults to 65,536. The
linked DOS builder uses 512 by default through a [compiler setting](design/HOSTS.md#named-build-settings). Implicit stdin can use every
byte. A named file keeps its NUL-terminated path at the top while
reads and formatted output reuse the space below.
Every offset below addresses that buffer. A caller's own `load8(0)`
addresses different memory. Finish using bytes before overwriting them.
The library holds no heap allocations. Multiple callers of one instance
share its workspace and argument cursor.

When composing a single unit, set BufferBytes before compiling and start
the caller's arena or heap at the next four-byte boundary after the
workspace. A [test](../tests/twbox.test.js) uses 61 bytes for WATIO,
an arena in [64,128) and a heap in [128,65536). Both use a 65,536-byte
frame bias. Independently linked clients have separate memory and cannot
allocate from the provider's page.

| Operation | Result and ownership |
| --- | --- |
| `nextArg(p,cap)`, `moreArgs()` | Copy one argument or peek for another. A capacity of 65536-p requests the rest of the configured buffer. Length zero is valid. End is -1, insufficient space -2 and invalid range or malformed input -3. |
| `getByte(p)`, `putByte(p,b)` | Read a byte or -1. Store the low byte and return zero on success, one on failure. |
| `writeByte(b)` | Write the low byte to stdout, preserving the buffer. Return zero on success and one on failure. |
| `writeAll(p,n,err=0)` | Write to stdout or, for nonzero err, stderr. Retry short writes. Return one on invalid range, error or stalled output, zero on success. |
| `pathOffset(n)`, `beginInput(n)` | Move a path from offset zero to the top of the buffer with a trailing NUL. The offset is BufferBytes minus one minus the path length. Implicit input (n = -1) and a single dash borrow stdin (handle -1). Open failure is -2. |
| `readInput(handle,n,request=4096)` | Pass the original path length. Read at offset zero, preserving the path. Leave room for data below it. Returns a count, zero at EOF or for a zero-size request, negative on error. |
| `endInput(handle)` | Close an owned handle exactly once, including handle zero. Negative handles require no close. Nonzero result means failure. |
| `parseCount(n)` | Parse n ASCII digits from offset zero, returning -1 for invalid input or i32 overflow. |
| `decimal(p,value,width=0)` | Append a nonnegative i64, space padded on the left. Reserve max(width,19) bytes. Returns the end offset or -1. |
| `linePrefix(n,left)` | Return the prefix length through the requested LF and the number still needed. Invalid input gives length -1. |
| `scanWords(n,inside)` | Return LF count, word starts and outgoing word state. Start with zero and carry the state across blocks. Invalid length gives LF count -1. |
| `repeatPrefix(n,target)` | Extend a nonempty prefix with whole copies up to target. Clamp a valid page-sized target to the buffer size. Always retain the original. Return length or -1 on invalid input. |

## Writable files

In a local project use `import libwat.stdio as io`. [tee](../src/tee.tw)
opens all its outputs before the copy loop so it can reuse each chunk
for stdout and every file. The buffer belongs to the provider.

| Operation | Contract |
| --- | --- |
| `io.openOutput(n,append=false)` | Read a literal path from bytes [0,n). Create a missing file, truncate an existing file by default, or append on each write when requested. Return `Ok(handle)` or `Err(OpenFailed)`. |
| `io.writeOutput(handle,p,n)` | Write [p,p+n), retrying short writes. Return `Ok(n)` or `Err(WriteFailed)` on invalid range, failure or lack of progress. Zero bytes at the end of the buffer are valid. |
| `io.closeOutput(handle)` | Return `Ok` or `Err(CloseFailed)`. The handle is consumed even if the close fails. |

The name must have 1 through `BufferBytes-1` bytes with no embedded NUL.
A dash is a literal filename. The byte after the name is restored after
the host call. All three operations preserve the buffer. Close each
successful open once, including handle zero and files whose writes failed.
Handles may be reused. Truncation takes effect at open and a failed write
may leave a prefix on disk. No atomic replacement or durability is implied.

Linux and Windows x64 support these operations. The embedded
[Wasm adapter](../runtime/streams.js) requires an explicit
`io.create(pathBuffer, appendBoolean)` capability. It returns null for
failure or an object with synchronous `write(buffer)` and `close()`.
Treat write buffers as borrowed read-only bytes and return the number
accepted. Throw an I/O error with a code on failure. Without this
capability a guest cannot open an output. The session closes outstanding
files on exit or trap. DOS has no writable adapter yet.

## Filesystem

Import [libwat.fs](../src/libwat/fs.tw) as `fs` in a 0.9 project. It
owns one raw page separate from `libwat.stdio`. Use `fs.putByte(p,b)`
and `fs.getByte(p)` for this workspace. Stage a nonempty path at zero
and pass its byte count. Leave room for a terminating zero. Embedded
NULs are invalid and a dash names a file. For two paths place the second
at `firstLength+1`, again leaving room for its terminator. The entire
record must fit the 65,536-byte raw page. The host may reject shorter
paths too. Treat the page as scratch across calls.

| Operation | Success |
| --- | --- |
| `windowsPaths()` | True for Windows path syntax. |
| `basename(n)`, `dirname(n)` | Return the length of the final component or its parent at zero. They skip trailing separators and preserve roots. A plain filename has parent dot. |
| `join(left,right)` | Append a child, skipping its leading separators. Return the new length at zero. |
| `stat(n)`, `info(h)` | Return metadata for a path (following links) or an open file. |
| `standardInfo(index)` | Borrow metadata for stdin (0), stdout (1) or stderr (2). No handle to close. |
| `inputIsOutput(handle)` | Compare an input handle (−1 for stdin) against regular-file stdout. Return false when the host lacks identity information. |
| `statLink(n)` | Inspect the final component itself, including a dangling link. |
| `openRead(n)` | Open an existing input. |
| `openUpdate(n)` | Open for writing from offset zero, creating if missing. Preserve existing contents until a write or explicit truncate. |
| `createExclusive(n)` | Create a new writable file. An existing name fails with `Exists`. |
| `createPrivate(n)` | Create a private read/write file at this exact name, exclusively. |
| `createTemp(n,room=65535)` | Create a private sibling of the staged path. Return a `Temporary` with an open handle and the new name's byte length at offset zero. Limit that name to the caller's available `room`. |
| `rewind(h)` | Flush a writable scratch file and reset its position to byte zero, keeping its contents. |
| `truncate(h)` | Rewind and empty a writable regular file. |
| `close(h)` | Consume an owned file handle, including zero. |
| `rename(from,to)` | Move to the second name, requesting replacement of an existing file. |
| `remove(n)`, `mkdir(n)`, `rmdir(n)` | Unlink a file, create one directory or remove an empty directory. |
| `openDir(n)` | Return a `Directory` with a handle and the first name's byte length. |
| `nextDir(h)`, `closeDir(h)` | Return the next name's length or consume the directory handle. |

Path operations are lexical. Slash works on both hosts. Backslash
separates components on Windows and is an ordinary byte on Linux.
Joining a child does not resolve links or dot components, enforce
containment or validate the host's filename rules. Windows paths use
UTF-8 at the guest boundary. Linux passes bytes through.

Fallible operations return `Result` with a `FileError` from the module.
Hosts report the distinctions they support. For example, a path lookup
can return `Missing`, `Denied` or `NotDirectory`. An unavailable operation
returns `Unsupported` and unclassified I/O errors return `Failed`.
Use file handles with stdio's `readChunk` and `writeOutput`. Close each
handle once, even after failure. Directory enumeration returns names
at zero in host order, skipping dot and dot-dot. Copy the current name
before reusing the workspace. A zero length means EOF, including on
the first call. Close even an empty directory. A failed `openDir`
releases any cursor it acquired. An unrepresentable Windows filename
sets `Directory.skipped` if encountered during open. A later occurrence
returns `InvalidName` from `nextDir`. Report the loss and continue after
that entry. Other errors carry no progress guarantee. Extended Windows
paths preserve backslashes. A join onto an ordinary Windows path rejects
a trailing dot or space that could select a different sibling. See the [shared client](../tests/filesystem.tw).

### No-follow metadata and private files

`statLink` strips trailing separators beyond the root and inspects the
last component. A trailing separator on a non-directory is an error
except on a link, which remains opaque. `isLink(m)` recognizes kind 4. Linux uses lstat. Windows
opens the reparse point itself and treats all reparse points as opaque,
including junctions. [ls](../src/ls.tw) uses this distinction for
recursion. Earlier components can still resolve links. Inspecting a
path and opening it later cannot enforce containment against concurrent
changes. Destructive traversal needs further handle-relative operations.

`createPrivate` requests mode 0600 on Linux, subject to umask. Windows
creates the file with a protected DACL granting full access to OWNER
RIGHTS, denies sharing while open, and requires persistent ACL support.
`createTemp` tries sibling names starting at `.twbox-00`, extending the
decimal suffix on collision. The security properties come from exclusive
creation and access restrictions. The names are predictable.

Check every transfer. Before modifying a destination, get the scratch
size from `info` and call `rewind` on that same handle. Compare the read
count with the size. Never reopen the file by name to copy the result.
Close the handle and check the saved identity against `statLink` before
removing or reporting a scratch path. Removal assumes the parent stays
stable between that check and unlink. See [output](../src/output.tw).

### Metadata and replacement

`Metadata.kind` is 1 for regular files, 2 for directories and 3 for
other objects, or 4 for a link inspected with `statLink`. Use
`isRegular(m)`, `isDirectory(m)` and `isLink(m)`. `size` holds
an unsigned 64-bit byte count. `modified` and `accessed` are signed
Unix seconds plus `modifiedNs` and `accessedNs` in 0 through 999,999,999.
Resolution depends on the host filesystem. Linux `mode` is st_mode,
including permission bits. Windows exposes file attributes in that
field. Neither determines effective access under ACLs.

`sameFile(a,b)` compares the volume and both halves of the file ID.
For overwrite decisions compare two live handles, as in
[cp](../src/cp.tw). A path can change between lookup and open. IDs
may be reused after deletion. Linux creates files with mode 0666 and
directories with 0777 subject to umask. Windows uses host defaults.

For rename-based replacement, create a private sibling with `createTemp`. Write and check close before calling `rename`.
On failure remove only the temporary name you created. Never delete
the old destination first. Rename uses the host operation without a
cross-volume copy fallback. This pattern assumes control of the parent
directory. It does not flush data for crash durability, preserve old
metadata or update other links to the old file.

### Embedded Wasm

The [synchronous adapter](../runtime/streams.js) grants no filesystem
access by default. Supply individual callbacks on the I/O object.
Paths arrive as copied byte buffers. Set `windowsPaths:true` for Windows
lexical rules. The host owns path policy and must enforce its own
access restrictions.

- `stat(path)` and a file's `stat()` return bigint Node Stats or a
  record with numeric kind, dev, ino, mode, size, mtimeNs and atimeNs.
  Use BigInt beyond the safe integer range. The identity requires a
  64-bit unsigned device and a 128-bit unsigned file number. Use null
  for a missing path.
- `open(path)`, `openUpdate(path)` and `createExclusive(path)` return
  file objects with `close()` and the appropriate stdio `read(buffer)`
  or `write(buffer)`. For copying provide `stat()` on both handles and
  `truncate()` on the destination. Truncate must reset the position.
- `statLink(path)` is a separate capability. Use no-follow metadata such
  as bigint lstat, including for a dangling link. The adapter never falls
  back to a following stat.
- `createPrivate(path)` must enforce exclusive creation and private access
  from the start. Provide `read`, `write`, `stat` with a correct byte size,
  `rewind` and `close`. Rewind must make writes available for reading at
  position zero on that same file. There is no fallback to ordinary creation.
- `openDir(path)` returns an object with `read()` yielding one name as
  bytes or a string, null at EOF, and `close()`.
- `rename(from,to)`, `remove(path)`, `mkdir(path)` and `rmdir(path)`
  perform the named operation. Throw errors with codes such as
  `ENOENT`, `EEXIST`, `EACCES` or `EXDEV` to preserve the distinction.
  The session closes outstanding handles on exit or trap.

## Caller-local growth and block transfers

In an edition 0.9 native TWMAKE entry-file build, use
[`include`](design/HOSTS.md#local-project-input) for helpers that operate on
the calling unit's raw memory. A project using block transfers can write

~~~tw
edition 0.9
memory 2 16
frames area32 auto
import libwat.blocks as blocks
include libwat.blockio

export fn run(n:i32)->i32 {
    let end = readBlockAt(-1,0) catch _ { return 1 }
    if !writeBlockAt(0,end) { return 1 }
    return 0
}
~~~

This copies one block. [blockio](../src/libwat/blockio.tw) includes
[memory](../src/libwat/memory.tw). For memory operations alone use
`include libwat.memory`. All offsets and counts are nonnegative signed
i32 bytes. The optional final `framesBytes` argument defaults to 65,536.
Pass the actual frame partition when it differs.

* `reserveBytes(end)` ensures capacity through the exclusive end. Growth
  prefers extra pages and retries the exact requirement if necessary.
  `reserveSpan(start,count)` checks addition and returns the new end or
  `None`. Neither helper assigns ownership or changes the caller's cursor.
* `rawFits(start,count)` checks current capacity without growing.
  `moveBytes(dst,src,count)` checks both ranges before copying and handles
  overlap in either direction. Invalid ranges return false without writes.
* `readBlockAt(handle,start,spare=0)` reads up to 4,096 bytes and returns
  the new end or a `BlockFault` (`Input` or `Memory`). An unchanged end
  means EOF. On success the spare bytes fit beyond the returned end.
  A growth failure can follow a successful host read.
* `writeBlockAt(start,count)` sends exactly 0 through 4,096 bytes to stdout
  via the independent blocks provider. It returns false on a bad span,
  oversized count or output failure.

* `writeBlockTo(handle,start,count)` uses `blocks.putTo(handle,block)`
  for the same ranges, retrying short writes. Handle -1 borrows stdout.
  Nonnegative handles are owned by the caller. A failed or stalled write
  returns false without closing the handle.

For filesystem names, include [libwat.pathio](../src/libwat/pathio.tw)
with libwat.memory or libwat.blockio and import libwat.fs as fs.
`stagePathBytes(dst,src,n)` copies caller bytes to the fs page.
`fetchPathBytes(dst,src,n)` copies back. Both check the entire span
before copying and accept the same optional frame size. Each transfer
uses 64-byte `fs.PathBlock` chunks through `putBlock` and `getBlock`.
Offsets may be unaligned. The final chunk writes only the requested
bytes, and unused bytes returned by `getBlock` are zero.

## UTF-8 services

Declare `namespace utf8` and use the area32 imports in
[stdio-imports.tw](../src/libwat/stdio-imports.tw). These operate on
Unicode scalar values, including U+0000. No normalization takes place.

| Function | Contract |
| --- | --- |
| `utf8.size(scalar)` | Return the encoded size from 1 to 4 or -1 for a surrogate or out-of-range value. |
| `utf8.encode(p,scalar)` | Write at offset p in WATIO. Return the next offset or -1 without writing if the value or range is invalid. |
| `utf8.step(state,b)` | Return next state and scalar. Scalar -1 indicates incomplete input. On error both results are -1. |
| `utf8.scan(n,state)` | Count completed scalars in the first n buffer bytes. Return count and next state, or -1 and -1 on failure. |

Start a stream at state zero. Pass the returned state unchanged to the next
call. At EOF a positive state means a truncated sequence. Reset between
files. Both decoding calls reject overlong sequences, stray continuations,
surrogates and values above U+10FFFF. The decoder needs no allocation.
[wc.tw](../src/twbox/wc.tw) shows how to carry state across short reads.

## Closed programs

Keep the complete objects for reuse. The cross-builder can also write a
closed program that exports only the entry point and the functions its
other units need. Supply a fresh destination directory and pass the entry
unit last. For the double example above, run

~~~sh
node tw.js prune small WATIO.WAS MAIN.WAS
node runtime/streams.js --units small/u0.WAS small/u1.WAS -- 21
~~~

The [Wasm pass](../compiler/prune.js) checks every declared import first.
It follows direct calls from `run`, drops unused units, imports, functions
and Wasm signatures, rewrites indices and body lengths, and validates
the new interfaces and binaries. It rejects unsupported sections and
instructions. This pass targets TurboWAT output. Keep the original modules
when callers need other exports or depend on the original memory layout.

The typed DOS stream cross-linker uses the reduced Wasm graph. Native
TWMAKE and the cross-builder independently prune multi-unit numeric and
stream applications on x64 using relocatable native objects. This keeps
the native kit independent of Node. A constant argument still keeps all
branches in the callee. For instance, `writeAll` references stdout and
stderr, while `writeByte` needs only stdout. Graph adapters omit unused
handlers. Windows retains its standard import table and UTF-16 scratch.
Single-unit recovery builds still use the complete original objects.

## Cost and scope

Run `node tools/resources.js` for Wasm, Linux and Windows sizes, page
counts, service names and timings in milliseconds. An optional output
directory saves the images. Select native formats as in the
[TWBox builder](TWBOX.md#cross-build-targets), for example
`node tools/resources.js build/size --target linux`. Timings separate
compilation from linking, including first use of the selected emitters
and excluding disk writes. DOS measurements below are historical. Sizes are bytes, excluding Wasm
interface sidecars. Each program declares three guest pages (192 KiB).
WATIO owns one frame page and one raw page. The clients use
`memory 1 1 frames area32 auto` and borrow no raw pointers.

| Client | Host services | Wasm | DOS MZ | DOS guest RAM | Linux ELF | Windows PE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [newline](../examples/streams/newline.tw) | 1 | 394 | 1,632 | 64 | 1,921 | 3,584 |
| double | 3 | 2,867 | 7,520 | 592 | 11,831 | 13,824 |
| TWBox | 8 | 22,887 | 33,680 | 688 | 90,987 | 93,696 |

The [DOS cross-linker](../compiler/footprint.js) rounds each logical
page's reachable prefix up to a 16-byte paragraph, with at least one
paragraph per segment. DOS guest RAM excludes the image, 4 KiB stack,
PSP and DOS. Wasm and x64 retain the declared page sizes. The offline
DOS recovery kit still uses full pages.

The linker walks functions in reverse order and combines argument
bounds from all callers. An unsigned loop exit test can bound the index
on the path that continues. The linker tracks that bound through strides
and offsets if the arithmetic cannot wrap. It also recognizes functions
that return their caller's frame address. This covers TWBox's record
copies and string helpers. The estimate includes area32 copies and DOS
service buffers.

An unknown raw buffer normally keeps the whole raw page. The
[linked DOS builder](../tools/area86.js) compiles a separate copy of
the bundled WATIO with the chosen capacity. It relies on that library's
range checks to bound dynamic raw accesses and host transfers. Preserve
this invariant when adding operations. Neither a unit named WATIO nor
interface metadata can request this optimization from the general linker.
An unknown general address keeps all pages of its unit. Cyclic or
out-of-order unit graphs retain full storage.
No profiling input participates in linking. Logical bounds checks remain
in NEAR. The loader clears each physical segment separately.

The [DOS resource test](../tests/test_twbox.py) records the highest
exclusive offset touched in each page after startup zeroing, and stack
depth sampled on memory accesses. Run `pytest -s tests/test_twbox.py::test_resource_profiles`.
These numbers describe specific inputs. They exclude code, host state,
loader zeroing, compiler workspace and the stack segment's unit table.
They cannot establish safe memory limits for other inputs.

| Workload | Library frames | Raw buffer | Client frames | Sampled stack |
| --- | ---: | ---: | ---: | ---: |
| newline | 20 | 1 | 8 | 120 |
| double 2147483647 | 40 | 11 | 20 | 284 |
| twbox wc -c over 8,193 bytes | 40 | 512 | 92 | 568 |

[Native tests](../tests/test_compiler64.py) insert an unused file routine
and require an identical executable. [Link tests](../tests/prune.test.js)
check that an unreachable eight-page unit leaves the plan unchanged and
that the newline graph runs with stdout as its only host capability.

## Caller-owned allocation

[Byte slices](../src/libwat/bytes.tw), [arenas](../src/libwat/arena.tw)
and [raw argument helpers](../src/libwat/args.tw) are source helpers for
a unit's own memory. For an optional first-fit heap, include arena.tw
then [heap.tw](../src/libwat/heap.tw) in the same unit. No automatic
allocator is installed.

* `heapInit(a,end,bias)` takes an unused, four-byte-aligned raw interval
  [a,end) and the frame partition size, zero for unframed programs.
  It returns one on success. Reserve 24 bytes for bookkeeping.
* `heapAlloc(a,n)` returns a four-byte-aligned payload offset or -1.
  Blocks carry a four-byte header. The heap reuses free spans before
  growing its private arena. Growth uses the declared Wasm memory limit.
* `heapFree(a,p)` returns one for an exact live block start. It joins
  adjacent free spans and releases a free tail for reuse. Wasm pages
  remain allocated. `heapLive(a)` and `heapPeak(a)` count block bytes,
  including padding and headers.
* Keep metadata private and do not mix arena operations with a live heap.
  Reused payloads can contain old bytes. A stale offset cannot detect
  reuse. Use an epoch-checked arena for bulk lifetime checks.

In framed programs, append [alloc.tw](../src/libwat/alloc.tw) after
the arena and heap helpers to use `arenaRequest(a,n,align)` and
`heapRequest(a,n)`. Both return `?i32`. Invalid requests, capacity
exhaustion and failed growth all yield `None`. The caller still owns
successful allocations. For example, this helper frees its first block
even if the second allocation fails.

```tw
fn reservePair(a:i32,n:i32)->?i32 {
    let first = try heapRequest(a,32)
    defer heapFree(a,first)
    let second = try heapRequest(a,n)
    defer heapFree(a,second)
    return Some(heapLive(a))
}
```

The return value records live bytes before either free.
[Cleanup tests](../tests/cleanup.test.js) exercise both exit paths.

Allocation and release each take linear time in the worst case.
[Tests](../tests/memory.test.js) cover independent heaps, coalescing,
growth failure, overflow, invalid frees and reuse.
