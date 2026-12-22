# Roadmap

The [first seven experiments](docs/HISTORY.md) established a self-reproducing frontend, native x86 targets and a Wasm decoder written in TurboWAT. The next question is how much of the native backend we can move into TurboWAT without losing the small-host properties.

## E08 · First native emitter

The [8086 emitter](src/backend/emit86.tw) handles one straight-line i32 function. The [E08 results](docs/design/E08.md) include byte comparisons with the C backend and an emulated XT run.

## E09 · Checked memory and structured control

The [E09 emitter](docs/design/E09.md) compiled and ran the sum loop on an emulated XT. Its branch storage is bounded at eight bytes per control level. Memory tests cover both pages and traps.

## Proposed next experiment · E10

Support multiple functions and calls to earlier definitions. Bound the entry table and compare argument passing and forward entry fixups with the C backend.

## Beyond E09

- **Native backend.** Extend coverage until the generator can translate the frontend and itself. Measure code size and stack use along the way.
- **Independent builds.** Bring the runtime, fixups and executable writer into the rebuild. Demonstrate a complete rebuild on the target machine.
- **Smaller hosts.** Explore refillable input and scratch storage. Measure a physical PC and a microcontroller with their actual I/O costs.
- **Cross-compilation.** Add ARM and RISC-V targets. Try rebuilding the same target on different hosts and comparing the binaries.
- **Recovery.** Publish enough of the bootstrap chain in the manual for a reader to reproduce it independently.

These are possible experiments. Their order depends on what the measurements tell us.
