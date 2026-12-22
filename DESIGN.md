# TurboWAT E06 · 8086 engineering notes

22 December 2026

## A. Full near segment

For an intra-segment transfer with a two-byte displacement field at offset p, write the low 16 bits of destination − (p + 2). Addition to IP wraps within CS. This applies to near calls and jumps, including a backward edge spanning more than 32,767 bytes. A conditional exit uses an inverted short condition over a near jump. The short instruction itself still has limited reach.

back.c checks the final size for raw single-segment images and each function for relocatable output. build.py checks the entire aligned DOS load image including the adapter. The MZ file header lives outside that limit. A failed build can leave an invalid partial output. Check the process status before using it.

The 65,535 and 65,536 byte raw cases in test06.py execute with zero and nonzero input. Each contains three wrapped fixups, covering an exit, a loop back edge and a call. The near-full Unicorn harness stops at the entry stub's final return instruction to keep all offsets available to generated code. It checks the restored stack before that return. DOSBox also runs an exact 65,536-byte aligned image made by padding the compiler after its last instruction. The 65,537-byte raw case and an overfull aligned MZ are rejected. These are separate tests of address reach and loader layout.

## B. Where the bytes went

Same input module.wasm for every build. Byte counts are disjoint. Frame setup includes initialization. The residual category includes entry, branches and other control code. Helper bodies and calls to them belong to their operation category.

| Category | 86 baseline | 86c compact | 86d dense | Saved vs 86c |
|---|---:|---:|---:|---:|
| Local access | 6,904 | 6,582 | 5,898 | 684 |
| Integer literals | 5,488 | 5,304 | 3,686 | 1,618 |
| Arithmetic and comparisons | 7,916 | 7,686 | 1,744 | 5,942 |
| Fused increments | 0 | 184 | 184 | 0 |
| Checked memory | 5,512 | 5,512 | 593 | 4,919 |
| Frame setup | 2,566 | 2,566 | 323 | 2,243 |
| Function calls | 970 | 970 | 970 | 0 |
| Epilogues | 248 | 248 | 248 | 0 |
| Entry and control | 1,755 | 1,755 | 1,755 | 0 |
| **Total** | **31,359** | **30,807** | **15,401** | **15,406** |

The complete dense MZ is 15,600 bytes including its 32-byte header. Its 15,568 load bytes leave 49,968 bytes under the aligned single-segment limit. Guest memory still takes 128 KiB with a separate 16 KiB native stack reservation. The compact and dense self-build stack probes reached 404 and 318 bytes below entry SP respectively. These are observed writes. The DOS adapter, loader and OS consume additional resources.

## C. Density versus execution

86d retains the increment recognizer. Parameters use the by-value argument slots above BP. Only other locals need zeroing, with one zero register and two pushes per local. Local stores pop directly into BP-relative words. Zero and sign-extendable constants have short forms.

Arithmetic and zero-offset checked memory operations use lazily emitted leaf routines. The first use emits a call over a short jump, followed by the routine. On return the short jump skips it. Subsequent calls go straight there. The helper pops the return IP into SI, consumes the same operands as the old inline code, leaves results on the operand stack and jumps through SI. It cannot call another helper or overwrite SI. DS and ES still represent independent guest pages. Nonzero static memory offsets retain inline bounds checks. The helper address table is fixed-size. There is no second Wasm pass.

count06.c uses a Unicorn instruction hook during compilation of module.tw. The entry stub and raw functions are included. DOS I/O and startup are excluded. Each execution checks its returned bytes against module.wasm.

| Mode | Instructions executed | Sum of executed instruction lengths | Near calls |
|---|---:|---:|---:|
| 86 | 21,664,899 | 39,483,506 | 114,301 |
| 86c | 21,047,459 | 38,557,346 | 114,301 |
| 86d | 21,498,938 | 38,180,833 | 1,106,437 |

The dense image halves static size at a 2.15% increase in executed instructions over compact. Its near calls rise almost tenfold. Instruction length sums omit prefetch waste and data traffic. The measurements say little about real 8088 bus costs. Keep 86c available until hardware benchmarks settle which operations merit inline copies.

## D. Multiple segments

86m emits whole movable functions to a scratch file. Metadata on stdout contains F records with index and start offset, and C records with caller, function-relative site and earlier callee. The C backend reads the input once. All helper addresses reset at each function boundary. An internal jump remains valid after relocation. The price is duplicate helpers.

segments.py places functions in source order, starting a new paragraph-aligned code segment whenever the next function would exceed the cap. It holds up to 48 function placements and streams the call records again from scratch. The code image and MZ fixups use separate temporary files. Copying uses 4 KiB chunks. The startup adapter occupies its own region in the load image. The segment counts below count generated function segments only.

Every inter-function call has a five-byte slot. Inside the same segment the linker writes PUSH CS, CALL near and a padding NOP. Across segments it writes a direct far CALL and adds an MZ relocation for the segment word. Each callee therefore sees a uniform far return frame. Its first argument offset calculation starts at BP+6 and RETF removes the argument bytes. The startup pointer also needs a relocation. Trap paths exit with DOS status 2. Result mode writes a little-endian i32 to redirected stdout. Compiler mode retains the file interface in E05-DESIGN.md.

| Program | Segment cap | Generated segments | Same-CS calls | Cross-CS calls | MZ relocations | EXE bytes |
|---|---:|---:|---:|---:|---:|---:|
| TWM | 4,096 | 6 | 36 | 158 | 159 | 21,104 |
| BIG | 65,536 | 3 | 2 | 3 | 4 | 115,696 |
| CROSS | 65,536 | 3 | 2 | 3 | 4 | 113,920 |

TWM is a stress build of the frontend. The normal cap would fit it in one segment. BIG is generated by test06.py on the development host. Its executed arithmetic and cross-page memory result matched V8 at 0x12343847. CROSS uses a 32,641-byte source and a 37,987-byte Wasm file so both resident DOS frontends can compile the example. Its 113,920-byte native executable returns 0x12343F4F. The three segment lengths are 37,886, 37,839 and 38,026 bytes. The demo exercises helper calls spanning more than 32 KiB as well as inter-segment calls.

The experimental linker caps load images at 512 KiB and MZ relocation count at 65,535. The OS must also fit both guest pages, stack and loader state. Maximum configured size is not a claim that the program fits conventional memory on a given machine. Individual functions cannot cross segments. The segmented mode targets the import-free profile. GNU as, ld and nm, the C generator and Python linker still run on the development host. DOSBox and Unicorn do not certify physical XT compatibility or speed.

## Verification and next experiment

limits06.txt records exact boundaries, oversized function rejection, relocation targets, an out-of-bounds trap, DOS execution and both full and segmented self-builds. fixed06.txt checks the compiler generations and dense native path. cross06.txt checks the portable example. regression06.txt, expressions06.txt, bodies06.txt, ffi06.txt and dos06.txt cover the prior fixtures and the dense DOS frontend.

The next useful step is a TurboWAT-written Wasm decoder for the actual 28-opcode frontend corpus. Start by validating sections, counting stack depth and matching the C backend's function and call inventory. Keep native code emission, stream refills and self-rebuilding the DOS executable as separate gates.
