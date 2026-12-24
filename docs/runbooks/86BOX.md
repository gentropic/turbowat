# Timing DOS recovery without desktop automation

## Current compiler

Prepare the [DOS 2 inputs](../DEVELOPMENT.md#dos-recovery-rehearsal)
including MEM2.COM. Set BOX86 to a build with native fast-forward,
BOX86_ROMS and BOX86_ASSETS to its resource directories, and STARSTEREO
to the directory containing release/fat12.mjs. From the project root
on zero-gravitas use a new destination directory for every trial.

~~~powershell
. ./build/zero-gravitas.ps1
node tw.js dos build/dos-native
node tools/boot-86box.mjs build/dos-native build build/xt-timed
~~~

The runner requests native fast-forward at startup and disables keyboard
hooks on Windows. It creates a fresh IBM PC with a 4,772,728 Hz 8088,
48 KiB installed, CGA and two 360 KiB drives. Keep the floppy speed
settings at their defaults. The runner watches B, stops its own VM on
completion and keeps both images, configuration and logs for inspection.
Do not manipulate desktop focus or send keys. Use progress.log to see
host elapsed seconds and the guest's position in the batch.

The timed image keeps the emitter on A. STREAM.TW, LEX.TW, WIDE.TW,
TYPES.TW and FOLD.TW start on B and are released after compilation. Record
this layout when comparing drive timings with earlier builds.

START follows the rename of TWSEED.OVL on B and the memory probe.
FIRST includes compiling STREAM. FRONT finishes the other fifteen
frontend units. COMPILED finishes the four backend sources.
LINKER builds AWL. LINKED includes the link and deleting unit files.
PACKED finishes AWC. END finishes TWE and AWX. These are cumulative
BIOS ticks from INT 1Ah. Subtract adjacent samples and divide by
18.2065 for guest seconds. The total excludes boot and includes the
batch and timing commands. Compare START to END on both clocks for
the effective speedup. Real drive condition and rotational timing
can affect a hardware run.

After the run, check the unchanged A image and the nine outputs again
with `node tools/check-dos-floppies.mjs build/dos-native build/xt-timed`.
Use build/xt-timed/guest-kit as the next seed if repeating the run.
A timed batch uses six additional clusters through the link. UNITS.TIM
appends a four-byte sample after each compilation. Use those samples
to count midnight rollovers, assuming each unit takes less than a day.
Older sparse samples can miss whole days.

### Partial 8088 trial

With build 12045 and the kit at 738294f, START to FIRST took 30,481
BIOS ticks (1,674 guest seconds) in 458 wall seconds, about 3.65x.
This covers the binary copy and first unit only. The trial was stopped
during LEX. A separate file-service trace counted 473 overlay loads
for STREAM and 46,222 across the twelve compilations (2,973,047 and
281,416,818 bytes respectively). Scaling by loads or bytes suggests
44–45 guest hours before adjustments for scratch traffic, linking and
packaging. Budget roughly two to three guest days for a generation.
The complete 86Box time remains unmeasured.

## Hard disk timing

Use the same environment and kit as above. The AT profiles also need
STARSTEREO's test/86box/asus386.nvr. The runner adjusts a private copy
for one 360 KiB floppy and a type 1 fixed disk.

~~~powershell
node tools/bench-disk.mjs build/dos-native build build/xt-disk xt
node tools/bench-disk.mjs build/dos-native build build/386-disk 386
node tools/bench-disk.mjs build/dos-native build build/486-disk 486
~~~

86Box b12045 with native fast-forward, DOS 2.0 and a fresh 306 × 4 × 17
FAT12 disk per run. Each cell shows BIOS ticks and guest seconds for
one STREAM.TW compile. Before uses the kit at ae7dc0c. After includes
the [overlay changes](../design/HOSTS.md#dos-overlay-traffic).

| Machine | RAM | Disk preset | Before | After |
| --- | ---: | --- | ---: | ---: |
| IBM XT 8088 4.77 MHz | 256 KiB | ST-506 mfm_3600rpm | 2,405 / 132.10 | 1,802 / 98.98 |
| ASUS 386DX 33 MHz | 4 MiB | ISA IDE 1989_3500rpm | 455 / 24.99 | 359 / 19.72 |
| ISA 486DX 33 MHz | 4 MiB | ISA IDE 1993_4000rpm | 159 / 8.73 | 124 / 6.81 |

The BIOS boots DOS from A, via the C boot record if necessary. The
compiler, overlays, source, scratch and output live on C. Timing includes
command launch, redirection and timer overhead. It excludes boot and
copying results to A. The runner verifies the DOS version, conventional
memory and the 956-byte Wasm against the kit. Both kits used identical
source and reference output.

The IDE presets approximate later machines while holding disk geometry
constant. CPU and drive change together. Compare columns within a row
to isolate the compiler change. The floppy FIRST interval above includes
an extra copy and uses a different machine. Use the full generation below for recovery timing.

### Full hard-disk self-rebuild

Build a fresh DOS kit from the same checkout as the backend sources.
Use the environment above and an unused directory for each run.

~~~powershell
node tw.js dos build/hd-kit
node tools/bench-disk.mjs build/hd-kit build build/xt-full xt --full
node tools/bench-disk.mjs build/hd-kit build build/386-full 386 --full
node tools/bench-disk.mjs build/hd-kit build build/486-full 486 --full
~~~

One generation starts with AWC, TWE, their companion images and AWX.
After boot and the RAM probe, DOS runs the batch on C. The first stamp
precedes STREAM. The last follows replacing AWX. The interval includes
13 compilations, emission, linking, packaging and timer commands. TWE
reads the local image and writes NEWE.BIN before replacing the seed.
The batch uses the rebuilt TWE to emit DISK.BIN. Only status markers
and the memory report go to A. The runner checks all 13 Wasm modules
and all nine DOS files against the host kit after the emulator exits.

Results for ceabc4c with the same profiles and 86Box build as above.
Guest times use consecutive BIOS samples, allowing a midnight rollover
between stamps. Wall times use START to END observations in progress.log
on zero-gravitas with native fast-forward. Concurrent tests shared the
host, so wall times are approximate. Each row is a single trial.

| Machine | Guest ticks | Guest h:mm:ss | Wall h:mm:ss |
| --- | ---: | ---: | ---: |
| XT | 219,102 | 3:20:34 | 0:53:37 |
| 386DX | 53,738 | 0:49:12 | 0:17:08 |
| 486DX | 17,720 | 0:16:13 | 0:03:15 |

Compiling through DISK used 186,419, 46,533 and 16,082 ticks
respectively. The remainder built the linker, linked the compiler
and packaged the tools. An earlier trial with the b734837 kit read
the seed TWE.BIN from A and took 219,428, 52,452 and 17,825 ticks.
The loader source and disk layout also changed, so the difference
does not isolate floppy access cost. The 48 KiB two-floppy recovery
remains a separate experiment.

## Archived experiments

Run the following commands in the historical worktree (`../DEVELOPMENT.md#historical-builds`).
Paths in these instructions refer to that checkout. Use native fast-forward
and --nohook. Never send global keystrokes or take over a desktop session.

Use DOSBox-X for a quick correctness check. Use 86Box for the 48 KiB
memory probe, real disk layout and guest timing. Choose the experiment
in the recovery runbook (`RECOVERY.md`). Run from the repository root.

## Prepare once

1. Set up Node, uv and ELF binutils (`../DEVELOPMENT.md`). Install NASM.
2. Follow E21 (`../experiments/E21.md#repeat-locally`) for the two pinned
   source repositories and run `uv run --locked python tools/build21.py`.
   This produces the private DOS 2 system files and memory probe in
   `build/`. Keep boot files, raw floppy images and ROMs out of Git.
3. Point `STARSTEREO` at the directory containing `release/fat12.mjs`.
   A DOS 2 trial only needs the formatter from that project.
4. Set `BOX86` to the executable. For native fast-forward choose a build
   with [the startup switch](https://github.com/86Box/86Box/blob/master/src/86box.c).
   The [official experimental build b12045](https://ci.86box.net/job/86Box/12045/)
   worked on Windows x64. Keep an experimental build separate from a
   stable installation. The 6.0 release b9001 lacks this switch.

## Launch and verify

Example PowerShell session with an extracted executable and an existing
ROM collection. Substitute local paths. The ROM and asset overrides are
optional when the executable already finds them.

~~~powershell
$env:BOX86 = (Resolve-Path build/86box-b12045/app/86Box.exe).Path
$env:BOX86_ROMS = (Resolve-Path ~/opt/86box/roms).Path
$env:BOX86_ASSETS = (Resolve-Path ~/opt/86box/assets).Path
$env:STARSTEREO = (Resolve-Path ../auditable/tools/starstereo).Path
$env:BOX86_FAST_FORWARD = '1'
node tools/bench86.mjs pc probe2 48
~~~

The runner (`../../tools/bench86.mjs`) passes `--fast-forward` and, on
Windows, `--nohook` to disable the keyboard hook. It requests a hidden
Windows launch. A Qt window may still appear. No toolbar interaction,
foreground window selection or simulated input is needed. Leave the
variable unset for an ordinary real-time launch with 6.0.

Look for the native fast-forward request, a distinct temporary VM name
and PID, BOOT, READY and END. The tested minimal DOS 2 configuration
reports 48 KiB installed and a 23,504-byte largest DOS block. The request
line alone only confirms which arguments the runner passed.

For a longer acceleration check, build and run a known application pair.

~~~sh
uv run --locked python tools/build56.py
node tools/bench86.mjs pc checked56 48
~~~

Expect six byte comparisons and an unchanged A image. In one b12045
trial, READY 618 to END 2777 took 2,159 guest ticks, or 118.58 guest
seconds. Wall time including boot was 56.75 seconds. For a fair speed
ratio compare the same interval on both clocks. Record the emulator
build, CPU, RAM, disk layout and order alongside timings. Different
builds can have different guest timings.

## Diagnose a stalled or failed run

| Observation | Check |
| --- | --- |
| No launch or unsupported option | Check the actual executable path and build. A stable install and an experimental copy can coexist. |
| No BOOT | Read `log.txt` in the printed VM directory. Check ROM paths, system files and geometry. |
| BOOT without READY | Check the RAM and DOS version. Repeat the small probe before a long run. |
| Long gap after READY | Markers occur between stages. Compare successive tick deltas divided by 18.2065 with elapsed wall time. A complete compiler stage can take several guest minutes. |
| FAIL or incomplete run | Identify the command after the last successful marker in `A/RECOVER.BAT`. Reproduce with DOSBox-X and inspect the first missing or short file. |
| Mismatch or changed A | Discard the result. Restage the matching profile. Check for mixed loaders, stale BINs or exhausted disk space. |

The runner creates a fresh VM per run and removes its temporary disk
images when it exits. Only interrupt the runner you started. Do not
control other 86Box instances. Record the printed verification path
before closing the session.
