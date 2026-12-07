# ADR-0025: x64 SIMD intrinsics run on KNC, correctly and fast

**Status:** Accepted 2026-12-01.

**Owner, 2026-12-01:**
- "Oh! So how should we resolve our imposter issue? Do we need a imci-build sse2?"
- "Yes start now, if we are going to build imci sse it needs to be fast on knc too, so this needs a new sprint before s21's release."
- Earlier the same day: "most of code gcc-knc encountered in real life will be code written primarily for x64, even optimized for them, not for knc."

**Read with:** ADR-0013 (vendor material), ADR-0022 (numerical categories), ADR-0023 (GCC compatibility, zero learning), S1-04 (`-march=knc` has no SSE, AVX, MMX or CMOV).

## Context

- k1om GCC defines `__x86_64__` and does not define `__SSE__` or `__SSE2__`. This is true to the hardware: KNC runs the x86-64 scalar ISA but has no SSE or AVX, only the 512-bit IMCI unit.
- A great deal of x64 code assumes that x86-64 implies SSE2, because every x64 CPU has it. It selects intrinsic code from `__x86_64__` alone.
- The development-corpus research (`docs/research/dev-corpus-candidates-2026-12-01.md`) found seven such programs among 53 candidates. In one of them, minimp3, the generic path can be compiled out, giving silently wrong output.
- More x64 code keys its SIMD paths on `__SSE2__` or `__AVX2__`, or on CPUID at run time. On KNC that code takes its portable path, which is correct.
- GCC already ships a precedent: `gcc/config/rs6000/{mmintrin,xmmintrin,emmintrin,pmmintrin,tmmintrin,smmintrin,nmmintrin,immintrin}.h` implement the x86 intrinsic interface on POWER with GCC's portable vector extensions. They are GPL-3.0+ with the GCC Runtime Library Exception, like the rest of GCC.

## Decision

1. **Keep `__x86_64__`.**
   - KNC is x86-64 for scalar code. Removing the macro would break size checks, x86-64 inline assembly (`rdtsc`, `cpuid`, `bswap`) and ABI-dependent code.
   - Intel's KNC compiler also defined it.
2. **Provide the x64 SIMD intrinsic headers for k1om.**
   - Start with SSE and SSE2. SSE3 to SSE4.2, then AVX, AVX2 and FMA follow by measured use.
   - Implement them with GCC's generic vector code and IMCI, following the rs6000 precedent.
   - A program that includes these headers compiles unchanged and computes the same results as on x64:
     - IEEE arithmetic, conversions, shuffles, integer operations and compares are bit-identical.
     - Instructions whose x64 results are themselves approximate and vary between CPUs (for example the reciprocal and reciprocal-square-root estimates) are documented, and stay within the x64 accuracy specification.
     - MXCSR rounding and flags state is emulated, or documented where it cannot be.
   - Inline assembly with `xmm` or `ymm` registers still fails to compile. That failure is loud, never silent.
3. **It must also be fast (owner).** Translating 128-bit operations one for one uses a quarter of KNC's 512-bit vector unit.
   - Performance work makes the emulated path competitive: for example, widening across loop iterations by SLP or loop vectorization of a scalarized form, letting autopar see through intrinsic loops, and avoiding mask and shuffle overhead.
   - The bar is measured on the development corpus, per program: the intrinsic path must be at least as fast on KNC as the same program's portable path under GCC-KNC autovectorization and autopar.
   - Until a header family meets that bar, its feature macro (`__SSE2__`, `__AVX2__` and so on) stays undefined by default. Programs that dispatch correctly then take the faster portable path, and programs that assume SSE2 still compile and run correctly.
   - Defining the macros by default is decided per family, from measurement.
4. **Provenance (ADR-0013).**
   - The interface comes from GCC's own x86 and rs6000 headers, which are GPL and in our tree.
   - The semantics come from the public Intel SDM, recorded as facts with page references by an inventory ticket.
   - Implementation tickets see only the inventory, GCC's headers and the manuals. No ICC headers, no Intrinsics Guide XML, no copied text.
5. **Scheduling.**
   - The inventory starts now in S17: S16-114.
   - The implementation and the performance work are a new sprint, **S20B**, between S20 and the release. The owner said "before s21's release".
   - The per-program x64 build report on the development corpus (does it build unedited, which path did it take, which switch was needed) runs with that sprint.

## Consequences

- x64 programs with hand-written SSE/AVX intrinsics become buildable and correct on KNC. Their speed is measured, not assumed.
- The x64 auditor in `docs/research/autopar-audit-strata-2026-12-01.md` supplies the first usage data. The S16-114 inventory ranks intrinsics by real use.
- `docs/sprints/SPRINT-20B.md` holds the sprint.

## Amendment, 2026-12-01: x64 build compatibility (owner: "Approve all 8")

