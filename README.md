# TurboWAT

Could an IBM XT compile software for a modern workstation?

TurboWAT is an experimental systems language and compiler suite built around that question. The frontend translates a small, statically typed language into standard WebAssembly. A separate backend translates Wasm into native machine code.

**The frontend can rebuild itself.** Under DOSBox, the 15,600-byte DOS compiler produces the same 6,132-byte Wasm frontend as the desktop seed. The native generator is still written in C. [What works today](HANDOFF.md) · [Where this is going](ROADMAP.md)

## Try it offline

Open [the compiler](TurboWAT-E05.html) from a local checkout. Choose **Rebuild compiler** to compile the embedded source twice and compare each generation with the original. Edit a program, run it and save the resulting Wasm.

Open [the inspector](TurboWAT-E07.html) to explore that file, the frontend or the decoder itself. The inspector reads the selected module as data.

## Compile a program

With Node.js and a shell that supports binary redirection, run these commands from the repository root.

```sh
node twc.js < sum.tw > sum.wasm
node -e 'const m = new WebAssembly.Module(require("fs").readFileSync("sum.wasm")); console.log(new WebAssembly.Instance(m).exports.run(12))'
```

[sum.tw](sum.tw) adds the first 12 odd numbers and prints `144` through the host. No package installation is needed.

## Find your way around

| Question | Start here |
|---|---|
| How do I rebuild from source? | [Bootstrap](BOOTSTRAP.md) |
| What can I write today? | [Implemented language](E05-DESIGN.md) and [design draft](TurboWAT-0.7.md) |
| How does the 8086 backend work? | [Native code and segmentation](E06-DESIGN.md) |
| How do I build and test the decoder? | [E07 guide](E07.md) and [decoder design](DESIGN.md) |
| How did we get here? | [Release history](HISTORY.md) |

The native test harness executes machine code. Use trusted fixtures. The decoder accepts a restricted Wasm profile.

A Geoscientific Chaos Union project. The license is still undecided.
