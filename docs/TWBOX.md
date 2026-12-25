# TWBox

TWBox is a small suite of file and stream commands written in TurboWAT.
One [dispatcher](../src/twbox/main.tw) takes the command as its first
argument. Standalone builds call the selected command directly.

## Try it

From the repository root with Node installed, build and run the Wasm version.

```sh
node tools/twbox.js build/twbox --wasm
node runtime/streams.js build/twbox/twbox.wasm echo "Hello from TurboWAT"
node runtime/streams.js build/twbox/twbox.wasm wc -c README.md ROADMAP.md
```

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

The cross-builder can compile WATIO once for the dispatcher and all
seven standalone programs. Omit `--all` for just the dispatcher.
Each .WAS has a .twi sidecar. MAIN.WAS selects the dispatcher and
the other clients use their command names, for example wc.WAS.

~~~sh
node tools/twbox.js build/linked --linked --all
node runtime/streams.js --units build/linked/WATIO.WAS build/linked/MAIN.WAS -- echo Hello
~~~

The builder keeps the 5,199-byte library and 10,557-byte client Wasm
objects and writes closed Wasm graphs under `linked/<command>/`. Load
the remaining units in dependency order, MAIN last. The pruned dispatcher
uses 15,589 bytes of Wasm. Its DOS, Linux and Windows images are 33,504,
63,072 and 65,536 bytes respectively. The two units declare three pages
(192 KiB). The DOS cross-linker reserves 48 bytes for WATIO frames,
65,536 for the raw buffer and 128 for the client frames. Including the
4,096-byte stack, the DOS load image without its 32-byte MZ header
and the 256-byte PSP, the dispatcher needs 103,536 bytes before DOS
and other resident software. The [resource report](LIBWAT.md#cost-and-scope)
covers other clients. Linked standalone echo takes 5,696 bytes on DOS,
9,806 bytes on Linux and 11,776 on Windows.
The offline DOS kit still uses the single-unit build below.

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

For all four targets together, the Node cross-builder runs the TurboWAT
emitters without GNU tools. To assemble independent reference images,
configure [GNU ELF binutils](DEVELOPMENT.md) and add `--reference` to
the command below with a different destination directory.

```sh
node tools/twbox.js build/twbox --all
build/twbox/twbox cat README.md | build/twbox/twbox wc -c
build/twbox/yes hello | build/twbox/head -n 3
```

On Windows x64 use the PE executables in the `windows` subdirectory.
The .exe files one directory above them are DOS programs. Run the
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

Sizes are bytes from the default cross-build on zero-gravitas. Each row uses the same TurboWAT source for all
four targets. Only selected command files are included in standalone
builds. Every I/O client includes all of WATIO, including unused exports.

| Command | Supported behaviour | Wasm | DOS MZ | Linux x86-64 ELF | Windows x64 PE |
| --- | --- | ---: | ---: | ---: | ---: |
| twbox | Select by exact, case-sensitive name | 15,415 | 32,816 | 59,342 | 61,952 |
| true | Exit 0 | 100 | 608 | 626 | 3,072 |
| false | Exit 1 | 100 | 608 | 626 | 3,072 |
| echo | Literal arguments separated by spaces, trailing LF | 7,434 | 15,680 | 28,498 | 30,720 |
| yes | Repeat a line, default y | 7,712 | 16,224 | 29,566 | 32,256 |
| cat | Concatenate inputs byte-for-byte | 7,832 | 16,480 | 30,001 | 32,256 |
| head | First ten lines or `-n N` for 0 through 2147483647 | 8,765 | 18,464 | 33,778 | 36,352 |
| wc | `-l`, `-w`, `-c`, combinations or all three by default | 10,973 | 24,192 | 42,205 | 44,544 |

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

The Node CLI allows read access to paths supplied as arguments. Embedded
callers get no file access by default. To opt in, supply `io.open(path)`
alongside the stream callbacks. It receives a Buffer and returns a file
with synchronous `read(buffer)` and `close()` methods, or null on failure.
The host releases outstanding handles when the instance exits or traps.
Native executables use the process's normal file permissions.

TWBox holds one path at the top of the raw page. It reserves one NUL
byte and at least 60 bytes below the path for a row of counts. This
leaves up to 65,475 path bytes, subject to host and filesystem limits.
Input blocks use up to 4 KiB of the remaining space. [writeAll](../src/libwat/stdio.tw) handles short
writes and rejects zero progress. Yes batches repeated lines and needs its
entire output line, including LF, to fit in 64 KiB. Individual arguments
must fit in the raw page and the host's command line. DOS has a much
shorter PSP command tail. These commands use no scratch files.

The [Wasm](../runtime/streams.js), [Linux](../compiler/backend/app64.tw),
[Windows](../compiler/backend/win64.tw) and
[DOS](../compiler/backend/streams86.tw) adapters use two 64 KiB pages
for the unit that calls platform services. The linked client adds one
frame page. Including the PSP and 4 KiB stack and excluding its 32-byte
MZ header, TWBOX.EXE reserves 168,208 bytes in the single-unit build
and 234,432 bytes in the linked build.
This is an allocation budget. Peak live frame usage and Linux process
RSS are separate measurements. Running these applications on the 48 KiB
recovery PC needs a smaller application memory model.

The single-unit Windows adapter allocates 262,208 bytes for two guest pages,
a 65,536-unit UTF-16 scratch buffer and 64 bytes of state. Its single
owned file handle stays in native memory. The guest uses token zero.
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
python -m pytest -q tests/test_twbox.py
python3 tests/twbox_reference.py build/twbox /path/to/toybox
```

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

DOS tests run generated MZ images under Unicorn with short transfers,
handle errors and command tails. A DOSBox-X rehearsal opened a file by name, copied 2,367,000
binary bytes unchanged and counted the same number with `wc -c`.
