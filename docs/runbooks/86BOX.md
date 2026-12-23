# Running archived DOS tests without desktop automation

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
