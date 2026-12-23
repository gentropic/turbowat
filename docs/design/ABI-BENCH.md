# Direct and area32 call costs

**Recommendation.** Keep published interfaces explicit. For private
calls, start by estimating the cost of both forms per function. Direct
won on size for one and two points. From four points onward, area32
produced smaller code on all three targets in this sample. Treat this
as evidence for a cost model. The crossover can move with the number of
call sites, the result type and the target.

## Reproduce

From the repository root with the [DOS prerequisites](../DEVELOPMENT.md#verification)
available for the second command, run these separately.

~~~sh
node tools/bench-abi.js
uv run --locked python tools/bench_abi.py
~~~

The baseline is 3072c95 on Zero-Gravitas, Ryzen AI 9 HX 370, Windows
x64, Node v24.15.0. The [fixture generator](../../tools/bench-abi.js)
initializes a value, sets a point to (n, 23), passes the value and a
delta of 5, mutates the callee's copy and returns its coordinate sum.
Adding the caller's original x must give 2n + 28. Both forms return a
scalar so the operation also works with direct exports. The scene here
differs from [the record-returning example](ABI.md#generated-private-area32-calls).

Times below are nanoseconds per complete warmed Wasm run, including JS
entry, initialization, the call and the final read. Each process warms
power-of-two batches until one takes at least 5 ms, checks the sum of
every batch and reports quartiles over 21 samples, reversing case order
between rounds. Tables show the median of three process medians. Small
differences can be noise. These timings exclude compilation and linking.
Native execution under Unicorn checks correctness and storage only.

## Private calls

Each pair is **direct / area32**. Direct here means the existing framed
private call, including the trailing frame base. A point has two words.
A polygon holds 16 points and a count. Both receive one extra delta word.

| Value | Wasm bytes | Node ns | 8086 bytes (-Oz) | x86-64 bytes |
| --- | ---: | ---: | ---: | ---: |
| Point | 268 / 326 | 9.0 / 8.8 | 582 / 733 | 863 / 1,127 |
| 2 points | 350 / 364 | 11.0 / 9.6 | 779 / 832 | 1,160 / 1,208 |
| 4 points | 438 / 365 | 13.1 / 12.3 | 975 / 832 | 1,592 / 1,208 |
| 8 points | 616 / 372 | 18.8 / 16.1 | 1,367 / 832 | 2,468 / 1,208 |
| Polygon | 1,032 / 380 | 32.0 / 23.1 | 2,221 / 845 | 4,559 / 1,247 |
| 10 polygons | 8,706 / 379 | 251.2 / 197.4 | 17,355 / 832 | 40,160 / 1,208 |
| 30 polygons | 25,866 / 379 | 969.3 / 610.6 | 51,015 / 832 | 119,360 / 1,208 |
| 100 polygons | 88,439 / 394 | rejected / 2,018.6 | overflow / 832 | 396,560 / 1,208 |

The DOS compiler emitted the 88,439-byte module. Node reported 3,302
parameters against its 1,000-parameter limit. The 8086 emitter filled
its 65,536-byte code buffer. The x86-64 emitter consumed that same Wasm
and the resulting code executed correctly. Keep target feasibility
separate from language validity.

| Value | 8086 stack bytes | x86-64 stack bytes | DOS compiler scratch file bytes |
| --- | ---: | ---: | ---: |
| Point | 70 / 90 | 152 / 160 | 1,792 / 1,792 |
| 2 points | 78 / 90 | 176 / 160 | 1,792 / 1,792 |
| 4 points | 94 / 90 | 224 / 160 | 2,816 / 1,792 |
| 8 points | 126 / 90 | 320 / 160 | 4,864 / 1,792 |
| Polygon | 194 / 90 | 524 / 160 | 9,216 / 1,792 |
| 10 polygons | 1,382 / 90 | 4,088 / 160 | 85,248 / 1,792 |
| 30 polygons | 4,022 / 90 | 12,008 / 160 | 254,208 / 1,792 |
| 100 polygons | unavailable / 90 | 39,728 / 160 | 845,568 / 1,792 |

Stack figures measure the deepest observed write below the entry stack
pointer. They exclude unwritten reservations. Code sizes cover whole
images without executable wrappers. For a value of B bytes, both private
forms keep B original bytes plus one B-byte snapshot in linear memory.
Direct sends the leaves on the operand stack and materializes them in
the callee. Area32 lends the snapshot to the callee and spends eight
additional bytes on delta and result. This worked out to 26,408 bytes
for 100 polygons. The benchmark checks the last changed word of each
guest memory independently using a sentinel.

The [DOS 2 benchmark](../../tools/bench_abi.py) used 22,032 process bytes
and touched 502 stack bytes for each compilation. It compares compiler
outputs byte for byte whenever Node accepts the module. For 100 polygons
the direct build read 23,341,745 code bytes including overlay reloads,
read 942,152 scratch bytes and wrote 510,940. Area32 read 365,793 code
bytes, read 13,120 scratch bytes and wrote 4,052. These are logical DOS
file operations, independent of hardware caching and floppy seek time.

## Separate Wasm memories

| Value and form | Client + provider Wasm bytes | Client + provider linear bytes touched | Node ns |
| --- | ---: | ---: | ---: |
| Point direct | 137 + 96 | 0 + 0 | 32.7 |
| Point area32 | 235 + 220 | 24 + 16 | 311.1 |
| Polygon area32 | 279 + 230 | 272 + 140 | 318.8 |
| 10 polygons area32 | 274 + 234 | 2,648 + 1,328 | 528.5 |
| 30 polygons area32 | 274 + 234 | 7,928 + 3,968 | 982.4 |
| 100 polygons area32 | 284 + 239 | 26,408 + 13,208 | 2,460.1 |

The direct point uses scalar locals. The other direct clients hit
diagnostic 26 because unframed imports exclude array-backed local storage.
The benchmark reports these cases separately. There is no paired speed
comparison for linked arrays. The Node bridge copies B + 4 input bytes
into the other memory and four output bytes back. The client also creates
the initial snapshot. A small point pays substantial fixed bridge costs.

## Mixed private example

The [mixed fixture](../../examples/abi/mixed.tw) uses direct helpers for
points and area32 for a scene. Removing its four private modifiers and
switching the module to `frames area32` gives an all-area control. Both
return 2442 for input 5. These measurements compare the same source
operation with an aggregate result, unlike the scalar timing cases above.

| Convention | Wasm bytes | 8086 bytes (-Oz) | x86-64 bytes | Linear bytes touched |
| --- | ---: | ---: | ---: | ---: |
| All area32 | 1,018 | 2,283 | 3,566 | 26,452 |
| Mixed | 783 | 1,726 | 2,792 | 26,432 |

The all-direct version exceeds Node's signature limit for the scene.

## Selection policy to try next

1. Exclude forms that cannot preserve the signature, fit the frame or run
   on the target. Keep a clear error when neither fits. A smaller code
   image can still cost extra live frame bytes at every recursion level.
2. Estimate direct expansion from scalar leaves and area expansion from
   copy loops, checks and bytes staged. Start with the one-call-site
   estimate available during signature parsing. Keep a deterministic
   override for size or speed experiments.
3. Before changing defaults, compare several call sites per function,
   recursive depth and aggregate results.
   Keep the published form stable across compiler versions. A link
   requiring a different convention needs a declared adapter.
