# Roadmap

The [first seven experiments](docs/HISTORY.md) established a self-reproducing frontend, native x86 targets and a Wasm decoder written in TurboWAT. The next question is how much of the native backend we can move into TurboWAT without losing the small-host properties.

## E08 · First native emitter

The [8086 emitter](src/backend/emit86.tw) handles one straight-line i32 function. The [E08 results](docs/design/E08.md) include byte comparisons with the C backend and an emulated XT run.

## Proposed next experiment · E09

Extend the single-function emitter to checked memory access and structured control flow. Exercise both sides of the 64 KiB page boundary and compare loop results against V8. Track the storage cost of branch fixups before adding multiple functions.

## Beyond E08

- **Native backend.** Extend coverage until the generator can translate the frontend and itself. Measure code size and stack use along the way.
- **Independent builds.** Bring the runtime, fixups and executable writer into the rebuild. Demonstrate a complete rebuild on the target machine.
- **Smaller hosts.** Explore refillable input and scratch storage. Measure a physical PC and a microcontroller with their actual I/O costs.
- **Cross-compilation.** Add ARM and RISC-V targets. Try rebuilding the same target on different hosts and comparing the binaries.
- **Recovery.** Publish enough of the bootstrap chain in the manual for a reader to reproduce it independently.

These are possible experiments. Their order depends on what the measurements tell us.
