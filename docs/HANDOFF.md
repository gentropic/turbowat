# Where things stand after E07

The frontend in [module.tw](../src/frontend/module.tw) can compile its own source. The decoder in [decode.tw](../src/backend/decode.tw) can inspect the resulting module and its own binary. Both use the same 28 Wasm opcodes. [back.c](../seed/back.c) still does the native code generation.

The next experiment is the [first native emitter](../ROADMAP.md). The useful comparison is between a function emitted by TurboWAT and the same function emitted by the C backend. [sum.tw](../examples/sum.tw) uses a loop, so a smaller arithmetic example will suit the first test.

Two details are easy to miss. The current tools scan forward but retain both buffers in memory. And the smaller 8086 backend makes far more calls, so its speed on real hardware is still an open question.

The [development guide](DEVELOPMENT.md) covers reproducible tests. The release tags preserve the original snapshots. The license and any public release remain Arthur’s decisions.
