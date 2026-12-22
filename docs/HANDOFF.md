# Where things stand after E16

The frontend in [module.tw](../src/frontend/module.tw) can compile its own source. The decoder in [decode.tw](../src/backend/decode.tw) can inspect the resulting module and its own binary. Both use the same 28 Wasm opcodes.

[emit86.tw](../src/backend/emit86.tw) emits baseline, compact and dense 8086 images. [pack86.tw](../src/backend/pack86.tw) wraps a trusted filter in a DOS executable. Run `node tools/build11.js -Oz` to build the [dense toolchain](design/E13.md) from the saved Wasm frontend. Its three executables total 31,808 bytes.

All three modes reproduced the toolchain and ran the rebuilt tools on the [emulated XT](experiments/E14.md). The dense run finished in 306.59 guest seconds including disk I/O. [back.c](../seed/back.c) remains the independent reference and supplies the segmented mode.

The standard tools scan forward but retain both buffers in memory. In the [E15 probe](experiments/E15.md), every dense filter ran with only 32 KiB of data mapped in Unicorn, given exact input and output sizes. Code and stack were separate. DOS still reserves 128 KiB of linear memory.

The [E16 experimental filters](design/E16.md) read known-length input through a fixed window on Node and DOS. With 31-byte reads under DOS, the pipeline built an ordinary compiler that reproduced the saved Wasm frontend. Output still resides in memory. E17 will compare ways to store and patch it within the floppy budget.

The earlier timing work measured a different workload. In the [86Box benchmark](experiments/E07.6.md), the dense frontend took about 2.5% longer than compact to compile itself on an emulated XT, excluding disk I/O. Its DOS executable is about half the size. Physical hardware timing is still an open question.

The [development guide](DEVELOPMENT.md) covers reproducible tests. The release tags preserve the original snapshots. The license and any public release remain Arthur’s decisions.
