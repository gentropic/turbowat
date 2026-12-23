# Developing TurboWAT

For the current recovery path, start with the [compiler recovery runbook](runbooks/RECOVERY.md).
The [86Box runbook](runbooks/86BOX.md) covers unattended acceleration,
media preparation, timing and failure diagnosis.

## Where to make a change

| Area | Starting points | What to preserve |
| --- | --- | --- |
| Language | [0.8 draft](language/TurboWAT-0.8.md), [frontend sources](../src/frontend/), [view generator](../tools/view59.js) | Keep experiments separate from the frozen compiler. Test evaluation order, diagnostics and the first trap. |
| Module boundaries | [E60 builder](../tools/build60.py), [unit table](experiments/E60.md#unit-boundaries) | Source generation happens on the development host. Edit the generator or its source fragments. Restage generated files under build/. |
| Native code | [backend sources](../src/backend/), [compact emitter](../tools/build55.py), [near linker](../tools/indices45.js) | Preserve calling conventions and the first two loader hooks. Compare Wasm execution with native results. |
| DOS process layout | [loader builder](../tools/build18.py), [8086 adapter](../src/adapters/small18.s), [guarded shim](../tests/native/measure18.py) | Check code capacity, data, stack, PSP and observed largest free block separately. |
| Recovery | [batch generator](../tools/build50.py), [checked profile](../tools/build58.py), [guest runner](../tools/bench86.mjs) | Stage from trusted seeds and sources. Keep the reference tree off the guest disks. |
| Release and handoff | [handoff](HANDOFF.md), [roadmap](../ROADMAP.md) | Separate measured results, experimental syntax and future goals. |

For a first program, use the [Node host or offline editor](../README.md). For a compiler rebuild with only C or Node, follow [Recovering the compiler](bootstrap/BOOTSTRAP.md). The tools below are for development and verification.

## Run the tests

Start at the repository root with Node and uv. Use trusted fixtures. The native suites execute generated machine code. Leave Python assertions enabled.

```sh
uv run --locked pytest -q -rs
uv run --locked pytest -m wasm
uv run --locked pytest -k 8086
```

The first command creates the local environment from [uv.lock](../uv.lock) and runs all applicable tests. Read the skip summary to see which integrations ran. Python 3.12 is a tested choice. When sharing a checkout between Windows and Linux, set `UV_PROJECT_ENVIRONMENT=build/linux-venv` in Linux to keep the two Python environments separate.

| pytest marker | Checks | Additional tools |
|---|---|---|
| `wasm` | Self-compilation, sample execution, saved modules and decoder mutations | Node |
| `backend` | Decoder reports, V8 versus Unicorn, disassembly and DOS images | See the two rows below for optional comparisons |
| `wabt` | Independent decoder reports | WABT 1.0.37, set `OBJDUMP_WASM` to wasm-objdump |
| `binutils` | Byte-identical DOS adapter builds | GNU ELF assembler and linker |
| `browser` | Compiler and inspector, including the early expression and body demos | Set `CHROMIUM` to a Chromium executable or run `uv run playwright install chromium` |
| `dos` | Redirected files and exit codes | Set `DOSBOX` to DOSBox or DOSBox-X. The two frontend suites also use binutils |
| `linux` | Full native regression scripts in [tests/native](../tests/native/) | Linux x86-64, GCC, GNU binutils and Node. E06 also needs DOSBox and E07 needs WABT |

The test runner supplies the import paths for the historical scripts. To run one directly on Linux, for example, use `PYTHONPATH=tools:tests/native uv run python tests/native/test07.py`. The [experiment notes](experiments/) use the filenames from their release tags.

## Build and compare

Run `node tools/build11.js` to build the three [E11 DOS tools](design/E11.md) in `build/e11/` from the saved Wasm frontend. Run `uv run --locked pytest -k "packager or dos_bootstrap"` for layout, GNU comparison and DOS rebuild tests. The DOS test uses a fresh directory and needs no assembler.

Use `node tools/build11.js -Os` for the [compact build](design/E12.md) in `build/e12/` or `node tools/build11.js -Oz` for the [dense build](design/E13.md) in `build/e13/`. Use `node tools/build11.js -O2` for the [arithmetic optimizations](experiments/E27.md) in `build/e27/`. Run `uv run --locked pytest -k "emitter or emitted or test12 or dos_bootstrap"` to exercise all four modes. The independent C comparisons cover the original three modes on Linux.

The [E10 emitter](design/E10.md) also has a reference build using GNU binutils in `uv run --locked python tools/build10.py`. Run `uv run --locked pytest -k 'emitter or emitted or test08 or test09 or test10'` for the portable boundary and execution tests plus the Linux C comparison.

The [XT and 386 benchmark](experiments/E07.6.md) covers the optional 86Box setup and the two BIOS timing builds. The [E14 comparison](experiments/E14.md) uses ordinary DOS builds and a separate stack probe. Run `uv run --locked python tests/native/measure14.py` for the probe alone.

For [E15 memory accounting](experiments/E15.md), run `uv run --locked python tests/native/measure15.py` to print JSON Lines for all three modes, or add `-Oz` for the dense build and frontend stress cases. Run `uv run --locked pytest -q tests/backend/test_memory.py` to check the tracer and guarded replay.

Run `uv run --locked pytest -q tests/backend/test_refill.py` for the [E16 input experiment](design/E16.md). The DOS pipeline uses GNU binutils and DOSBox. Linux also compares all three Wasm variants with the C seed.

For [E17 output and fixups](experiments/E17.md), run `uv run --locked pytest -q -s tests/backend/test_spool.py` to compare the disk-backed and resident filters and print the byte counts. The tests use temporary files. The standalone `node tools/spool.js` commands require unused output paths.

Run `uv run --locked pytest -q tests/backend/test_small.py` for the [E18 guarded and DOS rebuilds](experiments/E18.md). The loader requires GNU ELF binutils. Use `uv run --locked python tests/native/measure18.py` for the six-generation trace or append `4 4` for two generations at 4 KiB. The final generation includes stack tracing and takes longer.

The [E19 XT runs](experiments/E19.md) require private boot media and 86Box. Run `uv run --locked python tools/build19.py` to prepare the public inputs. The probe and timer tests in `tests/dos/test_benchmark.py` use DOSBox without that media.

For [E20 runtime detection](experiments/E20.md), the same small-loader tests exercise reported DOS 2 and later versions. Use `uv run --locked python tests/native/measure18.py --check --dos 2 4 4` to repeat the guarded DOS 2 path with two 4 KiB generations.

For [E21 on booted MS-DOS 2.00](experiments/E21.md#repeat-locally), prepare the pinned system files and tools with `uv run --locked python tools/build21.py`. Run `node tools/bench86.mjs xt dos2 64` for the standard loader or `node tools/bench86.mjs pc dos2-17 48` for the smaller code slot.

Use a POSIX shell on Linux x86-64 for the complete decoder build.

```sh
mkdir -p build
gcc -Os -std=c99 seed/back.c -o build/back
uv run python tools/build07.py
cmp build/decode.wasm bootstrap/decode.wasm
cmp build/TWD.EXE bootstrap/TWD.EXE
cmp build/frontend.rpt tests/fixtures/frontend.rpt
cmp build/decoder.rpt tests/fixtures/decoder.rpt
```

For a quick report without a native build, run `node tools/decode.js < bootstrap/module.wasm`. Redirect binary data with a POSIX shell or Windows cmd. The decoder treats the input as data.

To rebuild the DOS compiler from the reference 8086 image, run `uv run python tools/dos06.py` and compare `build/TWC.EXE` with `bootstrap/TWC.EXE`. To regenerate that raw image from Wasm, use `build/back 86d build/module86d.bin < bootstrap/module.wasm` and compare with `tests/fixtures/module86d.bin`.

On Windows, point `AS`, `LD` and `NM` at the GNU ELF cross tools. Each variable holds one executable path. For example, with the MSYS2 UCRT64 x86_64-elf tools installed under the default prefix, use PowerShell.

```powershell
$env:AS = 'C:\msys64\ucrt64\bin\x86_64-elf-as.exe'
$env:LD = 'C:\msys64\ucrt64\bin\x86_64-elf-ld.exe'
$env:NM = 'C:\msys64\ucrt64\bin\x86_64-elf-nm.exe'
uv run --locked pytest -m binutils
```

For repeat runs, save the executable paths as single-quoted assignments such as `AS='C:\msys64\ucrt64\bin\x86_64-elf-as.exe'` in an ignored file under `build/`. Load it with `uv run --locked --env-file build/local.env pytest -q -rs`.

The assembler needs `--32 --divide` to interpret paragraph calculations such as `(.-start)/16` correctly on generic ELF targets. The linker needs `elf_i386`. The tests compare the complete executables, including headers. DOSBox-X gets unattended startup flags when the executable is named dosbox-x.

## What belongs in Git

- [src](../src/) contains TurboWAT sources and host adapters. [seed](../seed/) contains the independent C frontend and native generator.
- [bootstrap](../bootstrap/) holds runnable starting points. [tests/fixtures](../tests/fixtures/) holds known inputs and expected outputs, including raw images for the private harness ABI. Review changes to these files independently of the generators.
- [web](../web/) ships the current self-contained editor and inspector. Rebuild with `uv run python tools/demo05.py` and `uv run python tools/demo07.py`. The tests compare both pages byte for byte.
- Generated outputs go under the ignored `build/` directory. Text files use LF on all hosts so redirected reports compare byte for byte. Historical results can be recovered from [release tags](HISTORY.md).
