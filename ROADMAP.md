# Roadmap

The [first seven experiments](docs/HISTORY.md) established a self-reproducing frontend, native x86 targets and a Wasm decoder written in TurboWAT. The next question is how much of the native backend we can move into TurboWAT without losing the small-host properties.

## Next experiment · E08

Generate an 8086 function from Wasm using an emitter written in TurboWAT. A straight-line integer function is enough to demonstrate the path. Compare the bytes with a known backend mode and check that the result agrees with Wasm execution.

## Beyond E08

- **Native backend.** Extend coverage until the generator can translate the frontend and itself. Measure code size and stack use along the way.
- **Independent builds.** Bring the runtime, fixups and executable writer into the rebuild. Demonstrate a complete rebuild on the target machine.
- **Smaller hosts.** Explore refillable input and scratch storage. Measure a physical PC and a microcontroller with their actual I/O costs.
- **Cross-compilation.** Add ARM and RISC-V targets. Try rebuilding the same target on different hosts and comparing the binaries.
- **Recovery.** Publish enough of the bootstrap chain in the manual for a reader to reproduce it independently.

These are possible experiments. Their order depends on what the measurements tell us.
