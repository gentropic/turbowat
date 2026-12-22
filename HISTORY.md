# TurboWAT repository history

The first eight commits reconstruct the published experiment snapshots from their ZIP archives. Dates record the import. Each annotated tag contains the release tree with only the enclosing archive directory removed. The original ZIP SHA-256 is in its commit message. Intermediate edits, original development times and an earlier Git history were unavailable.

| Tag | Milestone | Files |
|---|---|---:|
| E01 | Establish the C seed and streaming Wasm-to-native experiment | 8 |
| E02 | Compile and exercise the TurboWAT-written lexer | 15 |
| E02.5 | Add platform imports, callbacks and four host adapters | 32 |
| E03 | Compile expressions to Wasm with a bounded operator stack | 40 |
| E04 | Emit complete function bodies and structured control flow | 57 |
| E05 | Generate whole modules and reproduce the frontend from source | 79 |
| E06 | Shrink 8086 code and link multiple DOS code segments | 104 |
| E07 | Decode the Wasm bootstrap profile in TurboWAT | 130 |

The historical snapshots include their shipped binaries, reports and demos. An earlier file missing from a later release can be recovered from the corresponding tag. For example, use `git show E02:viewer.py`. Use `git diff E05 E06 -- back.c` to inspect the new 8086 code generation. On main, the E07 release README is now E07.md. Its filename in SHA256SUMS changed accordingly. The manifest covers the release files only.

The release tags are immutable snapshots. The handoff bundle also includes the repository documentation on main.
