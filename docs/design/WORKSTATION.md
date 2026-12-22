# A TurboWAT workstation you can keep

The goal is to install, use, study and recover TurboWAT with the disks
and books at hand. These are design proposals. The [E34 measurements](../experiments/E34.md)
cover two emulated 360 KiB drives.

## Small libraries

Start with command-line arguments. The current [DOS filter adapter](../../src/adapters/twc.s)
copies the command tail into temporary storage. The [8086 emitter](../../src/backend/emit86.tw)
reads one optimization flag before reusing that space. Applications need
a way to request arguments independently of compiler options.

Try an iterator that copies one argument into a caller-supplied buffer.
Distinguish an empty argument, end of arguments and insufficient capacity.
Parse the DOS tail once and preserve the argument boundaries Linux already
provides. Keep switch policy in the library so a Unix absolute path can
never accidentally become a DOS switch. Test quoted paths, empty strings,
missing values, malformed quotes and the exact buffer limit.

| Candidate | First uses |
| --- | --- |
| `args` | Filenames, flags, option values and help |
| `io` | Standard input, output and diagnostics |
| `str` | Byte strings, comparisons and integer conversion |
| `file` | Open, read, write, seek and close |
| `screen` | Cursor, colored cells and key events |
| `gfx` | Pixels, lines, rectangles, bitmaps and fonts |
| `ui` | Menus, dialogs, windows and shared controls |

Keep each library optional. Measure the code and workspace cost of using
one routine. Aim to include only the routines a program needs.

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
