# TWBox

TWBox is a small suite of file and stream commands written in TurboWAT.
One [dispatcher](../src/twbox/main.tw) takes the command as its first
argument. Standalone builds call the selected command directly.

## Standalone echo with local imports

The [0.9 echo entry](../src/echo.tw) uses `import libwat.stdio as io`.
[Build it with native TWMAKE](DEVELOPMENT.md#local-modules-on-windows-and-linux)
to compile the command and library independently. The multicall dispatcher
and the older assembly paths below still use their existing interfaces.

## Standalone wc and cat in 0.9

[wc](../src/wc.tw) and [cat](../src/cat.tw) are written from the behaviour
described below, independently of the applets. Both share
[diagnostics](../src/messages.tw) and import libwat. Build them like echo
with native TWMAKE. Output, diagnostics and exit status match the
multicall commands.

The 0.9 clients use typed libwat results. `cat` propagates an input
failure, `wc` translates errors and can continue to the next file, and
`sort` exits on a failed block read. In `grep`, the progress record keeps
the number of matches already staged even if reading the next block fails.
Its option parser uses `orelse return` to stop on an invalid flag.

~~~sh
python tests/apps09.py TWMAKE
TWMAKE=path/to/twmake node --test tests/apps09.test.js
~~~

The first command checks these native programs, sort, grep, uniq, cut,
ls, find, mkdir, tail, tee and cp on the current host. The second runs the same units as Wasm with short transfers and
failing I/O, and compares wc and cat with the applets. It reads
[public Wasm project output](design/HOSTS.md#portable-wasm-projects)
from `twmake --make --wasm`. It is skipped without `TWMAKE`.

Random tests search further than the fixed cases. The first and third run on
Linux only, the first against GNU coreutils installed with the prefix gnu.
Raise SEED for new cases, and start several seeds at once for a longer run.

~~~sh
python3 tests/streams09.py TWMAKE SEED SECONDS --save cases.pkl
python tests/walk09.py TWMAKE SEED SECONDS
python3 tests/output09.py TWMAKE
~~~

streams09 covers the programs that read or write streams.
`python tests/streams09.py TWMAKE --replay cases.pkl` repeats the saved cases
on another host. Replay only files you made, since they are pickles. walk09
covers ls and find on both hosts. output09 makes the final copy of `sort -o`
and `uniq IN OUT` fail for real, kills sort halfway and runs several at once.

To compare two compilers, `python tests/bench09.py TWMAKE OTHER_TWMAKE`
builds the programs with each and times them in turn on the same inputs.

## Standalone sort in 0.9

[sort](../src/sort.tw) has no multicall applet. It writes the lines of
all its inputs in order of unsigned byte value, like other tools in the C
locale. `-r` reverses the order and `-u` keeps one of each line.
`-o FILE` writes to [a file](#named-output-in-sort-and-uniq) that may be an input. Options
combine and come before the first file. `--` ends them and `-` is stdin.
Each input's last line gains an LF if it lacks one. NUL is ordinary data.

It reads everything before writing. If any input fails, sort names it and
stops with status 1 and no output, unlike `cat` and `wc`. Running out of
memory also gives status 1 with no output. Failed output can leave a
partial result. Invalid arguments give status 2.

Text and tables live in the program's own memory, declared to grow to 1 GiB. Each line
costs its length plus eight bytes. Ordering is a merge sort without
recursion. Numeric keys, fields and external merging are not implemented.

[libwat.blocks](LIBWAT.md#local-project-imports) passes 4 KiB blocks by
value, so no pointer into another unit's buffer is kept.

## Standalone grep in 0.9

[grep](../src/grep.tw) prints the lines matching a pattern. It has no
multicall applet. `-v` selects the other lines, `-n` adds line numbers,
`-c` prints a count per input and `-q` prints nothing and stops at the
first match. Options combine and come before the pattern. `--` ends them,
`-` is stdin, and several inputs prefix each line with their name.

The pattern is a POSIX basic regular expression, extended with `-E` or a
fixed string with `-F`. Matching compares bytes as in the C locale, so `.`
is one byte of a UTF-8 character. Binary input is treated as text. A
pattern cannot contain LF.

Groups, repeats up to 255, bracket expressions with ranges and named
classes, and anchors work. Back-references, collating elements and common
extensions such as `\|`, `\+`, `\w` and `\<` are refused with status 2, as
is anything POSIX leaves undefined, such as `a**` or `(|a)`. A pattern is
limited to 1,024 bytes, 512 program nodes and 32 nested groups. Fixed
strings have no such limit.

[regex](../src/regex.tw) returns the compiled program by value. grep runs
all alternatives together and remembers the transitions it has seen, so
time grows with the input and never exponentially with the pattern.
`python tests/grep09.py TWMAKE` compares generated expressions with a
reference matcher, and with `--gnu` also with the host's grep.

Status 0 means a line was selected and 1 none. Status 2 reports a usage
error, failed I/O or exhausted memory, even if other inputs matched. A
failed input is named and the rest continue. Lines completed before the
failure still count. Memory grows with the longest line, not the input.

## Named output in sort and uniq

`sort -o FILE` and `uniq INPUT OUTPUT` share [output](../src/output.tw).
The file may be one of the inputs, under any name or link.

A new file is written directly and removed if that fails. An existing
regular file is rewritten in place, so its links, owner and permissions
stay and a read-only file is refused. The complete result first goes to a
temporary `.twbox-NN` in the directory of the given name. The old contents
are untouched until it is complete. If the final copy then fails, the
temporary file is kept and named as holding the complete result.
Devices and pipes are written directly.

[Private creation](LIBWAT.md#no-follow-metadata-and-private-files)
restricts access at creation time. The writer flushes and rewinds its
own handle and checks the total bytes copied against the file size. A
different file under the same name cannot supply the result. Cleanup
and recovery messages check the name's identity without following links.
A concurrent rename between that check and removal is still possible.

This costs a second write and needs permission to create files in that
directory. Other programs can see the file partly rewritten. Killing the
program can leave a temporary file behind, which later runs skip. Data is
not guaranteed durable after a crash. Name storage grows with the
operands, subject to the host and libwat path limits.

## Standalone uniq in 0.9

[uniq](../src/uniq.tw) writes the first line of each run of equal lines
from one input. `-c` puts the length of the run before it, `-d` keeps only
repeated lines and `-u` only single ones. `-f N` ignores the first N fields
of each line and `-s N` then N bytes when comparing. A field is any spaces
and tabs followed by other bytes. The last line always gets an LF.

Memory follows the longest lines, not the input or the length of a run. If
a read fails, the runs already finished are written and the last is not.

A second operand names the output, which may be the input itself. `-` is
stdout. See [named output](#named-output-in-sort-and-uniq).

uniq, cut and grep share [output staging](../src/staging.tw), a fragment
that each unit includes to work on its own memory.

## Standalone cut in 0.9

[cut](../src/cut.tw) writes chosen parts of every line: bytes with `-b LIST`,
characters with `-c LIST` or fields with `-f LIST`. A list has `N`, `N-`,
`-M` and `N-M` separated by commas or blanks. Order and overlaps in it do
not matter, since parts are written once and in input order.

Fields end at a tab, or at the character given with `-d`. A line without
the delimiter is written whole, or left out with `-s`. The last line always
gets an LF.

A character is a byte with any UTF-8 continuation bytes after it, so `-c`
never splits one and invalid text passes through. GNU 9.7 counts bytes for
`-c` and accepts only a single byte for `-d`. The POSIX option `-n` is not
implemented. Memory follows the longest line.

## Standalone ls in 0.9

[ls](../src/ls.tw) lists files and directories, one name per line, in order
of unsigned byte value. Files named as operands come first.

| Option | Effect |
| --- | --- |
| `-a`, `-A` | Include names starting with a dot, with or without `.` and `..`. |
| `-d` | List a directory itself, not its contents. |
| `-l` | Add mode, size in bytes and modification time. |
| `-R` | List subdirectories too. |
| `-t`, `-S`, `-r` | Newest first, largest first, reverse the order. |
| `-1` | Accepted, since it is always on. |

Times are UTC in ISO form, because the host's time zone is not available.
On Windows the mode shows the type and whether the file is read-only.
Owners, link counts and link targets are not available either. Names are
written as they are, including any control characters.

`-l` marks a symbolic link or Windows reparse point with `l`, even
for a dangling link. `-R` skips these entries and checks ancestor
identities for cycles. Ancestor storage grows with actual depth. These
checks assume a stable directory tree.

A name that cannot be read is reported, the rest is listed and the final
status is 1. Memory follows the largest directory and the names of the
directories still waiting.

## Standalone find in 0.9

[find](../src/find.tw) walks directory trees and prints the paths that
satisfy an expression. It only reads. There is no `-delete` or `-exec`.

    find [PATH...] [EXPRESSION]

| Test or action | True when |
| --- | --- |
| `-name GLOB`, `-path GLOB` | The last component, or the whole path, matches. |
| `-type f`, `d`, `l`, `p`, `c`, `b`, `s` | It is a file, directory, link, pipe, device or socket. |
| `-size [+-]N[ckMG]` | The size, rounded up to 512-byte blocks or the given unit, is N, more (`+`) or less (`-`). |
| `-newer FILE` | It was modified after FILE. |
| `-prune` | Always. Do not descend into this directory. |
| `-print`, `-print0` | Always. Print the path with a newline or a NUL. |
| `-maxdepth N`, `-mindepth N` | Always. Limit the depth for the whole command. |

Tests combine with `!`, `-a` (or nothing), `-o` and parentheses. Without a
print action, every path that satisfies the expression is printed. The path
defaults to `.`. Each directory's names are visited in order of unsigned byte
value, so the output does not depend on the host.

Links are listed and never followed, including operands and Windows
junctions, and including a link written with a trailing separator. Links
inside an operand's path are followed. A directory replaced by a link while
find is running is outside this guarantee.

In a GLOB, `*` and `?` also match a leading dot and `/`, a character is one
UTF-8 character, and an invalid byte stands alone. Case matters on every
host. Classes such as `[[:alpha:]]` are refused.

The whole expression is checked before anything is read. A path that cannot
be read is reported, the rest is visited and the final status is 1. Memory
follows the largest directory and the paths still waiting.

`tests/find09.py TWMAKE` compares it with GNU find on Linux using random
trees and expressions. GNU find also accepts a name that matches byte by
byte, so `??` finds `é` there but not here. It follows a link operand
written with a trailing separator, and refuses a file written that way.

ls and find share [paths.tw](../src/paths.tw) for walking and
[order.tw](../src/order.tw) for sorting.

## Standalone mkdir in 0.9

[mkdir](../src/mkdir.tw) creates each operand as a directory.

    mkdir [-p] DIRECTORY...

With `-p` it also creates missing directories above each operand, and a
directory that already exists is not an error, even through a link or when
another process makes it at the same moment. It tries the whole path first
and steps back only while a parent is missing.

A failure names the path that could not be created. Directories made before
the failure stay, the remaining operands are still tried and the final
status is 1. An invalid command line gives status 2 before anything is
created, except that an operand of 65,535 bytes or more is only noticed when
it is reached. There is no `-m`, since the library cannot set permissions.
New directories get the host's defaults.

## Standalone tail in 0.9

[tail](../src/tail.tw) prints the last ten lines of each input. `-n N`
and `-c N` choose a number of lines or bytes, attached or as the next
argument. `+N` starts from line or byte N instead. The last option wins.
Several inputs get headers as in `head`, and each is counted separately.
An unfinished last line counts as a line and stays unfinished.

Memory grows with the part kept, not the input. If a read fails, tail
names the input, prints none of its last lines and continues with status 1.
Following a growing file is not implemented.

## Standalone tee in 0.9

[tee](../src/tee.tw) copies stdin to stdout and to every named file. Each
file is created or truncated, or extended with `-a`. `--` ends the options,
and `-` is a file with that name, as in POSIX. There is no `-i`.

All arguments are read before any file is opened, so an invalid command
line changes nothing. The names are kept in memory that grows with them.

An output that fails is named once, as in `twbox: NAME: output error`, and
closed. The rest still receive every byte, stdout included, and the final
status is 1. tee stops reading once no output is left. A failed read ends
the copy and keeps what was already written.

## Standalone cp in 0.9

[cp](../src/cp.tw) copies one file to another name, or any number of files
into a directory. `--` ends the options and there are no others. `-` is a
file with that name. It copies contents only, without permissions or times.

[libwat.fs](LIBWAT.md#filesystem) checks the last operand's kind and
builds destination paths using host separator rules. With several
sources or a final slash the destination must be a directory. Two
sources with the same last component overwrite each other in order.

cp reads the first input block before opening the output. It then
compares the two open file identities before truncating a regular
destination. Copying to the same file, including through a hard link,
succeeds without changing it. Distinct files copy even if their bytes
match. The source is read once and the destination is never read.
This is an in-place stream copy. A concurrent path change can still
affect which files get opened.

An unreadable source is reported before its destination is opened. A copy
that fails halfway leaves the part already written. Each failure is named,
the other sources are still copied, and the final status is 1.

## Try it

From the repository root with Node installed, build and run the Wasm version.

```sh
node tools/twbox.js build/twbox --wasm
node runtime/streams.js build/twbox/twbox.wasm echo "Hello from TurboWAT"
node runtime/streams.js build/twbox/twbox.wasm wc -c README.md ROADMAP.md
```

### Cross-build targets

The default build writes source, Wasm, Linux x86-64 ELF and Windows x64
PE. Use a fresh output directory for each build. `--all` adds the seven
standalone commands to the dispatcher. It does not select platforms.

~~~sh
node tools/twbox.js build/elf --target linux --all
node tools/twbox.js build/pe --target windows --linked
node tools/twbox.js build/both --target linux --target windows
node tools/twbox.js build/modules --wasm --linked --all
~~~

Repeat `--target` to combine `linux`, `windows` and `dos`. Use
`--target all` to request all three. `--wasm` skips native generation.
Only a requested native target loads its platform tools. A target
failure names the command and platform on stderr. The builder finishes
the other targets and applets and exits nonzero. A shared source or
Wasm compilation error still stops the build. Files from previous runs
are not removed.

The 8086 near emitter has a known failure on the current dispatcher.
Request DOS explicitly when working on that backend. The DOS measurements
below are historical.

### Independently compiled libwat

The linked build joins only the applets, application helpers and
[import declarations](../src/libwat/stdio-imports.tw) into MAIN.
[WATIO](LIBWAT.md) compiles separately and owns the stream buffer.
Use a native kit on Windows or Linux. Add `--cache DIR` before the
output filename to reuse compiled units in an existing private directory.

~~~powershell
.\tools\join-twbox.ps1 twbox.tw -Linked
.\twmake.exe twbox.exe WATIO=src/libwat/stdio.tw MAIN=twbox.tw
.\twbox.exe wc -c README.md
~~~

~~~sh
/bin/sh tools/join-twbox.sh --linked > twbox.tw
./twmake --make twbox WATIO=src/libwat/stdio.tw MAIN=twbox.tw
./twbox wc -c README.md
~~~

The cross-builder can compile WATIO once per buffer size for the dispatcher and all
seven standalone programs. Omit `--all` for just the dispatcher.
Each .WAS has a .twi sidecar. MAIN.WAS selects the dispatcher and
the other clients use their command names, for example wc.WAS.

~~~sh
node tools/twbox.js build/linked --linked --all
node runtime/streams.js --units build/linked/WATIO.WAS build/linked/MAIN.WAS -- echo Hello
~~~

The builder keeps the library and client Wasm objects and writes closed
Wasm graphs under `linked/<command>/`. Load the remaining units in
dependency order, MAIN last. The linked dispatcher uses 22,887 bytes of
pruned Wasm, 90,987 bytes of Linux ELF and 93,696 bytes of Windows PE.

### Small DOS machines

Linked DOS builds use a 512-byte WATIO workspace. Set `--dos-buffer BYTES`
with `--linked` to choose 61 through 65,536 bytes. This option selects
DOS alone unless you explicitly request additional targets. For example,

~~~sh
node tools/twbox.js build/roomy --linked --target dos --dos-buffer 4096
~~~

The builder compiles the DOS library separately. Saved Wasm, Linux and
Windows builds retain a full raw page. For 8 KiB of stdin with full
transfers, `cat` needs 16 data reads at 512 bytes or two at 4 KiB,
plus an EOF probe. The 512-byte build leaves 48 bytes for library frames
and 128 for client frames, for 688 bytes of guest RAM in total.

| Linked program | DOS process bytes |
| --- | ---: |
| true, false | 4,896 each |
| echo | 10,656 |
| yes | 11,232 |
| cat | 16,000 |
| head | 19,680 |
| wc | 27,568 |
| twbox | 38,688 |

Process bytes include the image without its 32-byte MZ header, the
256-byte PSP, guest RAM and 4 KiB stack. Our [DOS 2 machine](runbooks/86BOX.md)
reported a 23,504-byte largest block at 48 KiB. Assuming unchanged
resident costs, 64 KiB would yield 39,888 bytes, leaving 1,200 bytes
for differences in the DOS environment. [Unicorn tests](../tests/test_twbox.py)
exercise these placements with simulated DOS services. Confirm the actual
free block when booting DOS. The offline DOS kit still uses the single-unit
build below. See the [resource report](LIBWAT.md#cost-and-scope) for other clients.

### Single-unit builds

With a [current Windows kit](DEVELOPMENT.md#native-windows-driver),
PowerShell can join the files in [source order](../src/twbox/sources.txt).
Either native driver can then build the multicall executable with an
empty PATH. The resulting program needs only the Windows system DLLs.

~~~powershell
.\tools\join-twbox.ps1 twbox.tw
.\tw.exe build twbox.tw -o twbox.exe
.\twmake.exe twbox.exe MAIN=twbox.tw
.\twbox.exe echo Hello
~~~

Libraries can also [import these
services independently](DEVELOPMENT.md#linking-platform-services). The native in-memory
runner and import-free builds use the numeric interface. Use the multicall
program for `true` and `false` exit statuses or the standalone cross-builds below.

On Linux x86-64 use [native TWMAKE](design/HOSTS.md#native-twmake-on-linux-x86-64).
The join script uses only shell builtins. Add `--cache DIR` after
`--make` to use a private cache directory.

~~~sh
/bin/sh tools/join-twbox.sh > twbox.tw
./twmake --make twbox MAIN=twbox.tw
./twbox wc -c README.md
~~~

For DOS, put the joined source in BOX.TW and a single line `BOX` in
BOX.LST. Use a writable directory with the current AWC.EXE, AWC.BIN
and AWS.EXE from `node tw.js dos`. Run each command only on success
of the previous one and use fresh output names.

~~~bat
AWC < BOX.TW > BOX.WAS
AWS < BOX.LST > BOX.EXE
BOX echo hello
~~~

AWS links one trusted two-page Wasm unit. It checks import names and
the two-offset area32 calling convention. Raw Wasm lacks the original
parameter types. Use trusted service declarations. This kit can build
the application offline. Building AWS itself still uses the cross-kit.

The Node cross-builder runs the TurboWAT emitters without GNU tools. To assemble independent reference images,
configure [GNU ELF binutils](DEVELOPMENT.md) and add `--reference` to
the command below with a different destination directory.

```sh
node tools/twbox.js build/twbox --all
build/twbox/twbox cat README.md | build/twbox/twbox wc -c
build/twbox/yes hello | build/twbox/head -n 3
```

On Windows x64 use the PE executables in the `windows` subdirectory.
Only explicit DOS builds write .exe files in the parent directory. Run the
following from the repository root in PowerShell after building.

```powershell
.\build\twbox\windows\twbox.exe wc -l README.md ROADMAP.md
.\build\twbox\windows\head.exe -n 3 README.md
```

Copy `TWBOX.EXE` to DOS and use a lowercase command name,
for example `TWBOX head -n 3 INPUT.TXT`. Keep the build directory
off PATH. Its standalone programs share names with system commands.
Omit `--all` for just the multicall build. The builder also writes the
combined .tw source for each application.

## Command and size matrix

Sizes are historical measurements from the default cross-build before UTF-8 support. Each row uses the same TurboWAT source for all
four targets. Only selected command files are included in standalone
builds. Every I/O client includes all of WATIO, including unused exports.

| Command | Supported behaviour | Wasm | DOS MZ | Linux x86-64 ELF | Windows x64 PE |
| --- | --- | ---: | ---: | ---: | ---: |
| twbox | Select by exact, case-sensitive name | 15,515 | 33,024 | 59,636 | 61,952 |
| true | Exit 0 | 100 | 608 | 626 | 3,072 |
| false | Exit 1 | 100 | 608 | 626 | 3,072 |
| echo | Literal arguments separated by spaces, trailing LF | 7,522 | 15,856 | 28,758 | 31,232 |
| yes | Repeat a line, default y | 7,812 | 16,416 | 29,860 | 32,256 |
| cat | Concatenate inputs byte-for-byte | 7,920 | 16,640 | 30,261 | 32,768 |
| head | First ten lines or `-n N` for 0 through 2147483647 | 8,853 | 18,640 | 34,038 | 36,352 |
| wc | `-l`, `-w`, `-m`, `-c` or combinations. Default `-lwc` | 11,061 | 24,352 | 42,465 | 45,056 |

## Input operands

`cat`, `head` and `wc` accept files in order. With no operands they read
stdin. An explicit `-` also reads stdin. Use `--` before a filename
starting with a dash. Options precede the first file. TWBox does no
wildcard expansion. A failed input produces a diagnostic naming the
operand and processing continues. A failed output stops the command.

```sh
twbox cat first.txt - last.txt
twbox head -n 2 "two words.txt" another.txt
twbox wc -lc -- -draft.txt final.txt
```

Head restarts its line count for each input and prints headers when
given several operands. It can consume the rest of its last input
block on a single input. With several operands it reads stdin a byte
at a time to preserve the next line for a later `-`.

Use `wc -m` for Unicode scalar counts and `wc -c` for bytes. When
combined, columns appear in line, word, scalar, byte order. Combining
marks count separately. Only `-m` requires valid UTF-8. On invalid or
truncated input, wc reports the operand on stderr, omits its row and
continues with the next file. The final status indicates failure.

Bytes 9 through 13 plus space separate words. LF alone counts as a line.
NUL is data. Counts use signed 64-bit arithmetic. With several operands
wc prints a total and pads each count to at least seven columns. It
also pads multiple counts on implicit stdin. Echo and yes treat
option-looking arguments literally. DOS quoting groups spaces and tabs
inside double quotes and removes the quotes. Linux receives argv bytes.
The Node host encodes its string arguments as UTF-8. Windows uses
`CommandLineToArgvW` and converts arguments to UTF-8. It converts paths
back to UTF-16 for `CreateFileW`. Redirected output preserves all bytes
including NUL, CR and LF. Console output uses `WriteConsoleW` for valid
UTF-8 chunks and falls back to byte writes for other chunks. A UTF-8
sequence split across reads can therefore display incorrectly on a
console using a different code page.

Status 2 indicates invalid arguments or a missing command. Stream errors
produce status 1. Diagnostics go to stderr. Linux inherits SIGPIPE so
a consumer such as head can close a pipeline normally.

## Memory and interfaces

The [builder](../tools/twbox.js) uses one or two framed units. Calls to `platform.arg`, `read`, `write` and `error` pass a raw
offset and capacity or length. The lower page holds call frames, including
the area32 input and output records. The upper page holds raw data.
The [matcher](../src/twbox/support.tw) compares raw arguments with borrowed
byte strings. No raw address is promoted to a typed borrow.

[File services](../src/libwat/files.tw) use the same area32 convention.
`more()` tests for a remaining argument without advancing the cursor.
`open(p,n)` opens a read-only path with a trailing NUL beyond its n
bytes. A nonnegative result is an owned handle, including zero.
`readFile(p,n,handle)` returns bytes read or zero at EOF. `close(handle)`
releases the handle. Negative results indicate errors. The
[input helpers](../src/libwat/stdio.tw) close each owned input even
on early completion and output failure. They never close borrowed stdin.

[Writable handles](LIBWAT.md#writable-files) add `create(p,n,append)`
and `putFile(p,n,handle)` to the modern adapters. The append flag is
zero or one. The latter call returns the byte count for one transfer.
Linux uses O_APPEND. Windows requests
[FILE_APPEND_DATA](https://learn.microsoft.com/en-us/windows/win32/fileio/file-access-rights-constants)
with [OPEN_ALWAYS](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)
for append. The Wasm host supplies output access explicitly.

[cat](../src/twbox/cat.tw) calls the typed WATIO wrappers. `openInput`
returns a handle or an open error. `readChunk` returns an optional byte
count so EOF remains distinct from a failed read. `writeChunk` delegates
short writes to `writeAll`. After acquisition, `errdefer` releases the
handle on a transfer failure while preserving the original error. On
success the caller runs `closeInput` explicitly to report close failures.
A failed output stops the command. An input error allows the next operand.

The Node CLI allows read access to paths supplied as arguments. Embedded
callers get no file access by default. To opt in, supply `io.open(path)`
alongside the stream callbacks. It receives a Buffer and returns a file
with synchronous `read(buffer)` and `close()` methods, or null on failure.
The host releases outstanding handles when the instance exits or traps.
Native executables use the process's normal file permissions.

TWBox holds one path at the top of the workspace. It reserves one NUL
byte and at least 60 bytes below the path for three counts. A fourth column flushes the first three before reusing that space. This
leaves up to 451 path bytes at 512 bytes or 65,475 at 64 KiB, subject to host and filesystem limits.
Input blocks use up to 4 KiB of the remaining space. [writeAll](../src/libwat/stdio.tw) handles short
writes and rejects zero progress. Yes batches repeated lines and needs its
entire output line, including LF, to fit in the workspace. Individual arguments
must fit in the workspace and the host's command line. DOS has a much
shorter PSP command tail. These commands use no scratch files.

The [Wasm](../runtime/streams.js), [Linux](../compiler/backend/app64.tw),
[Windows](../compiler/backend/win64.tw) and
[DOS](../compiler/backend/streams86.tw) adapters use two 64 KiB pages
for the unit that calls platform services. The linked client adds one
frame page. Including the PSP and 4 KiB stack and excluding its 32-byte
MZ header, TWBOX.EXE reserves 168,416 bytes in the single-unit build.
Linked DOS builds use the smaller physical allocations described above.

The single-unit Windows adapter allocates 262,208 bytes for two guest pages,
a 65,536-unit UTF-16 scratch buffer and 64 bytes of state. A separate
native table starts at 16 entries on first open and grows as needed.
The guest uses nonnegative indices. Closing frees an index for reuse.
The executable imports only KERNEL32 and SHELL32. [WIN](../compiler/backend/win64.tw)
packages the same x86-64 object used on Linux with a different host adapter.
The [Windows assembly reference](../runtime/streams-win64.s) remains a
byte-for-byte check. The [Linux reference](../runtime/streams64.s)
has extra ELF section metadata and a different displacement to guest
memory. The [DOS reference](../runtime/dos/streams86.s) pads the last
paragraph with NOPs where AWS writes zeros.

## Verification

```sh
node --test tests/twbox.test.js
python -m pytest -q tests/test_twbox.py -k "not dos" -m "not binutils"
python3 tests/twbox_reference.py build/twbox /path/to/toybox
```

Omit `-m "not binutils"` to compare the x64 reference adapters when GNU ELF tools are configured.

The last command uses Linux and the `--all` build. The comparison used
Ubuntu Toybox 0.8.9+dfsg-1.1ubuntu2 with LC_ALL=C. Twenty-four complete
cases compare stdout, stderr and exit status. Two yes cases compare
8,192-byte prefixes. The suite exercises both invocation styles.

To compare Windows builds with the same cases, append
`--save build/twbox/reference.json` to the Linux comparison command.
Then run the following on Windows. The saved file contains exit codes
and digests of the reference streams so binary pipes stay local to each OS.

```powershell
python tests/twbox_reference.py build/twbox build/twbox/reference.json --windows
```

Run `python -m pytest tests/test_twbox.py -k dos` for the separate DOS checks.
DOS tests run generated MZ images under Unicorn with short transfers,
handle errors and command tails. A DOSBox-X rehearsal opened a file by name, copied 2,367,000
binary bytes unchanged and counted the same number with `wc -c`.