These are from the N/C/G/B and x64 strata audit (`docs/research/autopar-audit-strata-2026-12-01.md`, section 4).

1. **x64 `-march`** (`native`, `haswell`, `x86-64-v3` and similar) maps to `knc` with a warning. It never silently emits instructions KNC cannot run.
2. **`-msse*`, `-mavx*` and `-mfma`** are accepted and ignored, with a warning, so x64 Makefiles build. The feature macros stay undefined (decision 3 above).
3. **`target("avx2")`-style attributes and `target_clones`** keep only the default version, with a warning.
4. **AVX-512 intrinsic names under `-march=knc`:** not now. IMCI is a different ISA, and ADR-0013 point 7 stands. S20B revisits this if usage data shows demand.
5. **Non-vector x86 helpers** (`_mm_pause`, `_mm_prefetch`, `__rdtsc`, `_mm_malloc`/`_mm_free`, and making `immintrin.h`/`x86intrin.h` includable) come now in S17, ahead of S20B.
6. **Hard-coded `num_threads`** gets a diagnostic only. It is never rescaled.
7. **Scalar FP** moves to the vector unit's lane 0 (S16-52), so results match x64 bit for bit. It is measured first and scheduled in S20 or S20B.
8. **The upstream stride-guard bug** (S16-118) is reported to GCC. The lead drafts the report after S16-118 confirms it on the card, and the owner approves the text before it is posted.

## Amendment, 2026-12-01 10:55 EST: FMA and the feature macros

Owner: "1. No, keep the fma for speed, and challenge codex agent to build one that can keep bit identical result. 2. As recommended but sse2 macro should work if the path approved."

- **FMA contraction is allowed in the intrinsic headers**, for speed, so `_mm_mul_pd` followed by `_mm_add_pd` may fuse. This is a stated exception to "x64-identical results": fused results can differ in the last bit from x64 SSE2, which has no FMA.
- **S16-122** challenges an engineer to find a way to keep the speed and still give bit-identical results.
- **Feature macros:** `__SSE2__` (and later `__AVX2__` and the others) stays undefined, even under `-msse2`, until that header family's path is **approved**, meaning proven correct and at least as fast as the portable path on the development corpus.
- Once a family is approved, its macro is defined and `-msse2` (and the corresponding flags) select its path.
- Results identity is scoped to the intrinsic operations. Scalar FP stays x87 until S16-52.

## Amendment, 2026-12-01 13:16 EST: a portable-C tier for SSE3 through AVX2

**Owner:** "For sse4 and avx intrinsic calls, why we dont fall back them to c anyway?", then "Approve both": downloading SIMDe and an integration ticket.

- Unguarded SSE3, SSSE3, SSE4.1, SSE4.2, AVX, AVX2 and FMA intrinsic calls **compile and run correctly** through a portable-C compatibility tier, instead of failing with an error. The common case is code built with `-mavx2` in its Makefile and used without guards. The tier uses SIMDe (SIMD Everywhere, MIT), subject to the provenance check under ADR-0013 (`.work/_shared/simde/PROVENANCE.md`).
- Results match x64 except for documented approximate instructions.
- Speed comes from GCC-KNC's vectorizer acting on the C. Hand-tuned IMCI is reserved for SSE2 (S20B), and for other families only if S16-117's usage data shows hot use.
- The feature macros (`__SSE4_1__`, `__AVX2__` and the others) stay undefined, so guarded code still takes its own portable path.
- This replaces the earlier plan of one clear error for unguarded SSE4/AVX use (S16-120 note). S16-115 and S16-116 stay parked: the SIMDe tier makes those inventories unnecessary.

## Amendment, 2026-12-01 13:25 EST: one SIMDe tier for every x86 SIMD family (owner: "agree on your plan")

- **SIMDe provides every x86 SIMD family on KNC, SSE2 included.** This replaces the plan for hand-written SSE2 headers. Hand-tuned IMCI is added only for operations the development corpus shows are hot.
- **Today SIMDe does not compile on GCC-KNC.** KNC has no ABI for 8- and 16-byte vector types, and SIMDe's scalar mode has a `__builtin_shufflevector` bug.
- **S17 (S16-127):** compatibility first. Make SIMDe build through a scalar-mode configuration or a minimal, upstreamable fix, so x64 intrinsic code compiles and is correct.
- **S20B:** the compiler work that makes SIMDe-style code fast:
  - 128-bit vector types and operations on IMCI (ABI, moves, masks, shuffles), aiming for about one IMCI instruction per SSE operation;
  - the lane-split step that re-widens element-wise loops to 512 bits;
  - tuning of hot operations.
  This also benefits plain C that uses small generic vectors.
- The feature-macro policy is unchanged: macros stay undefined until a family's path is approved.
