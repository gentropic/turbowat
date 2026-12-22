# TurboWAT design notes · E02.5

22 December 2026 · Decisions for this experiment and constraints on the next one

## 01 · Put the boundary in the Wasm

One program should be able to call a service on four systems without learning any of their native calling conventions. We tested two services. Both are synchronous. An instance is single-threaded.

| Direction | Type | Contract |
|---|---|---|
| Host → guest | run(i32) → i32 | Launcher supplies zero. Low byte of the result is application status. |
| Guest → host | platform.visit(i32) → i32 | Immediately call the same instance's exported on_visit once. Forward argument and result unchanged. |
| Host → guest | on_visit(i32) → i32 | May make another host call while the first is active. Required if visit is imported. |
| Guest → host | platform.write(i32, i32) → i32 | Borrow a byte range for this call. Show all bytes and return count on success, or −1. |

The frontend records imports in the standard import section. A source-level alias has no significance outside the module. A backend resolves module, field and complete signature, independent of declaration order. The native binder has an explicit allowlist. An unknown import cannot accidentally name an assembler symbol. Reordering both declarations and changing the final punctuation are test fixtures.

## 02 · Test a real callback

The input string is constructed by the **guest**. Sixteen bytes are written by run, then visit receives 33. The guest callback writes the exclamation mark and calls write before visit returns. The host has no copy of the greeting in its adapter. Returning 17 from visit without calling back fails the output test.

On Linux a System V AMD64 assembly shim saves the guest memory base, aligns the stack and passes an actual function pointer to c_visit. The callback stub restores the instance's memory base and enters the private ABI. DOS and Win32 use direct assembly trampolines for this fixed callback. JavaScript closes over the Wasm instance. On Win32 this tests guest re-entry and a real stdcall call site separately. The operating system never receives a window procedure.

## 03 · Borrow bytes, never reinterpret offsets as addresses

The 17 bytes start at guest offset 65532. Four live on page 0, thirteen on page 1. Both guest pages are allocated and initially zero. A request must satisfy 1 ≤ length ≤ 255 and unsigned offset ≤ 131072 − length. Reject bytes outside printable ASCII before output. Partial writes can have side effects and produce −1. The service adds no newline. Slices are borrowed only until the call returns.

- DOS copies bytes into a contiguous buffer in its code segment, swapping the guest segment on 16-bit index wrap. It uses INT 21h AH=40h with BX=1, CX=count and DS:DX set to the copy. Carry and short writes are errors. AH=4Ch terminates. The adapter restores DS and ES.
- Windows widens the validated ASCII subset to UTF-16LE and appends a terminator. It pushes four arguments in reverse order, calls MessageBoxW through the import address table and uses ExitProcess. The one scratch buffer is unsuitable for overlapping conversions.
- Linux uses the instance memory directly during a synchronous libc write. The browser decodes a copy and writes DOM text. Neither interprets guest input as markup.

This is a small test contract. A general API will need bytes, encoding and lifetime specified separately. Native addresses, handles and Wasm offsets must be distinct even on machines where all occupy 32 bits.

## 04 · Keep the internal convention private

Operands and arguments are pushed left to right. Each value uses four bytes on i386 or 8086, eight on AMD64. The callee removes arguments. Results use EAX or DX:AX. The guest memory base is RSI on AMD64, ESI on i386 and DS/ES on 8086. Public ABI adapters own register preservation and stack alignment. The internal convention may change independently of the portable module.

Guest address traps go to a target termination stub and end the test process with code 2. Invalid platform.write arguments return −1 without trapping. The launcher maps a returned value to its low byte. Testing found that a native Windows exit originally preserved 0xffffffff where DOS and Linux reported 255. The boundary now normalizes status explicitly. Code 2 is not a unique trap identifier. A production host needs a distinct trap channel, especially for embeddable libraries. Arbitrary callback cycles, concurrent re-entry and unbounded guest stacks are outside the experiment.

## 05 · Keep an assembler temporarily

The native generator produces body.bin and guest.inc. It reserves a fixed jump slot for traps and each import, emits calls to those slots, then writes a tiny assembly description with validated binding labels, body offsets and entry aliases. GNU as copies the pre-encoded body using .incbin and assembles the target adapter. The frontend and backend consume each primary input once. The external assembler and linker have their own passes. This is a bootstrap dependency.

The DOS writer emits an MZ header, no relocation entries and a CS-relative program. The loader allocates two additional 64 KiB pages and a 16 KiB stack. The image generator restricts text to 32,767 bytes including padding and scratch. The Windows writer builds a fixed-base PE32 GUI image at 00400000h with .text, .idata and zero-initialized .bss. It reserves up to 64 KiB of text. The import table, absolute addresses in win.s and fixed data layout are coupled. No relocation directory or ASLR yet. Tiny images contain a lot of zero padding. The structural test accounts for pefile's zero-density heuristic and rejects other parser warnings.

## 06 · Evidence and next decision

The checked-in outputs and logs describe one Linux host. DOSBox ran the MZ via DOS services. The PE test mapped the image by RVA, read its import descriptors, replaced only MessageBoxW and ExitProcess with instrumented stubs, executed i386 code, and verified wide strings, parameters, stack balance and exit behavior. A real Windows loader and USER32 remain untested.

E03 should use the same ordinary import machinery for a cursor-based parser. The first task is a TurboWAT parser that consumes tokens on demand and emits expression instructions into a bounded sink. Compare the resulting bytes against the C seed. Keep platform adapters out of the parser. A separate native milestone should register a real Win32 window class and test nested WndProc messages under Windows before defining general callback annotations.
