# TurboWAT

Could an IBM XT compile software for a modern workstation?

TurboWAT is an experimental systems language and compiler suite built around that question. The frontend translates a small, statically typed language into standard WebAssembly. A separate backend translates Wasm into native machine code.

**The frontend can rebuild itself.** On an [emulated IBM XT](docs/experiments/E07.6.md), the 15,600-byte DOS compiler produces the same 6,132-byte Wasm frontend as the desktop seed. The [native emitter written in TurboWAT](docs/design/E10.md) supports direct calls and reproduced its own 20,844-byte 8086 image on the emulated XT. Building the DOS executables still uses a host assembler, linker and Python. [What works today](docs/HANDOFF.md) · [Where this is going](ROADMAP.md)

## Try it offline

Open [the compiler](web/TurboWAT-E05.html) from a local checkout. Choose **Rebuild compiler** to compile the embedded source twice and compare each generation with the original. Edit a program, run it and save the resulting Wasm.

Open [the inspector](web/TurboWAT-E07.html) to explore that file, the frontend or the decoder itself. The inspector reads the selected module as data.

## Compile a program

With Node.js and a shell that supports binary redirection, run these commands from the repository root.

```sh
mkdir -p build
node tools/twc.js < examples/sum.tw > build/sum.wasm
node -e 'const m = new WebAssembly.Module(require("fs").readFileSync("build/sum.wasm")); console.log(new WebAssembly.Instance(m).exports.run(12))'
```

[sum.tw](examples/sum.tw) adds the first 12 odd numbers and prints `144` through the host. No package installation is needed.

On Windows, use `cmd /c "if not exist build mkdir build"` followed by `cmd /c "node tools/twc.js < examples/sum.tw > build/sum.wasm"` in PowerShell. The same Node command above runs the result.

## Emit a native function

From the repository root in a POSIX shell, compile [sum.tw](examples/sum.tw) and translate it to 8086 machine code.

```sh
mkdir -p build
node tools/twc.js < examples/sum.tw | node tools/emit86.js > build/sum.bin
```

The 243-byte result is a callable image for the [test harness](tests/native/check.py). It needs a caller to supply the argument in DX:AX. For a multi-function example, try [calls.tw](examples/calls.tw). The [E10 guide](docs/design/E10.md) explains how to build the baseline DOS tools without C and verify the native rebuild.

## Working on the compiler

Start at [module.tw](src/frontend/module.tw) for the frontend or [decode.tw](src/backend/decode.tw) for the decoder. The [C seed](seed/) and [bootstrap binaries](bootstrap/) give independent starting points. Platform adapters live in [src/adapters/](src/adapters/).

With Node and uv installed, run `uv run --locked pytest -q -rs` from the repository root. See the [development guide](docs/DEVELOPMENT.md) for optional tools, test groups and build outputs.

## Find your way around

| Question | Start here |
|---|---|
| How do I rebuild from source? | [Bootstrap](docs/bootstrap/BOOTSTRAP.md) |
| What can I write today? | [Implemented language](docs/design/E05-DESIGN.md) and [design draft](docs/language/TurboWAT-0.7.md) |
| How does the 8086 backend work? | [Native code and segmentation](docs/design/E06-DESIGN.md) |
| How do I build and test the decoder? | [Development guide](docs/DEVELOPMENT.md) and [decoder design](docs/design/DESIGN.md) |
| How did we get here? | [Release history](docs/HISTORY.md) |

The native test harness executes machine code. Use trusted fixtures. The decoder accepts a restricted Wasm profile.

A Geoscientific Chaos Union project. The license is still undecided.
