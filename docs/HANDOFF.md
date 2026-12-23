# Where things stand after E60

[E60](experiments/E60.md) builds the streaming DOS frontend as five separate units. Follow the [recovery runbook](runbooks/RECOVERY.md) for tests, disk manifests, verification and troubleshooting. The [86Box runbook](runbooks/86BOX.md) covers accelerated runs. Use GEN for the split compiler, AWN for the near linker and AWL for segmented applications. E58 remains the Linux cross-build baseline.

[E59](experiments/E59.md) experiments with independent byte views. Run `node tools/view59.js <tests/fixtures/views59.tw >build/views.wasm` in a shell with binary redirection. The checked recovery kits below still use E58.

[E58](experiments/E58.md) recovers the checked application compilers with the E50 seeds. Stage the kits with `uv run --locked python tools/build58.py`. Use `recover58` for DOS and `recover58-linux` for Linux. DENSE and NEWE load the same recovered TWE.BIN. Use DENSE for AWC and NEWE for the other DOS builds. Checked byte views currently use a fixed base and the single-module emitters.

[E50](experiments/E50.md) rehearses DOS recovery and Linux cross-compilation on a 48 KiB DOS 2 PC. Run `uv run --locked python tools/build50.py` to stage the two disk pairs. Keep their B disks separate. Use the verification scripts on the extracted programs, and keep the host references off the guest disks.

[E49](experiments/E49.md) adds incremental MKWAT on DOS and Linux. Run `uv run --locked python tools/build49.py`. Regenerate the batch or shell script for each build. Clear generated .C49 snapshots after changing compilers.

[E48](experiments/E48.md) selects precompiled Wasm library members on DOS and Linux. Run `uv run --locked python tools/build48.py`. E48 MKWAT invokes AWS before AWL. The last project entry is the application. Keep library members in the working directory.

[E47](experiments/E47.md) links 8086 applications across code segments. Run `uv run --locked python tools/build47.py`. Pair the segmented AWL and AWP with their matching BINs. The 48 KiB DOS 2 PC built the example and the 256 KiB XT ran it. E45 still provides compact near calls.

[E46](experiments/E46.md) links and packages Linux x86-64 programs past 64 KiB. Run `uv run --locked python tools/build46.py`. The example produces a 162,914-byte ELF. AWL requires O_TMPFILE support in /tmp.

[E45](experiments/E45.md) crosses function index 127 and supports 253 slots including imports. Run `uv run --locked python tools/build45.py`. The 48 KiB PC built the example, and the XT and Linux printed `A`. Keep the AWC loader paired with its BIN.

[E44](experiments/E44.md) packs function names and imports. Run `uv run --locked python tools/build44.py` for a 126-function library and the matching AWC and AWL tools. The 48 KiB DOS PC built it. The XT and Linux ran it.

[E43](experiments/E43.md) adds named library exports on DOS and Linux. Build with `uv run --locked python tools/build43.py`. Use AWL with dependencies first and a unary run export in the last unit. The 48 KiB DOS 2 PC still builds the example.

[E42](experiments/E42.md) reads objects directly with AWL. Run `uv run --locked python tools/build42.py`. Use PROJECT.LST in the working directory with the matching MKWAT and AWL.

[E41](experiments/E41.md) adds MKWAT and AWL. Run `uv run --locked python tools/build41.py` to stage a multi-unit DOS and Linux build. The compiler still sees up to 48 functions and imports at once. AWL resolves earlier units and reuses that space. Use the E40 single-file path for ordinary applications.

[E40](experiments/E40.md) lets a program use arguments, input and output together. Run `uv run --locked python tools/build40.py` for TAG and the matching tools. Import declarations now share space for external names. The DOS compiler has 17 bytes left in its code slot.

[E39](experiments/E39.md) introduces libwat.args. Run `uv run --locked python tools/build39.py` for a complete GREET.TW and matching DOS and Linux application tools. Use the emitter and packager from the same build.

[E38](experiments/E38.md) adds direct imports to the Node frontend, DOS AWC and Linux awc64. The menu compiles unchanged on all three. The frozen E05 seed, browser demo and original TWC remain import-free.

The frontend in [module.tw](../src/frontend/module.tw) can compile its own source. The decoder in [decode.tw](../src/backend/decode.tw) can inspect the resulting module and its own binary. Both use the same 28 Wasm opcodes.

[emit86.tw](../src/backend/emit86.tw) emits baseline, compact, dense and optimized 8086 images. [pack86.tw](../src/backend/pack86.tw) wraps a trusted filter in a DOS executable. Run `node tools/build11.js -Oz` to build the [dense toolchain](design/E13.md) from the saved Wasm frontend. Its three executables total 32,768 bytes.

The original three modes reproduced the toolchain and ran the rebuilt tools on the [emulated XT](experiments/E14.md). The dense run finished in 306.59 guest seconds including disk I/O. [back.c](../seed/back.c) remains the independent reference and supplies the segmented mode.

The standard tools scan forward but retain both buffers in memory. In the [E15 probe](experiments/E15.md), every dense filter ran with only 32 KiB of data mapped in Unicorn, given exact input and output sizes. Code and stack were separate. DOS still reserves 128 KiB of linear memory.

