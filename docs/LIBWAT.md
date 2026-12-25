# libwat

TurboWAT programs can link the standard library one unit at a time.
[WATIO](../src/libwat/stdio.tw) supplies arguments, streams, read-only
files, ASCII scanning and decimal conversion. [FIXED](../src/libwat/fixed.tw)
supplies fixed-point arithmetic independently of I/O. Both are ordinary
TurboWAT compilation units. A program can also use neither.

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

## WATIO contract

Use `frames area32 auto` and declare the imports you call. The
[declarations](../src/libwat/stdio-imports.tw) show all signatures.
Defaults are supplied by the caller. The linker checks typed edges.
WATIO imports eight platform services. Applications such as
[TWBox](TWBOX.md) need no direct platform imports.

A WATIO instance owns **one 65,536-byte buffer** in its raw page.
Every offset below addresses that buffer. A caller's own `load8(0)`
addresses different memory. Finish using bytes before overwriting them.
The library holds no heap allocations. Multiple callers of one instance
share its workspace and argument cursor.

| Operation | Result and ownership |
| --- | --- |
| `nextArg(p,cap)`, `moreArgs()` | Copy one argument or peek for another. Length zero is valid. End is -1, insufficient space -2 and invalid range or malformed input -3. |
| `getByte(p)`, `putByte(p,b)` | Read a byte or -1. Store the low byte and return zero on success, one on failure. |
| `writeByte(b)` | Write the low byte to stdout, preserving the buffer. Return zero on success and one on failure. |
| `writeAll(p,n,err=0)` | Write to stdout or, for nonzero err, stderr. Retry short writes. Return one on invalid range, error or stalled output, zero on success. |
| `pathOffset(n)`, `beginInput(n)` | Move a path from offset zero to the top of the page with a trailing NUL. The offset is 65535 minus the path length. Implicit input (n = -1) and a single dash borrow stdin (handle -1). Open failure is -2. |
| `readInput(handle,n,request=4096)` | Pass the original path length. Read at offset zero, preserving the path. Leave room for data below it. Returns a count, zero at EOF or for a zero-size request, negative on error. |
| `endInput(handle)` | Close an owned handle exactly once, including handle zero. Negative handles require no close. Nonzero result means failure. |
| `parseCount(n)` | Parse n ASCII digits from offset zero, returning -1 for invalid input or i32 overflow. |
| `decimal(p,value,width=0)` | Append a nonnegative i64, space padded on the left. Reserve max(width,19) bytes. Returns the end offset or -1. |
| `linePrefix(n,left)` | Return the prefix length through the requested LF and the number still needed. Invalid input gives length -1. |
| `scanWords(n,inside)` | Return LF count, word starts and outgoing word state. Start with zero and carry the state across blocks. Invalid length gives LF count -1. |
| `repeatPrefix(n,target)` | Extend a nonempty prefix with whole copies up to target. Always retain the original. Return length or -1 on invalid input. |

## Cost and scope

WATIO currently uses two fixed Wasm pages, one each for frames and raw
bytes. A framed TWBox client uses another two. Scanning and repeated
output stay in the library to avoid a cross-unit call per payload byte.
Short strings and flags still use byte accessors. Clients that only
need frames can request `memory 1 1 frames area32 auto`, as in
[newline.tw](../examples/streams/newline.tw) and double.tw.

Native TWMAKE and the cross-builder prune multi-unit x64 stream programs.
Starting at `run`, they keep reachable functions and their import stubs.
An unused unit takes no guest pages. The full library stays available
in the build cache. A call with a constant argument still keeps all
branches in the callee. For instance, `writeAll` references stdout and
stderr, while `writeByte` needs only stdout.

Sizes in bytes for the linked x64 builds with the same library source.
The WATIO column counts retained machine code including jump slots,
before bridge and platform code. Host calls count WATIO service edges.
Guest reservations exclude the host, stack and build workspace.

| Client | WATIO | Host calls | Guest reservation | Linux ELF | Windows PE |
| --- | ---: | ---: | ---: | ---: | ---: |
| newline | 959 | 1 | 192 KiB | 2,098 | 4,608 |
| double | 8,361 | 3 | 192 KiB | 11,878 | 14,336 |
| TWBox | 19,109 | 8 | 256 KiB | 63,072 | 65,536 |

With the previous linker and identical inputs, newline took 20,248 bytes
on Linux and 22,528 on Windows. [Native tests](../tests/test_compiler64.py)
insert an unused file routine and require an identical executable.
[Link tests](../tests/prune.test.js) also check that an unreachable
eight-page unit leaves the plan unchanged.

The platform adapters still ship their own service implementations.
Wasm retains the complete module and imports. DOS, numeric links and
single-unit builds also retain complete objects. The reservations above
do not measure peak physical RAM or linker workspace.

[Byte slices](../src/libwat/bytes.tw), [arenas](../src/libwat/arena.tw)
and [raw argument helpers](../src/libwat/args.tw) remain source helpers
for code operating on its own memory. A borrowed slice cannot cross
private memories as an offset. Future work includes block transfers,
smaller service adapters and extending pruning to other link formats.
