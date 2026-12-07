# Sprint 20B: x64 SIMD code on KNC, correct and fast

Adopted 2026-12-01 by the owner: "if we are going to build imci sse it needs to be fast on knc too, so this needs a new sprint before s21's release". It runs after S20 and before the release. The decision record is ADR-0025.

Moves one sprint later in time: S17B was inserted before S18 (owner, 2026-12-01).

## Goal

x64 programs that use SSE or AVX intrinsics build unchanged with GCC-KNC, give x64-identical results, and run at least as fast on KNC as their portable paths.

## Stories (tickets written after the S16-114 inventory)

1. **SSE and SSE2 headers on IMCI, correctness first:** `xmmintrin.h`, `emmintrin.h` and `mmintrin.h` types. Bit-identical results for IEEE operations; approximate estimates documented; MXCSR emulated. This fixes the "x86-64 implies SSE2" programs.
2. **Performance of the intrinsic path:**
   - widening 128-bit intrinsic code across iterations to 512-bit IMCI;
   - autopar through intrinsic loops;
   - mask and shuffle cost.
   The bar is per-program parity or better against the portable path.
3. **SSE3, SSSE3, SSE4.1 and SSE4.2**, by measured use.
4. **AVX, AVX2 and FMA 256-bit headers**, by measured use. These are the common fast paths of modern x64 code.
5. **x64 build report on the development corpus:** per program, whether it builds unedited, which path it took, which switch was needed, and the speed of the intrinsic and portable paths.
6. **Feature-macro policy:** for each header family, whether `__SSE2__`, `__AVX2__` and the others are defined by default, decided from story 5's measurements.

## Entry

- The S16-114 inventory is accepted.
- The development corpus has been downloaded with the owner's approval (`docs/research/dev-corpus-candidates-2026-12-01.md`).

## Re-plan, 2026-12-01 (owner: "agree on your plan")

SIMDe is the single compatibility tier for all x86 SIMD families (ADR-0025 amendment). The stories become:

1. **128-bit vector types on IMCI.** ABI, moves, masked arithmetic, compares, shuffles and unaligned access, so that SIMDe's vector mode compiles and runs at about one instruction per SSE operation. Acceptance also requires `_pd`, `_ps`, `_sd` and `_ss` intrinsic results to be byte-identical to x64, since IMCI lanes round per IEEE operation. S16-127's scalar mode runs these on x87 at 64-bit precision, which gives double rounding and fused-like mul/add (S16-127 review, 2026-12-01; ADR-0003).
2. **Lane-split widening.** Element-wise 128-bit loops become 512-bit loops. A one-week prototype gives a go/no-go decision first.
3. **Hot-operation tuning.** Only for operations S16-117 and the development corpus show to be hot: shuffles, horizontal operations, movemask.
4. **x64 build report and feature-macro approval, per family** (former stories 5 and 6).

Former stories 1, 3 and 4 (hand-written SSE2, SSE3-4.2 and AVX headers) are dropped, because SIMDe covers them.

## Consultant literature review (2026-12-01)

- Keliris (large-integer arithmetic limits on IMCI) is design input to story 3 (hot-operation tuning), for SIMDe's 64-bit multiply and carry operations, only where they are hot.
- The Aleen/Ma constant-stride small-struct layout informs story 2's lane-split refusal rules.

## Consultant review (2026-12-01 14:52 EST)

- **Story 2's one-week prototype gets a second arm: Revec-style direct packing** of isomorphic 128-bit operations, compared with the lane-split.
- **Named refusal rules for re-widening:**
  - horizontal operations;
  - lane-local shuffles;
  - saturating arithmetic;
  - byte compares;
  - scalar-SSE lane preservation;
  - NaN and signed-zero min/max;
  - four 16-byte accesses never authorize one 64-byte load.
- **SIMDe stays in typed vector mode once story 1 lands.** S16-127's scalar mode is interim only.
