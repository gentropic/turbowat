# Roadmap

The [first seven experiments](docs/HISTORY.md) established a self-reproducing frontend, native x86 targets and a Wasm decoder written in TurboWAT. The next question is how much of the native backend we can move into TurboWAT without losing the small-host properties.

## E08 · First native emitter

The first [8086 emitter](src/backend/emit86.tw) handled one straight-line i32 function. The [E08 results](docs/design/E08.md) include byte comparisons with the C backend and an emulated XT run.

## E09 · Checked memory and structured control

The [E09 emitter](docs/design/E09.md) compiled and ran the sum loop on an emulated XT. Its branch storage is bounded at eight bytes per control level. Memory tests cover both pages and traps.

## E10 · Multiple functions and direct calls

The [E10 emitter](docs/design/E10.md) translates the frontend, decoder and itself. The emulated XT reproduced the native emitter body. The baseline build uses no C backend.

## E11 · Rebuild the baseline DOS tools

The [E11 packager](docs/design/E11.md) writes complete DOS executables. The compiler, emitter and packager can rebuild all three tools from source on DOS and run the second generation.

## E12 · Selectable compact emission

The [E12 emitter](docs/design/E12.md) matches `86c` and saves 944 bytes across the E12 DOS executables. Both modes reproduce the tools under DOSBox.

## E13 · Dense emission

The [dense build](docs/design/E13.md) matches `86d` and fits all three executables in 31,808 bytes. It shares arithmetic and memory routines across functions and keeps the single-pass reader.

## E14 · Compare the complete XT bootstrap

All three modes rebuilt and ran on the [emulated XT](docs/experiments/E14.md). Dense used the least disk space and stack and finished in about 307 guest seconds. These are single-run observations.

## E15 · Memory accounting and language growth

[Access traces and guarded replays](docs/experiments/E15.md) show that the dense build stages fit within 32 KiB of guest data for the measured files when their exact sizes are known. The [resource model](docs/design/E15.md) separates file buffering from the storage needed for names, types, imported interfaces and diagnostics. Review both costs whenever the language changes. Preserve the small bootstrap subset for recovery.

## E16 · Refillable input

[Experimental Node and DOS filters](docs/design/E16.md) read known-length files through a fixed window. The frontend also retains 32 bytes of history. The three tools reproduce the resident compiler with a 31-byte input window. Output still needs a contiguous buffer.

## E17 · Output and fixups

The [file-backed Node experiment](docs/experiments/E17.md) spools frontend bodies, patches seekable machine code and packages executables sequentially. With 512-byte blocks the largest explicit workspace and buffers total 3,880 bytes. Direct patching required fewer writes to earlier positions than replaying a separate log.

## E18 · Constrained rebuild

[Six generations](docs/experiments/E18.md) reproduced the dense filters under progressively smaller data limits down to 4 KiB. The largest DOS program reserved 24,336 bytes including its code slot, loader, stack and PSP. The OS and environment require additional memory.

## E19 · Whole-machine XT rebuild

The [single-floppy experiment](docs/experiments/E19.md) passed at 176, 192 and 256 KiB. The 160 KiB guest stopped in FreeCOM before the batch. Rebuilding the tools took about ten guest minutes and the complete run left 12 KiB on the floppy.

## E20 · DOS runtime detection

[One compiler loader](docs/experiments/E20.md) uses a fresh scratch directory on DOS 2 and exclusive file creation on DOS 3 and later.

## E21 · MS-DOS 2.00

[The full rebuild](docs/experiments/E21.md) passed on a 64 KiB XT and a 48 KiB PC in 86Box. The PC used a 17 KiB compiler code slot. Both runs kept 4 KiB of data and verified nine files.

## E22 · First x86-64 emitter

[The TurboWAT emitter](docs/design/E22.md) produces raw x86-64 arithmetic functions. The 8086 cross-build fits the guarded 4 KiB data budget. Native Linux calls match Wasm.

## E23 · Rebuild the tools on x86-64

[The native frontend and emitter](docs/design/E23.md) reproduce five x86-64 tool images. The guarded 8086 cross-build generates identical frontend and emitter images with 4 KiB of data.

## E24 · Standalone Linux filters

[Three Linux x86-64 executables](docs/design/E24.md) reproduce themselves and an uppercase filter using only the previous generation and sources.

## E25 · Cross-compile from DOS to Linux

[The 48 KiB PC](docs/experiments/E25.md) built the Linux tools and example on one floppy. Those binaries rebuilt themselves on Linux.

## E26 · Time generated programs on the XT

[Four execution benchmarks](docs/experiments/E26.md) compare three TurboWAT modes with Open Watcom C and handwritten 8086. Compact won or tied among TurboWAT modes.

## E27 · Arithmetic optimization

[The new 8086 mode](docs/experiments/E27.md) folds constants and uses immediate arithmetic and repeated doubling. The dense build still reproduces on 48 KiB.

## E28 · One operand in registers

[Keeping the top result in DX:AX](docs/experiments/E28.md) and using argument slots directly reduced execution time across all four XT benchmarks. The dense DOS executables total exactly 32 KiB.

## E29 · Checked byte accesses

[Byte loads and stores](docs/experiments/E29.md) avoid saving DS and reuse DX:AX in `-O2`.

## E30 · Literal byte stores

[Direct immediate stores](docs/experiments/E30.md) remove 48,480 bytes of stack traffic per sieve run.

## E31 · Direct conditional branches

[Branching on comparison flags](docs/experiments/E31.md) saves 15 bytes per fused test.

