# Five programs we want to write

[TurboWAT 0.9](../README.md) · [Compiler coverage](../GAPS.md) · [Roadmap](../../../../ROADMAP.md#writing-turbowat)

Read the sources first. These are complete design examples with proposed library contracts. The utility and editor are applications. The kernel, device driver and compiler routine expose typed entries for a caller. None of the five whole files builds with the current compiler. One helper [runs today](#compiler-output-without-a-partial-write).

| Source | Entry | What the reader needs to know |
| --- | --- | --- |
| [show.tw](show.tw) | Three script lines | Copy one file to standard output, preserving every byte |
| [lag.tw](lag.tw) | `lag` | Estimate a semivariogram at a chosen range of distances |
| [glyph.tw](glyph.tw) | `main` | Draw a character and save eight bytes |
| [panel.tw](panel.tw) | `display` | Send those bytes to a simulated display with a bounded wait |
| [uleb.tw](uleb.tw) | `emitU32` | Encode a Wasm unsigned integer into caller storage |

## A small utility

```tw
import io
let path = try io.singlePath()
try io.copyFile(path, io.stdout)
```

The only new syntax here is executable statements in the entry module. For comparison, the same application with an explicit entry is:

```tw
import io

export fn main() -> Result[void,io.Error] {
    let path = try io.singlePath()
    return io.copyFile(path, io.stdout)
}
```

`singlePath()` returns `Result[str,io.Error]` with a borrowed UTF-8 argument. Require exactly one path. `copyFile` opens it, streams through bounded scratch, handles short writes and closes on both exits. It reports the first error, including a failed close after successful copying. Standard output is borrowed. A later failure cannot undo earlier bytes. Neither version needs a whole-file buffer.

**Proposed script policy.** The launcher supplies arguments and streams, maps success to status zero and reports a failure once on standard error with nonzero status. Reject an explicit entry alongside executable statements. Reject import of a script before any I/O. Preserve the original lines in diagnostics. A browser must request access to the chosen input through its workspace adapter.

**Try breaking it.** Copy `00 FF 0A`. Expect the same three bytes without an extra newline. With no path, expect no file open and no stdout. Removing the second `try` should diagnose an ignored result on line 3. The largest convenience comes from a useful streaming library routine. Entry sugar saves only the wrapper.

## A geostatistics kernel

[lag.tw](lag.tw) visits each unordered pair once. It bins by squared Euclidean distance and divides the sum of squared grade differences by twice the number of included pairs. The interval includes its lower endpoint and excludes its upper endpoint. The input is borrowed, scratch is constant and time is quadratic. No pair list or distance matrix is allocated.

Use three samples in order, written as `(x,y,grade)`. They are `(0,0,2)`, `(3,0,4)` and `(0,4,8)`.

| Call on those samples | Expected outcome |
| --- | --- |
| `lag(s,lower=3,upper=5)` | Two pairs, gamma = (4 + 36) / 4 = 10 |
| `lag(s,lower=5,upper=6)` | One pair, gamma = 16 / 2 = 8 |
| `lag(s,upper=3)` | `Ok(None)`, a valid empty band |
| `lag(s,lower=5,upper=5)` | `Err(InvalidBand)` |

`linear.vec2` constructs a pair of f64 coordinates. The experimental `delta @ delta` means `linear.dot(delta,delta)`, evaluated as `dx*dx + dy*dy`. The latter spelling needs no operator extension. Hover or an explanation query should point to exactly that declaration. In this particular kernel `delta.lengthSquared()` would express the intent even better. Compare a matrix transform before adopting operator syntax on this evidence alone.

**Try breaking it.** Move the conversion outside `b.x - a.x`. For the extreme i32 endpoints that wraps before conversion. Keeping each conversion inside avoids integer overflow. Squared distances and totals still use rounded f64 operations. Very large near-boundary inputs can change bins through rounding. This example specifies a floating computation, with no exact-distance guarantee. `checkedAdd` is the proposed unsigned checked intrinsic. Pair-count overflow and an empty band are different outcomes.

## An eight-byte integration test

[glyph.tw](glyph.tw) edits a blank grid. The cursor starts at the upper left. Use lowercase `h j k l` for left, down, up and right. Space toggles ink, `c` clears, Enter saves and Escape cancels. Row zero is first. Bit seven is the leftmost pixel.

Press Space, `l`, `j`, Space, Enter. The cursor is drawn separately from the ink.

```text
#.......
.#......
........
........
........
........
........
........

80 40 00 00 00 00 00 00
```

The proposed `screen` adapter owns the interactive terminal or browser canvas. `open` yields a session or `screen.Error`. `label` and `cell` synchronously update a local view. `present` flushes it. `key` waits for a normalized byte, mapping Escape to 27 and Enter to 13. The latter two operations return results with the same error type. `restore` consumes the session and is infallible under this adapter contract. `writeAll` writes a borrowed byte slice to the binary output channel after restoration.

The deferred block in `draw` reads the owner at exit. Capturing it by value in `defer screen.restore(view)` would move it too early. A successful open must be paired with one restore on save, cancellation or returned input/display failure. On cancellation write nothing. The adapter must handle external teardown independently on a fatal trap.

**Try breaking it.** Hold left and up at the origin. The cursor stays put. Removing either lower-bound guard would permit a byte to wrap to 255. A simple warning about that subtraction would be more useful than a generic suggestion to disable wrapping.

### Simulated panel protocol

Pass the eight bytes by value to [panel.tw](panel.tw). The imported `panel` service represents a fictional device. It requires exclusive access while a frame is being sent. Status reads are observable, ordered and fresh. Bit 7 indicates offline and wins over bit 0, which grants one immediately following row or latch command. Other bits are ignored. Commands are synchronous and infallible once granted. Each row replaces a shadow byte. Only the latch publishes a frame. The next transaction always replaces every row, including after a partial transfer.

| Host responses | Budget per command | Expected trace |
| --- | --- | --- |
| Always ready | 1 | Nine reads, eight writes in row order, one latch |
| Busy then ready for each command | 2 | Eighteen reads, same writes and latch |
| Ready eight times then busy twice | 2 | Eight shadow writes, `Timeout`, old frame visible |
| First status `81` hex | 1 | `Offline`, no writes |
| Any | 0 | `Timeout` without reading the device |

**Try breaking it.** Delete the final wait. A test host should reject an ungranted latch. The status masks also expose a missing design detail. How can an adapter give a raw byte a nominal bit-field type? Keep the masks until there is a checked, documented representation bridge. No board-specific register assumptions are needed.

## Compiler output without a partial write

[uleb.tw](uleb.tw) groups a u32 into seven payload bits per byte, least significant first. The high bit marks continuation. Five bytes suffice for all 32 bits. The helper returns a fixed array and its used length. The public routine checks the entire destination before copying.

| Value | Bytes, hexadecimal |
| --- | --- |
| 0 | 00 |
| 127 | 7F |
| 128 | 80 01 |
| 624485 | E5 8E 26 |
| 4294967295 | FF FF FF FF 0F |

**Try breaking it.** Give 624485 a two-byte destination initialized to `AA BB`. Require `Err(3)` with both bytes unchanged. With four bytes, return `Ok(3)` and leave the fourth untouched. A caller receiving `Result[usize,usize]` must distinguish the tag even though the payload types agree. If this becomes a public library API, `Err(NeedSpace(3))` may read better.

### What runs today

From the repository root run

```sh
node docs/language/0.9/aspirations/verify-encoder.cjs
```

The [host check](verify-encoder.cjs) compiles the unchanged `encode` helper with a legacy frame directive and scalar test entry. It checks continuation bits, shortest length and reconstruction for all 65,536 values through 65535 plus seven boundary and example values. It does not exercise the mutable output slice. That test belongs to the future 0.9 path.

## What these programs suggest

1. Build the useful library contracts first. The script and the numerical kernel each have a concise spelling without their proposed syntax extension.
2. Make ownership errors explain timing. Point to capture, the later borrow and a possible deferred block. The glyph editor needs a clear rule even though it uses a single resource.
3. Separate application data from the UI and hardware service. One byte fixture tests a terminal, a browser adapter and a simulated panel. This makes a good first [browser workstation](../../../../ROADMAP.md#self-contained-browser-workstation) demonstration.
4. Keep checking useful subsets as they become executable. The next test should call `emitU32` through a real mutable slice and verify the unchanged short buffer. Keep the historical compiler fixture until both paths agree.
