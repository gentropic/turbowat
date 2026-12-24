# TW0 text workstation

The [editor](console.tw), [compiler](../../bootstrap/bridge.tw) and
[Wasm translator](translate.tw) run as TW0 programs. The interpreter
is a flat 386 binary. Python and Unicorn model the machine and connect
port zero to your terminal. Use trusted code only. TW0 has no sandbox,
memory protection between guests or interruption budget in interactive mode.

## Start here

From the checkout root on zero-gravitas, use the local environment
for the GNU ELF assembler and linker when building the first kit.

~~~powershell
. ./build/zero-gravitas.ps1
.venv/Scripts/python.exe experiments/tw0/build_console.py build/tw0/console
~~~

Once built, only the kit, console.py, Python and Unicorn are needed to
open the terminal. Use a fresh filename to keep the source on exit.

~~~powershell
.venv/Scripts/python.exe experiments/tw0/console.py build/tw0/console --save build/double.tw
~~~

Enter each line at the prompt. The first run prints 42 and the second
prints 63. The last command exits and saves the edited program.

~~~text
export fn run(n:i32) -> i32 {
    return n*2
}
:run 21
:set 2     return n*3
:list
:build
:run 21
:quit
~~~

Reopen the buffer or publish both compiled files to a new directory.

~~~powershell
.venv/Scripts/python.exe experiments/tw0/console.py build/tw0/console --load build/double.tw
.venv/Scripts/python.exe experiments/tw0/console.py build/tw0/console --load build/double.tw --emit build/double-out
~~~

| Command | Effect |
| --- | --- |
| Ordinary line | Append to the source buffer. A colon in column one starts a command. |
| `:list` | Print the buffer. The first line is line 1. |
| `:set N text` | Replace line N. Omit the space and text after N to delete it. |
| `:undo` | Drop the last line. |
| `:new` | Clear the buffer. |
| `:build` | Compile to Wasm, translate to TW0 and print both byte counts. |
| `:run [n]` | Rebuild, start with cleared data, pass a decimal signed i32 (default 0) and print the result. |
| `:help` | Show the command list. |
| `:quit` or EOF | Exit. Only a clean exit with --save writes a source file. |

The host normalizes CRLF input to LF and supplies a final newline.
Use ASCII. Commands occupy up to 4,095 bytes. The source buffer holds
61,440 bytes including line endings. The bridge language supports i32
functions, local bindings, loops, conditionals and memory operations.
Use an exported `run(i32) -> i32`. The historical bridge limits include
253 functions, eight arguments and 24 local slots including arguments.
Modern language features such as aggregates and methods are outside this subset.

`err N @ P` gives a bridge error number and source byte offset.
`link N` reports a translator error. Common cases include 3 for output
capacity, 5 for an incompatible host import, 6 for an unsupported opcode
and 9 for a missing or incompatible entry. Fix the source and retry.
A running program can read the same input stream as the monitor and
print ASCII bytes. For example, this prints a character and a newline.

~~~text
import "tw0" "out" fn put(c:i32) -> i32
export fn run(n:i32) -> i32 {
    let x = put(n)
    let z = put(10)
    return x
}
:run 65
~~~

## Rebuild from inside TW0

~~~powershell
.venv/Scripts/python.exe experiments/tw0/console.py build/tw0/console --rebuild build/tw0/second-kit
.venv/Scripts/python.exe experiments/tw0/console.py build/tw0/second-kit --rebuild build/tw0/third-kit
~~~

Each invocation boots the monitor with each of the three sources as
terminal input, sends `:build` and `:quit`, and collects the Wasm and TW0
outputs. The host checks the images against their parents, copies the
unchanged native interpreter, then boots the child kit and runs a fresh
program. The [regression tests](../../tests/test_tw0.py) also compare
the Wasm to independent V8 execution and run an exported program in V8.

The initial [builder](build_console.py) assembles the core and uses
Python lowering on the frozen seed, bridge and first translator.
Subsequent guest builds need neither the Python translator nor an
assembler. Rebuilding the 386 interpreter itself still requires binutils.
The modern native TurboWAT kit remains a separate bootstrap target.

## Machine notes

| Component | Bytes |
| --- | ---: |
| 386 interpreter, including dispatch, serial I/O and nested calls | 229 |
| Bootstrap compiler | 6,659 |
| Wasm translator | 2,677 |
| Editor and command loop | 1,903 |
| Total binary kit | 11,468 |

Console images use the [base encoding](README.md#machine-card) with
three additional opcodes. Short constants now start at 26 (−29).
Use the matching core. The translator recognizes only the trusted
bridge's emitted Wasm layout and resolves earlier functions by index.
It uses a linked list of forward jumps in the unfinished output.
It assumes valid code and is unsuitable for untrusted modules.

| Opcode | Wasm import | Semantics |
| --- | --- | --- |
| 23 | tw0.in | Read one byte or −1 at EOF. |
| 24 | tw0.out | Write the low byte and return the original word. |
| 25 | tw0.exec | Execute a trusted image given code offset, data offset, byte count to clear and one argument. |

EXEC saves the current PC and data base on the shared stack and
interprets bytecode at the requested offset. STOP restores the parent
and returns the result. A zero return PC halts the outer monitor.
The host initializes the stack with compiler image length above two
zero words. The only live terminal hooks implement x86 IN and OUT.

The harness maps 320 KiB of workspace plus a separate 64 KiB stack.
These are reservations, not measured minimum requirements.

| Data offset | Purpose |
| ---: | --- |
| 0 | Editor commands and compiler scratch. Words 32/36 publish Wasm and TW0 sizes, word 40 publishes source length on exit. |
| 4096 | Source retained across builds |
| 65536 | Translator scratch |
| 69632 | Compiler output and translator input, up to 61,440 bytes |
| 131072 | Generated TW0 program, up to 65,536 bytes |
| 196608 | Two clean Wasm pages for the application |
| 327680 | Read-only compiler followed by translator |

The monitor image has its own read-only mapping. Native x86 executes
only in the interpreter page. File paths are selected by the terminal
host. Guest code has no filesystem calls.
