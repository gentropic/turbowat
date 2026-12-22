# Where things stand after E12

The frontend in [module.tw](../src/frontend/module.tw) can compile its own source. The decoder in [decode.tw](../src/backend/decode.tw) can inspect the resulting module and its own binary. Both use the same 28 Wasm opcodes.

[emit86.tw](../src/backend/emit86.tw) translates both compiler modules to baseline 8086 code. [pack86.tw](../src/backend/pack86.tw) turns a trusted filter into a DOS executable. With `node tools/build11.js`, the saved Wasm frontend is enough to create all three baseline tools. With the three EXEs and their sources, [the rebuild](design/E11.md) runs entirely on DOS. [E12](design/E12.md) adds `-Os` on Node and DOS. The updated adapter carries command-line options. Both baseline and compact builds reproduce the toolchain under DOSBox. [back.c](../seed/back.c) remains the independent reference and supplies the dense and segmented modes.

The current tools scan forward but retain both buffers in memory. In the [86Box benchmark](experiments/E07.6.md), the dense frontend took about 2.5% longer than compact to compile itself on an emulated XT, excluding disk I/O. Its DOS executable is about half the size. Physical hardware timing is still an open question.

The [development guide](DEVELOPMENT.md) covers reproducible tests. The release tags preserve the original snapshots. The license and any public release remain Arthur’s decisions.
