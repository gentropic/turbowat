# TWBox

TWBox is a small suite of standard-stream commands written in TurboWAT.
One [dispatcher](../src/twbox/main.tw) takes the command as its first
argument. Standalone builds call the selected command directly.

## Try it

From the repository root with Node installed, build and run the Wasm version.

```sh
node tools/twbox.js build/twbox --wasm
node runtime/streams.js build/twbox/twbox.wasm echo "Hello from TurboWAT"
node runtime/streams.js build/twbox/twbox.wasm wc -c < README.md
```

For the native builds, configure GNU ELF binutils as described in
[Development](DEVELOPMENT.md). The builder uses AS and LD to assemble
the platform adapters. The applications themselves need no Node or libc.

```sh
node tools/twbox.js build/twbox --all
build/twbox/twbox cat < README.md | build/twbox/twbox wc -c
build/twbox/yes hello | build/twbox/head -n 3
```

Copy `TWBOX.EXE` to DOS and use a lowercase command name,
for example `TWBOX head -n 3 < INPUT.TXT`. Keep the build directory
off PATH. Its standalone programs share names with system commands.
Omit `--all` for just the multicall build. The builder also writes the
combined .tw source for each application.

## Command and size matrix

Sizes are bytes from the first native build on zero-gravitas. ELF layout
can vary with binutils. Each row uses the same TurboWAT source for all
three targets. Only selected command files are included in standalone
builds. Shared library functions within a selected file may remain.

| Command | Supported behaviour | Wasm | DOS MZ | Linux x86-64 ELF |
| --- | --- | ---: | ---: | ---: |
| twbox | Select by exact, case-sensitive name | 5,580 | 12,880 | 19,928 |
| true | Exit 0 | 100 | 496 | 792 |
| false | Exit 1 | 100 | 496 | 792 |
| echo | Literal arguments separated by spaces, trailing LF | 1,478 | 3,728 | 5,664 |
| yes | Repeat a line, default y | 1,551 | 3,888 | 5,840 |
| cat | Copy stdin byte-for-byte | 1,395 | 3,520 | 5,360 |
| head | First ten lines or `-n N` for 0 through 2147483647 | 2,043 | 4,864 | 7,648 |
| wc | `-l`, `-w`, `-c`, combinations or all three by default | 3,290 | 8,464 | 11,856 |

No filenames, option terminator, shell expansion or Unicode word rules
yet. Bytes 9 through 13 plus space separate words. LF alone counts
as a line. NUL is data. Counts use signed 64-bit arithmetic. One count
prints without padding. Multiple counts use a minimum width of seven.
Head can consume the rest of its last input block. Echo and yes treat
option-looking arguments literally. DOS quoting groups spaces and tabs
inside double quotes and removes the quotes. Linux receives argv bytes.
The Node host encodes its string arguments as UTF-8.

Status 2 indicates invalid arguments or a missing command. Stream errors
produce status 1. Diagnostics go to stderr. Linux inherits SIGPIPE so
a consumer such as head can close a pipeline normally.

## Memory and interfaces

The [builder](../tools/twbox.js) compiles a single `frames area32 auto`
unit. Calls to `platform.arg`, `read`, `write` and `error` pass a raw
offset and capacity or length. The lower page holds call frames, including
the area32 input and output records. The upper page holds raw data.
The [matcher](../src/libwat/match.tw) compares raw arguments with borrowed
byte strings. No raw address is promoted to a typed borrow.

Input uses 4 KiB blocks. [writeAll](../src/libwat/streams.tw) handles short
writes and rejects zero progress. Yes batches repeated lines and needs its
entire output line, including LF, to fit in 64 KiB. Individual arguments
must fit in the raw page and the host's command line. DOS has a much
shorter PSP command tail. These commands use no scratch files.

The [Wasm](../runtime/streams.js), [Linux](../runtime/streams64.s) and
[DOS](../runtime/dos/streams86.s) adapters target two 64 KiB pages.
The DOS executable also reserves a 4 KiB stack. Including the PSP and
excluding its 32-byte MZ header, TWBOX.EXE reserves 148,272 bytes.
This is an allocation budget. Peak live frame usage and Linux process
RSS are separate measurements. Running these applications on the 48 KiB
recovery PC needs a smaller application memory model.

## Verification

```sh
node --test tests/twbox.test.js
python -m pytest -q tests/test_twbox.py
python3 tests/twbox_reference.py build/twbox /path/to/toybox
```

The last command uses Linux and the `--all` build. The comparison used
Ubuntu Toybox 0.8.9+dfsg-1.1ubuntu2 with LC_ALL=C. Sixteen complete
cases compare stdout, stderr and exit status. Two yes cases compare
8,192-byte prefixes. The suite exercises both invocation styles.
DOS tests run generated MZ images under Unicorn with short transfers,
handle errors and command tails. A DOSBox-X rehearsal copied 2,367,000
binary bytes unchanged and counted the same number with `wc -c`.