The [E16 experimental filters](design/E16.md) read known-length input through a fixed window on Node and DOS. With 31-byte reads under DOS, the pipeline built an ordinary compiler that reproduced the saved Wasm frontend. These DOS builds still keep output in memory.

The [E17 Node experiment](experiments/E17.md) also moves output to disk. With 512-byte blocks the frontend uses 3,880 bytes for its planned workspace and explicit buffers, including 181 bytes for the final Wasm prefix. The Wasm allocation remains 128 KiB. Prefer direct patches on seekable output.

The [E18 DOS loaders](experiments/E18.md) bring both input and output buffering to the 8086. Six generations reproduced all three raw filters, ending with two 4 KiB data runs. The original E18 DOS process reserved up to 24,336 bytes before OS and environment costs. Use `uv run --locked python tools/build18.py` to prepare a trusted DOS directory with the experimental loaders, matching binaries, prepared sources and REBUILD.BAT. The loaders stay fixed across rebuilds.

The [E19 XT trials](experiments/E19.md) completed a rebuild and ran the rebuilt filters with 176 KiB of conventional memory on a single 360 KiB FreeDOS floppy. All nine output files matched at each of three successful RAM settings. Allow roughly 15 minutes of guest time including the final compiler build. The 160 KiB guest stopped while loading the shell.

The [E20 compiler loader](experiments/E20.md) selects scratch storage from the reported DOS version. It now reserves 24,432 bytes including code, data, stack and PSP. Both paths have emulator coverage.

[The E21 trials](experiments/E21.md) booted MS-DOS 2.00 in 86Box. The standard loader passed on a 64 KiB XT. A 17 KiB code slot reduced TWC to 23,408 bytes and allowed the full rebuild on a 48 KiB IBM PC. Check the 590 bytes of remaining code space when changing the compiler.

[E23](design/E23.md) extends the [x86-64 emitter](../src/backend/emit64.tw) to the bootstrap profile. The native frontend and emitter reproduce five tools on Linux. The guarded DOS cross-build produces the same 20,660-byte frontend and 12,994-byte emitter. The raw images require a System V caller. [E24](design/E24.md) supplies that caller and the Linux ELF headers. Run `node tools/build24.js` for standalone x86-64 Linux tools. All three tools and the uppercase example reproduce byte for byte across two native rebuilds.

[E25](experiments/E25.md) built the Linux tools and example on a booted 48 KiB PC. The 16 output checks passed, and all four Linux files reproduced on x86-64. [E26](experiments/E26.md) measures execution on the 640 KiB XT. Compact took 8–11 times as long as Watcom C with 32-bit variables on the four kernels. Use the raw BIOS ticks and keep the calls example unchanged as a baseline.

[E27](experiments/E27.md) adds opt-in `-O2` arithmetic optimization. The calls example took 32% less time than compact on the XT.

[E28](experiments/E28.md) keeps one operand in DX:AX and addresses arguments in place. All four kernels took 11–35% less time than E27 on the emulated XT.

[E29](experiments/E29.md) uses an ES prefix for page-one byte accesses in `-O2`. Sort took 19.1% less time and sieve 5.2% less than E28.

[E30](experiments/E30.md) emits literal byte stores directly and reduced sieve time by 10.9%.

[E31](experiments/E31.md) branches on comparison flags for immediate if and loop tests in `-O2`.

[E32](experiments/E32.md) uses BP-relative local operands for addition and subtraction. The streaming emitter has 781 bytes free in its 16 KiB code slot. Compiling the resident emitter source in the E15 packed replay leaves 216 data bytes free. Keep the small rebuild on `-Oz`. Use the additional TWE2.EXE loader for optimized output from that same dense emitter.

[E33](experiments/E33.md) measured unchecked 8086 emission. Keep normal builds checked. The optional TWU emitter requires `-O2 --unchecked` and assumes every effective address is valid. Use `node tools/build33.js` to build it separately.

[E34](experiments/E34.md) stages a two-drive DOS workstation with `uv run --locked python tools/build34.py`. Keep B: current for scratch files. The TW loaders use seed binaries on A: and the NEW loaders run rebuilt binaries from the current directory. The 48 KiB PC reproduced all nine files with 184 KiB free on B:.

[E35](experiments/E35.md) adds a separate DOS application path for precompiled Wasm with one `platform.write` import. The streaming AWE and AWP tools fit the E34 memory budget. The produced EXE reserves both Wasm pages and a 16 KiB stack. The standard self-hosted frontend and filter tools still use the import-free profile.

[E36](experiments/E36.md) extends the application path with standard input. Use the matching AWE and AWP pair for read, write or both. DOS console input is line oriented. Individual key events and screen drawing remain open.

[E37](experiments/E37.md) translates the E36 Wasm files to standalone Linux x86-64 programs. Use `awe64` and `awp64` for applications with read or write imports. Keep `twe64` and `twp64` for import-free filters. The application tools themselves are ordinary filters.

The earlier timing work measured a different workload. In the [86Box benchmark](experiments/E07.6.md), the dense frontend took about 2.5% longer than compact to compile itself on an emulated XT, excluding disk I/O. Its DOS executable is about half the size. Physical hardware timing is still an open question.

The [development guide](DEVELOPMENT.md) covers reproducible tests. The release tags preserve the original snapshots. The license and any public release remain Arthur’s decisions.
