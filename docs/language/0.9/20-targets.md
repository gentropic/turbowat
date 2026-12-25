# 20. Profiles and capabilities

[TurboWAT 0.9](README.md) · 0.9 draft · [Compiler gaps](GAPS.md)

**Specified.** A profile records minimum facilities for an application or recovery path. It cannot change the meaning of a common operation. A compiler may run on a narrower machine than its output. Host pointer width, physical processor width and the width of a guest linear address are separate decisions.

**Specified.** BOOT1, Systems and Scientific are composable capability bundles for one language. Infer requirements from selected operations and dependencies. Explicit requirements can demand a facility or acceleration. A library needing floating arithmetic implies no file system. A program needing file access implies no floating hardware. No bundle automatically grants host rights.

Distinguish source operations, instructions present in the emitted Wasm, and native acceleration. For example a processor with narrower registers can implement i64 with several operations. A scalar fallback for a vector kernel must preserve observable behaviour. It cannot satisfy an explicit requirement for hardware SIMD. Reject conflicting widths, incompatible layouts and unsatisfied mandatory facilities before publishing.

**Proposed.** Publish the edition, profile, address width, object layout, call conventions, enabled extensions and required external capabilities with each build. Record the selected lowering of optional operations. Absent an explicit configuration, use Systems with wasm32 and no optional services. A library declares its minimum requirements independently.

| Profile | Required contract | Optional facilities |
| --- | --- | --- |
| BOOT1 | [Recovery subset](E-bootstrap.md), wasm32, i32 operations, explicit workspace and host bindings | A faster equivalent translation path |
| Systems | Sequential chapters 2–16 and 19 within their defined grammar, integer widths through 64, checked memory, core Wasm | Floating point, SIMD, Memory64, shared atomics |
| Scientific | Systems plus f32 and f64 under [17](17-numerics.md), fixed arrays and slices | SIMD, Memory64, numerical libraries |

An open item is never required. A device may meet a profile with software operations. A compiler offering only some required facilities reports that subset. A build requesting scalar semantics may be accelerated without requiring SIMD of the portable artifact. An artifact containing SIMD instructions declares SIMD even if equivalent scalar source exists.

## Selection

1. Fix the target contract before evaluating sizes or target-dependent constants.
2. Collect surface and transitive interface requirements, including reachable helpers and adapters. Check all selected source for validity. Discarding an unused function cannot repair a type error.
3. Reject an unavailable facility with the requesting declaration and dependency path. Choose an equivalent supported fallback where the contract permits one.
4. Validate the actual emitted instruction and import set. Reject mismatched address widths at a shared-memory boundary. Cross-width value copying requires a checked adapter.

For example, `usize` is `u32` in a wasm32 build on a 64-bit host. A Memory64 artifact uses `u64`. A 5 GiB byte array fails the former layout even on a machine with ample RAM. Neither width guarantees available physical storage.

**Open.** Profile identifiers on disk, dependency negotiation syntax and mixed-memory modules need versioning. Historical recovery feasibility does not determine the maximum application size.

---

[Unsafe operations, hardware and FFI](19-boundaries.md) ← · [Contents](README.md) · → [WebAssembly and binary interfaces](21-wasm.md)
