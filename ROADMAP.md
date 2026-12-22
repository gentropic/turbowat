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

## Proposed next experiment · E12

Try compact 8086 emission in TurboWAT. Compare the output against the C backend's `86c` mode, measure the size and stack cost for each tool, and repeat the DOS rebuild.

## Beyond E11

- **Native backend.** Investigate dense emission and segmented linking in TurboWAT.
- **Smaller hosts.** Explore refillable input and scratch storage. Measure a physical PC and a microcontroller with their actual I/O costs.
- **Cross-compilation.** Add ARM and RISC-V targets. Try rebuilding the same target on different hosts and comparing the binaries.
- **Recovery.** Publish enough of the bootstrap chain in the manual for a reader to reproduce it independently.

These are possible experiments. Their order depends on what the measurements tell us.
