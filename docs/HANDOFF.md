# Where things stand after E08

The frontend in [module.tw](../src/frontend/module.tw) can compile its own source. The decoder in [decode.tw](../src/backend/decode.tw) can inspect the resulting module and its own binary. Both use the same 28 Wasm opcodes.

[emit86.tw](../src/backend/emit86.tw) generates 8086 code for single-function arithmetic modules. On the emulated XT, the [affine example](design/E08.md) compiled and ran with the expected result. Building the native emitter itself still requires [back.c](../seed/back.c) and the host linker. The [next experiment](../ROADMAP.md) could bring the loop in [sum.tw](../examples/sum.tw) within reach.

The current tools scan forward but retain both buffers in memory. In the [86Box benchmark](experiments/E07.6.md), the dense frontend took about 2.5% longer than compact to compile itself on an emulated XT, excluding disk I/O. Its DOS executable is about half the size. Physical hardware timing is still an open question.

The [development guide](DEVELOPMENT.md) covers reproducible tests. The release tags preserve the original snapshots. The license and any public release remain Arthur’s decisions.