## E32 · Arithmetic with locals

[Direct local operands](docs/experiments/E32.md) reduce code size in all four XT kernels.

## E33 · Bounds check costs

[Paired XT measurements](docs/experiments/E33.md) found a small speedup for upper-page scratch buffers and none on the original kernels. Keep the checked emitter as the default.

## E34 · Two floppy drives

The [48 KiB DOS workstation](docs/experiments/E34.md) keeps the system and seed tools on A: and rebuilds on B:. All nine outputs matched and the system disk stayed unchanged.

## E35 · Print from a precompiled Wasm program

The [application emitter and packager](docs/experiments/E35.md) bind `platform.write` on DOS. The 48 KiB PC compiled a WABT-built module without its source. The resulting EXE printed across the 64 KiB boundary on a 176 KiB XT.

## E36 · Interactive DOS programs

The [input experiment](docs/experiments/E36.md) adds `platform.read` for console and redirected input. An emulated XT ran a greeting and a [numbered menu](examples/menu.tw) that responds to repeated choices.

## E37 · Run the same interactive programs on Linux

The [Linux application tools](docs/experiments/E37.md) translate unchanged E36 GREET.WAS and MENU.WAS into standalone x86-64 executables. The menu responds over an open pipe. The native Linux filters rebuild both tools byte for byte.

## E38 · Compile applications from source

The [application frontend](docs/experiments/E38.md) compiles the menu directly on DOS and Linux. The 48 KiB PC rebuilt the compiler and used the new copy to build the menu.

## E39 · Portable command-line arguments

[libwat.args](docs/experiments/E39.md) handles long options and values. The same greeting runs on DOS, Linux x86-64 and the Node Wasm host.

## E40 · More imports

[TAG](docs/experiments/E40.md) uses `platform.arg`, `platform.read` and `platform.write` together. The frontend shares space across all external names. The resident compiler uses the available gap before its buffers. The DOS compiler keeps a 128-byte pool and rebuilt itself on the 48 KiB PC.

## E41 · Separate compilation and MKWAT

The [streaming linker](docs/experiments/E41.md) reuses the compiler's per-unit limits. A 48 KiB PC built a 65-function program from source using a batch file generated by MKWAT. It also linked and packaged 1,029 function bodies from precompiled units. Keep the 32 KiB dense distribution as a recovery milestone. Measure working RAM, disk space, execution requirements and elapsed time separately.

Next, replace repeated DOS COPY passes with a sequential multi-file reader and measure the saved disk traffic. Investigate multiple named exports, richer signatures, data placement and link diagnostics. Keep separate compilation usable on small machines.

## Workstation direction

We want a compiler that people can recover, use for real programs and carry between architectures. A practical test of all three goals is to edit a program, rebuild the tools offline and produce an executable for another machine.

Grow [libwat, the optional standard library](docs/design/WORKSTATION.md#small-libraries), with byte strings, conversions, formatted output and file access.

Explore sizing the DOS workspace from available memory. Account for the input history, output prefix and loader buffers together. Preserve the smallest configuration and recover code space before growing the compiler further.

Explore [bootable workstations](docs/design/WORKSTATION.md#bootable-workstations) as a UEFI application under QEMU/OVMF and as a minimal Linux userspace.

For full-screen text programs, explore individual key events, cursor positioning, colored character cells and bounded updates. Try a menu with arrow keys, a highlighted selection, Enter to choose and Escape to return. Reuse the controls for dialogs, a file browser and an editor. Restore the screen and keyboard state on exit.

Explore pixel graphics separately. Start with drawing lines, rectangles, text and small bitmaps. Measure display memory and redraw costs on each target before requiring a framebuffer.

The first planned handheld is a **ClockworkPi PicoCalc upgraded to a Pico 2 (RP2350)**. The **RP2350-PiZero** is a possible desktop counterpart. Defer board-specific implementation until hardware is available. Start with a shared text editor and shell design that can adapt to different screen sizes, keyboard drivers and storage. Keep optional external RAM out of the minimum requirements. Validate the real peripherals and memory budget on each board before claiming support.

## Offline distribution and manuals

Plan a [four-disk 1.44 MB edition and three printed books](docs/design/WORKSTATION.md). Preserve the 360 KiB recovery path. Test the distribution with a USB floppy drive and verify the documented procedures offline. Start with LuaLaTeX and evaluate ConTeXt for the print edition.

## Long-term goal · Compile prebuilt WASI programs to native code

Use Wasm as a distribution format. Given a supported precompiled module,
produce a standalone native executable without needing the original source
or a Wasm runtime on the target. Keep the small, import-free bootstrap
profile available for recovery.

Start with WASI Preview 1 commands exporting `_start`. Build on the native
output adapter to support `fd_write`, then add `fd_read` and `proc_exit`.
Track the Wasm features required by each fixture separately from the host
calls it needs. Test binaries from other toolchains against a reference
WASI runtime and publish supported features and resource limits per target.

## Longer-term experiments

- **Native backend.** Explore segmented linking in TurboWAT.
- **Cross-compilation.** Explore ARM and RISC-V hosts and targets.
- **8-bit hosts.** Explore a disk-equipped 8-bit machine in emulation. First map code, data, stack, OS and file buffers into its address space. Try compiling a small program to Wasm there before attempting a self-rebuild. Running the compiler on that CPU and generating code for it are separate milestones.
- **Recovery.** Document the bootstrap chain in a printable manual and test reconstruction without network services.

These are possible experiments. Their order depends on what the measurements tell us.
