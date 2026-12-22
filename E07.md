# TurboWAT E07 · A Wasm decoder written in TurboWAT

Open **TurboWAT-E07.html** offline. The initial module is the compiler frontend. Select **E07 · Decoder** to inspect the decoder itself. Select a function or a caller to follow the call graph. Save report writes the same hexadecimal text format as the DOS filter. Open .wasm accepts the E05 import-free subset, including the output of the E05 editor. Only the embedded decoder is executed.

**decode.tw** is the implementation. It reads the input once, checks the supported structure, tracks the i32 operand stack and control frames, and emits call sites, function records, opcode counts and module totals. **DESIGN.md** documents the profile, layout, report and evidence. **TurboWAT-0.7.md** is the broader design draft. E06.md and E06-DESIGN.md cover the existing C backend. The E07 decoder emits analysis records. Native instruction generation remains in back.c.

## Use the decoder with Node

No installation beyond Node is required for this path. Run from the extracted directory.

```sh
node decode.js < module.wasm > frontend.txt
node decode.js < decode.wasm > self.txt
cmp frontend.txt frontend.rpt
cmp self.txt decoder.rpt
```

The last frontend line is `M 4 1F BE6 C2 8F 5 8`. In decimal that is four types, 31 functions, 3,046 instructions, 194 direct calls, 143 memory operations, five operand slots and eight control frames at peak.

## Use the DOS distribution

Extract TW07DOS.zip into a writable directory and use binary transfers. Redirect ordinary files. Choose fresh destinations as the shell truncates them before execution.

```bat
TWC < DECODE.TW > NEW.WAS
TWD < NEW.WAS > SELF.TXT
TWD < MODULE.WAS > FRONT.TXT
```

NEW.WAS matches DECODE.WAS. SELF.TXT and FRONT.TXT should match DECODER.RPT and FRONTEND.RPT in binary mode. Discard output on nonzero exit. Names ending in WAS contain standard Wasm. TWC.EXE compiles to Wasm and TWD.EXE reads Wasm. Producing a new DOS executable still needs the host backend.

## Rebuild

On Linux x86-64 use GCC, GNU binutils, Python 3 and Node. The release includes the frontend module. No package manager is needed to rebuild these outputs.

```sh
sha256sum -c SHA256SUMS
gcc -Os -std=c99 back.c -o back
python3 build07.py
python3 demo07.py
sha256sum -c SHA256SUMS
```

build07.py invokes the TurboWAT frontend through twc.js, generates four raw native images, builds TWD.EXE and refreshes the reference reports. The .bin images use check.py's private harness ABI.

## Tests

Use trusted fixtures for the native harness. The E07 differential suite needs unicorn 2.1.4 and WABT 1.0.37 wasm-objdump. Override OBJDUMP_WASM if needed. The DOS test uses DOSBox 0.74-3 and Unicorn's Python bindings through check.py. Browser tests use Playwright and a local Chromium. Set DOSBOX and CHROMIUM to executable paths as needed. Keep Python assertions enabled.

```sh
python3 test07.py
python3 testdos07.py
node mutate07.js
CHROMIUM=/path/to/chromium python3 browser07.py
```

The corresponding logs are tests07.txt, dos07.txt, mutations07.txt and browser07.txt. Existing compiler and backend releases are included as historical snapshots. Use the E07 build commands above to reproduce this release.
