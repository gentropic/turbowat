# Where things stand after E07

The frontend in [module.tw](../src/frontend/module.tw) can compile its own source. The decoder in [decode.tw](../src/backend/decode.tw) can inspect the resulting module and its own binary. Both use the same 28 Wasm opcodes. [back.c](../seed/back.c) still does the native code generation.

The next experiment is the [first native emitter](../ROADMAP.md). The useful comparison is between a function emitted by TurboWAT and the same function emitted by the C backend. [sum.tw](../examples/sum.tw) uses a loop, so a smaller arithmetic example will suit the first test.

The current tools scan forward but retain both buffers in memory. In the [86Box benchmark](experiments/E07.6.md), the dense frontend took about 2.5% longer than compact to compile itself on an emulated XT, excluding disk I/O. Its DOS executable is about half the size. Physical hardware timing is still an open question.

The [development guide](DEVELOPMENT.md) covers reproducible tests. The release tags preserve the original snapshots. The license and any public release remain Arthur’s decisions.
