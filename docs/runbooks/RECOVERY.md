# Recovering and changing the compiler

Run commands from the repository root. Use [development setup](../DEVELOPMENT.md)
for Node, uv, GNU ELF binutils and DOSBox-X. The [86Box runbook](86BOX.md)
covers the private boot files, two-floppy machine and fast-forward.
Use trusted inputs. These tests execute native programs.

## Choose the right trial

| Question | Builder | 86Box mode | Expected comparison |
| --- | --- | --- | --- |
| Can the pre-slice suite still recover? | `tools/build50.py` | `recover` or `recover64` | 29 DOS or 22 Linux files |
| Can the checked compilers recover? | `tools/build58.py` | `recover58` or `recover58-linux` | 35 DOS or 22 Linux files |
| Can two arbitrary byte views coexist? | `tools/view59.js` | Use the E59 tests | Wasm, 8086 and x86-64 agree on traps and memory |
| Can the compiler build its own modules? | `tools/build60.py` | `recover60` | 50 DOS files including two compiler generations |
| Can the compiler reload code during nested calls? | `tools/build61.py` | Use the [E61 tests](../experiments/E61.md#checks-and-cost) | Five identical Wasm modules in both overlay layouts |
| Can the same compiler page its name pool? | `tools/build62.py` | Use the [E62 tests](../experiments/E62.md#reproduce) | Identical compiler image and Wasm with both adapters |
| Do typed views fit the same process? | `tools/build63.py` | Use the [E63 tests](../experiments/E63.md#reproduce) | 14,720 bytes paged, 16,000 resident names and error 24 on type mismatch |
| Can DOS link both phases and recover typed tools? | `tools/build64.py` | `recover64-dos`, `recover64-linux` | 37 DOS outputs and 22 Linux cross-build outputs |
| Can DOS compile and run local structures? | `tools/build65.py` | `struct65` | [Staged compiler](../experiments/E65.md#reproduce), error 24 for an unknown field, three matching outputs and exit 127 |
| Can DOS link the smaller structure compiler and run Point? | `tools/build66.py` | `compact66` | [Staged linker and objects](../experiments/E66.md#reproduce), both phase images and three Point outputs match, exit 127 |
| Can DOS compile and run nested structures? | `tools/build67.py` | `nested67` | [Rectangle trial](../experiments/E67.md#reproduce), five outputs match, invalid field status 24 and exit 127 |
| Can DOS compile and run the array example? | `tools/build68.py` | `array68` | [Staged paired overlays](../experiments/E68.md#reproduce), invalid field status 24, exit 127 at index 1 and trap 253 at index 4 |
| Can DOS compile memory-backed arrays and emit 253 functions? | `tools/build69.py` | `frame69` | [Three overlays and wide emitter](../experiments/E69.md#reproduce), six matching files, statuses 24, 127, 253 and 252 |

Use E64 for the two-phase DOS compiler and the matching typed Linux
compiler. E60 and E58 remain available as separate baseline trials.
The same filenames can represent different programs on different kits.
Use a fresh work disk for each. A folder named `ref` always belongs on
the development machine. Never copy reference outputs to the input disks.

## Check a change before booting

~~~sh
uv run --locked python -m pytest -p no:faulthandler -qrs --tb=short tests/backend/test_split60.py -m "not dos"
uv run --locked python -m pytest -p no:faulthandler -qrs --tb=short tests/backend/test_split60.py -m dos
~~~

The first command checks the manifests, code reservations, one-byte
linker refills, and a guarded native compiler rebuilding its five units.
The second runs the complete batch under DOSBox-X. Check the skip
summary. Neither command measures a booted 48 KiB machine.

| Change | Also test |
| --- | --- |
| Overlay gates or shared local loads | `tests/backend/test_overlay61.py` with GNU ELF NM as well as AS and LD |
| Emitter helpers or near calls | `tests/backend/test_compact55.py` and `tests/backend/test_view59.py` |
| Disk staging, bootstrap or loaders | `tests/backend/test_recovery50.py` and `tests/backend/test_recovery58.py` |
| View syntax or proof invalidation | `tests/backend/test_slice54.py`, `tests/backend/test_checked56.py` and `tests/backend/test_view59.py` |

## Recover the typed compiler

Set up the [86Box launcher](86BOX.md#launch-and-verify), including native
fast-forward, before starting the long trials. Run from the checkout.

~~~sh
uv run --locked python tools/build64.py
uv run --locked python -m pytest -p no:faulthandler -qrs -s tests/backend/test_recovery64.py
node tools/bench86.mjs pc recover64-dos 48
node tools/bench86.mjs pc recover64-linux 48
~~~

Use the full mode names. The older `recover64` command still selects the
E50 Linux trial. Each E64 command creates a fresh disk pair. Expect the
native fast-forward message, BOOT, READY, DOS 2, 48 KiB installed and a
23,504-byte largest block. Keep each printed verification path with its
own trial. Substitute those paths in the commands below.

~~~sh
uv run --locked python tests/backend/verify64.py build/e64/dos/verified-...
wsl.exe -d Ubuntu -- python3 tests/backend/verify50.py build/e64/linux/verified-...
~~~

On Linux use the second command starting at `python3`. The first verifier
uses a larger DOSBox host for the two-page filters. The 48 KiB guest
itself checks the typed COM programs. See [E64](../experiments/E64.md)
for the coverage of each trial.

If FIRST fails, check AWC and AWN against the six staged sources and
the two link plans. SECOND recompiles those sources with GEN. Keep
GEN.BIN and FIN.BIN together in the working directory. GEN and PAGE
both need both files. PAGED repeats LEX with the disk-backed name store.
RAN follows checks for compiler status 24, LEN exit 42 and TRAP exit 253.

## Boot the split compiler

~~~sh
uv run --locked python tools/build60.py
node tools/bench86.mjs pc recover60 48
~~~

Inspect `build/e60/dos/files.json` and `A/RECOVER.BAT` for the exact
manifest and commands. Keep A read-only and B current. The runner starts
two fresh images, adds probes and timestamps, and checks the entire A
image for changes. Record READY, END, RAM, final free bytes and the
printed `verified-...` path. Substitute that path in the next command.

~~~sh
uv run --locked python tests/backend/verifydos50.py build/e60/dos/verified-...
~~~

The verifier first checks every output. It then runs the resident
compiler, checked filters and cold and warm demo on a larger DOS host.
Expect 266, status 253 with empty output, the original MOD.WAS and
two identical applications printing A.

## Repeat the Linux cross-build

~~~sh
uv run --locked python tools/build58.py
node tools/bench86.mjs pc recover58-linux 48
~~~

On x86-64 Linux with [scratch file support](../experiments/E46.md),
run `python3 tests/backend/verify50.py build/e58/linux/verified-...`.
From Windows the equivalent is
`wsl.exe -d Ubuntu -- python3 tests/backend/verify50.py build/e58/linux/verified-...`.
Keep the working directory at the same checkout. Verify the six guest
executables, all eight source modules, checked filters and incremental
builds. An earlier run's verified directory can check the verifier but
cannot establish that a new guest run succeeded.

## Find the first broken stage

* **Before AWN** — Compare the failed step with [E58](../experiments/E58.md).
  The tool sources moved to A. Rebuilt BINs and scratch files stay on B.
* **AWN** — Inspect the near linker source and its 18,240-byte reservation.
  AWL remains the segmented application linker. The two are incompatible.
* **GEN** — Check `UNITS.LST` order, import names and arities. STREAM must
  start with the two loader hooks. MODULE exports the unary entry point.
* **AGAIN** — Compare each `.OLD` with its `.WAS` before comparing
  GEN.BIN with AGAIN.BIN. The first differing module narrows the search
  to compilation. Equal modules with unequal images point to linking.
* **END** — Check VIEWS.WAS, the generated BUILD.BAT, the three snapshots
  and APP.EXE. DOS 2 replaces the calling batch when chaining. The
  runner appends an END/FAIL tail for this reason.

Keep [the handoff](../HANDOFF.md), [roadmap](../../ROADMAP.md) and
experiment notes current. Record the smallest tested machine, trusted
inputs, code and process sizes, disk use, skipped checks and exact
reproduction commands. Keep local paths and generated files out of Git.
