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

## Proposed next experiment · E14

Repeat the complete bootstrap on the emulated XT and measure time, disk use and stack depth across modes.

## Beyond E14

- **Native backend.** Explore segmented linking in TurboWAT.
- **Smaller hosts.** Explore refillable input and scratch storage. Measure a physical PC and a microcontroller with their actual I/O costs.
- **Cross-compilation.** Add ARM and RISC-V targets. Try rebuilding the same target on different hosts and comparing the binaries.
- **Recovery.** Publish enough of the bootstrap chain in the manual for a reader to reproduce it independently.

These are possible experiments. Their order depends on what the measurements tell us.
