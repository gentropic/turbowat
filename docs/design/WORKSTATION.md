# A TurboWAT workstation you can keep

The goal is to install, use, study and recover TurboWAT with the disks
and books at hand. These are design proposals. The archived disk measurements
cover two emulated 360 KiB drives.

## Small libraries

**libwat** is the optional portable standard library. Write it in
TurboWAT where practical. Applications call library routines, and a
small platform interface connects them to DOS, Linux, UEFI, PicoCalc
or the web. Keep the core usable without libc, a heap or floating point.
Document code size, stack, buffers and required host services for each
routine. Let programs query optional capabilities and provide simple
fallbacks. A future WASI adapter could reuse these routines.

[TWBox](../TWBOX.md) uses [file services](../../src/libwat/files.tw)
through the independently compiled [WATIO unit](../LIBWAT.md) on DOS, Linux, Windows x64 and Wasm.
The original applets open one input at a time and borrow standard input.
Standalone [tee](../../src/tee.tw) uses concurrent outputs on Linux,
Windows x64 and Wasm with a writable host.

The argument iterator starts with command-line arguments. The [DOS filter adapter](../../src/adapters/twc.s)
copies the command tail into temporary storage. The [8086 emitter](../../compiler/backend/i8086.tw)
reads one optimization flag before reusing that space. Applications
request arguments separately through `platform.arg`.

[libwat.args](../../src/libwat/args.tw) iterates into a caller-supplied
buffer. DOS scans the next token on demand. Linux preserves the
boundaries in argv. The library recognises exact long options and
leaves slash-prefixed paths alone. Empty arguments, end of input,
insufficient capacity and missing option values have distinct results.

| Candidate | First uses |
| --- | --- |
| `libwat.core` | Memory, byte strings, comparisons and conversions |
| `libwat.args` | Filenames, flags, option values and help |
| `libwat.io` | Streams, formatting and diagnostics |
| `libwat.fs` | Files and directories |
| `libwat.math` | Integer and fixed-point mathematics |
| `libwat.time` | Clocks and timers |
| `libwat.screen` | Cursor, colored cells and key events |
| `libwat.gfx` | Pixels, lines, rectangles, bitmaps and fonts |
| `libwat.ui` | Menus, dialogs, windows and shared controls |

Keep each library optional. Measure the code and workspace cost of using
one routine. Aim to include only the routines a program needs.

## Bootable workstations

Try an x86-64 UEFI application under QEMU with OVMF. Put the entry
image at `EFI/BOOT/BOOTX64.EFI` on removable media and keep `BIN`,
`LIB`, `SRC`, `EXAMPLES` and `MANUAL` under `TURBOWAT/`. Stay in boot
services while using firmware console, graphics, memory and file protocols.
Start with a greeting, then load a file and return cleanly to firmware.
Measure on actual machines before claiming compatibility.

Test unsigned development builds with Secure Boot off in the virtual
machine. For deployment with Secure Boot enabled, plan for an image
signed by a key the owner has enrolled, an already trusted signing
authority, or a trusted loader that explicitly verifies our image.
Document the trust requirements for each tested configuration.

Also explore a small Linux kernel and initramfs with a TurboWAT shell,
editor, compiler and debugger. Running as PID 1 needs process creation,
child reaping, signal handling and orderly shutdown. Develop those
services separately from ordinary Linux application support.

## Display adapters

StarStereo's 8086 Field Edition suggests a common drawing interface with
small device drivers. Report dimensions, available colors and pixel aspect
ratio. Allow explicit mode selection alongside detection. Provide a plain
terminal fallback and test direct drawing where a full framebuffer costs
too much RAM.

Start with text mode and CGA. Other candidates from StarStereo include
Hercules, EGA, MCGA, VGA, PCjr and Tandy, the Olivetti M24, Amstrad
PC1512 and NEC PC-98. Track tested modes separately from candidates.
Use the same menu and drawing examples to compare adapters.

## A four-disk edition

Target ordinary 1.44 MB floppies (1,440 KiB each before formatting).
Measure allocated space on each finished image, including directory and
filesystem overhead, and reserve room for work files.

| Disk | Proposed contents |
| --- | --- |
| 1 · System | Bootable DOS environment, compiler, editor, shell and utilities |
| 2 · Development | Optional libraries, display drivers, examples and tutorials |
| 3 · Sources | Compiler and adapter sources, bootstrap seeds and reconstruction tools |
| 4 · Documentation | Offline reference, manual sources and printable files as space permits |

Test writing and reading back each image with a USB floppy drive. Exercise
a one-drive installation with disk swaps as well as the two-drive workflow.
Verify booting separately on a compatible machine. Preserve a minimal
360 KiB edition for recovery. Keep private boot files out of published
images and document how to supply any prerequisites locally.

## Three printed books

1. **User's Guide** teaches the language and environment by building
   useful programs, beginning with a first session at the DOS prompt.
2. **Programmer's Reference** covers the language, library contracts,
   platforms, hardware, error codes and measured limits.
3. **The Bootstrap Manual** traces the path from readable seeds to a
   self-rebuilding toolchain. List every required tool and test recovery
   with networking disabled. Mark any remaining gaps in reconstruction.

Use LuaLaTeX as the first typesetting system. Try ConTeXt on a representative
chapter before choosing a final production workflow. Take inspiration from
early Borland manuals and the StarStereo 93 User's Guide. Use a clear type
hierarchy, running chapter heads, marginal notes, keycaps, numbered steps,
vector memory maps and compiler diagrams, and an alphabetical index.
Design for grayscale interiors and restrained two-color covers. Offer a
reading PDF and a version imposed in signatures for home printing and
binding. Leave room for a floppy envelope inside the back cover.

Write procedures alongside the code. Run every example against the actual
release, capture screenshots from those runs and check figures against
measured results. Keep a log of bugs found while writing the books and
turn reproducible failures into tests.
