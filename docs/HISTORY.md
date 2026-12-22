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

The historical snapshots include their shipped binaries, reports and demos. An earlier file missing from a later release can be recovered from the corresponding tag. For example, use `git show E02:viewer.py`. Use `git diff E05 E06 -- back.c` to inspect the new 8086 code generation.

## Working tree after E07

The development tree now groups files by purpose. The [development guide](DEVELOPMENT.md) covers current commands. The [experiment notes](experiments/) describe the original flat releases. Superseded language drafts, HTML builds, logs and the full release checksum manifest remain accessible by tag. For example, `git show E07:tests07.txt` prints the decoder results.

To verify the original E07 distribution in a fresh directory with a POSIX shell, run the following from the repository root.

```sh
mkdir -p build/release-E07
git archive E07 | tar -x -C build/release-E07
(cd build/release-E07 && sha256sum -c SHA256SUMS)
```

The [bootstrap guide](bootstrap/BOOTSTRAP.md) explains how to recover the compiler from the current tree.
