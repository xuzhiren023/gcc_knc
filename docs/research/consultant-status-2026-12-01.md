# GCC-KNC status update for the consultant, 1 December 2026, 14:00 EST

GCC-KNC is a GCC 16.2 port for the Intel Xeon Phi x100 (Knights Corner, k1om, IMCI). The goal is automatic acceleration of **unchanged** C, C++ and Fortran source. Results are exact by default (bit-identical to the serial KNC build). Reassociation is allowed only when the user passes GCC's fast-math options (ADR-0022). No KNC-specific learning is required of users: upstream GCC options drive everything (ADR-0023).

## What changed since your review

**Owner priorities, now binding:**
1. **Code strata.** Auto-parallelization must work across six code strata: H tuned HPC, S scientific, **N naive or untuned code (first)**, C abstraction-heavy C++, G generated code, and B branch-heavy code. A census dominated by a few HPC benchmarks is not the measure.
2. **x64 code.** Most code GCC-KNC will meet is written, and often tuned, for x64. It must build unchanged and run well.
3. **Established techniques first.** Prefer techniques that ICC, SUIF, Polly or upstream GCC have already shown, over inventing new ones.

**Delivered (merged), with measured results on the card:**

| Area | What was delivered |
|---|---|
| Runtime-guarded SpMV | Live overlap inspection, one team for inspection and compute: HPCG 104³ SpMV 39.5x, exact. |
| Dependency-level Gauss-Seidel | Compiler recognition of in-place CSR sweeps plus a level-scheduling runtime: SYMGS 7.8x, and whole HPCG **7.7x** with the SpMV work. Bit-exact and VALID. It fires only on HPCG and counts through a stated share (35.6% of census seconds). |
| Thread-count cost model | Prices serial and 1-4 threads per core from card measurements, and places dense teams on exactly the cores chosen. |
| Earlier | Scratch-row privatization (NPB-MG 3.1x), worker-count-independent results, two-level and indirect prefetch, size-guarded streaming stores. |

**Corrections to your gap table:**
- Gauss-Seidel scheduling is implemented, not just feasibility. GS+SpMV phase fusion is not done.
- The runtime temporal/non-temporal store guard already exists (S8-13).
- The masked alignment peel was a measured NO-GO.
- Small-matrix 2-D vectorization is opt-in, with under 0.3% hot share.
- Coordinated multi-stage prefetching was already inventoried and parked for lack of a measured bottleneck.

**Found today:**
- **Wrong code inherited from upstream GCC:** parloops parallelized flattened `c[i*n+j]` nests with overlapping rows. It reproduces on GCC 14.4, and on KNC gave up to 13,824 wrong elements. It is fixed with a runtime row-width guard, and an upstream report is planned.
- **Capability audit against ICC, Polly, upstream GCC and SUIF:** the inherited GCC 16 parallelizer lacks several classic mechanisms:
  - call effects beyond `const`;
  - array privatization;
  - reductions under an `if`;
  - histogram reductions;
  - signed and memory-location reductions;
  - bounds-aware dependence tests;
  - argmin/argmax.
- **Strata audit (hand-written probes):** about 54% of naive-code probe loops and 53% of C++ ones parallelize today, but only 37% of branch-heavy ones. x64-tuned code fares worst: intrinsic headers do not even compile, and `-march=native` silently emits AVX.
- **Two new mechanisms worked in tests but fired on nothing real:**
  - an exact ordered fold for NPB-EP declined because the x87 rounding point cannot be proven;
  - interprocedural call effects (ipa-modref) found zero new loops on the old corpus.

  Lesson: every mechanism is now measured on a stratified corpus before it merges.
- **Development corpus:** 60 open-source programs downloaded across the six strata (C 34, C++ 20, Fortran 6). 68% carry x64-specific features. Builds and a reach harness are in progress.
- **Fused multiply-add:** measured on the card. FMA is up to 1.9x faster on dot products and dependent chains, but differs from x64 SSE2 results in 42% of general cases. It is bit-identical only where the compiler proves the product exact.

**In progress:**
- The Milestone B gate on the full panel (about 12 card hours tonight).
- Integer reductions as people write them: under `if`, signed, into globals and struct fields.
- All x86 intrinsic headers includable.
- x64 build flags accepted (`-march=native` maps to knc; `-mavx2` is accepted and ignored).
- **x64 SIMD plan:** SIMDe (MIT) as the single compatibility tier for SSE through AVX2. A later sprint adds 128-bit vector support on IMCI and a lane-split step that re-widens SSE loops to 512 bits.

**Not to revisit:**
- virtual single-lane IMCI (S16-105);
- synthetic big core (S16-106);
- LUT low-bit kernels;
- numerical reorderings without authorization (multicolor, renumbering, format changes);
- hand-rewritten applications counted as compiler results.

## What we would like you to find

Literature on **automatic** compiler optimization for KNC, or directly transferable to it. Weight it towards ordinary code, not tuned HPC kernels. Most useful:

1. **Automatic parallelization of ordinary code:**
   - legality for loops with calls, conditionals, pointer parameters and globals;
   - runtime versioning and inspector guards;
   - privatization and reductions as real code writes them;
   - evaluations on general-purpose benchmark suites, not only HPC.
2. **Automatic vectorization of irregular and branch-heavy code:**
   - if-conversion;
   - masked execution;
   - compress/expand without AVX-512 (KNC has `vpackstore`/`vloadunpack`);
   - automatic filtering, partitioning and search recognition;
   - grouped gathers and in-register rearrangement done by a compiler.
3. **Running x86 SIMD intrinsic code on a different or wider SIMD ISA:**
   - binary or source translation of SSE/AVX to wider vectors;
   - re-vectorizing narrow-vector code;
   - experience with SIMDe or similar layers and their performance.
4. **Cost models and profitability for many-core autoparallelization:** thread count, placement, small trip counts, fork cost on in-order SMT cores.
5. **Exact (reproducible) parallel FP reductions** and ordered folds that compilers implement automatically.

For each paper, please state:
- KNC, KNL or a general CPU;
- automatic compiler transformation, or hand rewrite, special API or library;
- the numerical contract (bit-exact, reassociated, or algorithm-changing);
- the benchmark population (HPC kernels or general code);
- the measured gain against which baseline.

Papers that report only hand rewrites are useful as references, but please mark them as such.
