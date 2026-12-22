# TurboWAT E06 · 8086 code size and segmented DOS programs

The frontend is the same 6,132-byte Wasm module as E05. The work here is in the native generator, DOS host and linker. Open **TurboWAT-E05.html** for the unchanged offline frontend. It does not generate native images. Read **DESIGN.md** for the measurements and **TurboWAT-0.6.md** for the longer specification.

## Try it on DOS

The separate TW06DOS.zip contains only 8.3 names. Extract into a writable directory. Use ordinary files and binary transfers. These commands overwrite their redirected destinations.

```bat
TWC < MODULE.TW > NEW.WAS
TWM < CROSS.TW > NEW2.WAS
CROSS > CHECK.BIN
```

NEW.WAS should match MODULE.WAS, NEW2.WAS should match CROSS.WAS, and CHECK.BIN should match RESULT.BIN. Compare using FC /B where available. The four result bytes are 4F 3F 34 12 in file order. TWC.EXE is the dense single-segment compiler. TWM.EXE is a deliberately segmented build of that compiler. Both read TurboWAT and emit Wasm. CROSS.EXE is a prebuilt native program. Building it from CROSS.WAS currently requires the development host.

## Reproduce the native artifacts

Use Linux x86-64 with GCC, GNU binutils, Node.js and Python 3. From a clean extraction run the following commands. Keep the Wasm on standard input. The multi-segment driver reads the Wasm stream once and uses temporary files for code and fixups.

```sh
sha256sum -c SHA256SUMS
gcc -std=c99 -Os front.c -o front
gcc -std=c99 -Os back.c -o back
./front module.wasm < module.tw
./back 86d module86d.bin < module.wasm
python3 dos06.py
python3 segments.py --tool --limit 4096 TWM.EXE < module.wasm
node twc.js < CROSS.TW > CROSS.WAS
python3 segments.py CROSS.EXE < CROSS.WAS
sha256sum -c SHA256SUMS
```

The default segmented host invokes run(0) and writes four binary result bytes to stdout. The --tool switch instead supplies the E05 resident compiler ABI. Use only with a module that implements that contract. The segment cap is measured in bytes and defaults to 65536. Imports and host callbacks remain in the earlier single-segment application path.

## Verification

Use trusted fixtures only. The backend has a restricted decoder and the tests execute native code. Enable Python assertions. The recorded setup uses GCC 14.2, GNU binutils, Node 24, Python 3, unicorn 2.1.4, pefile 2024.8.26 and DOSBox 0.74-3. Set DOSBOX to its executable path if needed. Run after the build above.

```sh
python3 check.py
python3 test03.py
python3 test04.py
python3 test05.py
python3 testffi.py
python3 testdos06.py
python3 test06.py
python3 cross06.py
```

The last script regenerates the four CROSS fixture files including RESULT.BIN after checking them. For the separate instruction-count experiment on Linux, use the C headers and library from the Unicorn wheel.

```sh
U=$(python3 -c 'import pathlib,unicorn;print(pathlib.Path(unicorn.__file__).parent)')
gcc -O2 -std=c99 count06.c -I"$U/include" "$U/lib/libunicorn.so.2" -Wl,-rpath,"$U/lib" -o count06
./count06
```

Reports ending in 06.txt belong to this release. Older experiment documents are historical. TWC05.EXE is retained for comparison. The assembly adapter's temporary filename module86c.bin is used for either raw image inside the Python build's private directory.
