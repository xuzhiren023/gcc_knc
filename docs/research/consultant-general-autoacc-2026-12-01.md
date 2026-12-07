# Consultant research audit: general-purpose automatic acceleration, forwarded by the owner on 2026-12-01

Owner: "Consultant comes back with this, please review it and update future spirnt accordingly."
This is a condensed record of the consultant's report, as received. It is input for review, not a decision.

## Thesis

- The next challenge is breadth of applicability. Prioritize research that helps the compiler recognize the different ways ordinary programmers express the same computation: pointer loops, conditionals, calls, array updates, integer reductions, existing SIMD intrinsics, and irregular control flow.
- Methodology: keep three measurements separate:
  1. Does the mechanism recognize the pattern?
  2. Does the pattern account for meaningful execution time?
  3. Does accelerating it improve the whole application?
  Loop coverage (54% and 53%) is not time coverage.
- Mechanism classes, each with its own acceptance evidence:
  - direct optimization: needs measured application benefit;
  - enabling analysis: needs to contribute to a larger successful legality proof;
  - foundational compatibility: source that was unsupported now compiles and runs correctly;
  - research: feasibility evidence.
- Lesson from SUIF: analyses must cooperate. Call effects, privatization, reductions and bounds may each unlock nothing alone, but together they unlock a region. Proposed: a shared set of conditional facts per candidate region (effects, bounds, private storage, reductions, runtime-checkable assumptions), combined into one independence proof before outlining.

## Section 2: automatic parallelization of ordinary code

- **Established mechanisms:**
  - SUIF interprocedural parallelization (2005; DOI 10.1145/1075382.1075385): 39 Fortran applications, over two-thirds sped up.
  - SUIF coarse-grain detection (1995).
  - Polaris idiom recognition (1995).
  - Rugina and Rinard symbolic bounds analysis of pointers (2000).
  - PIPS (1991).
  - Cetus v2.0 (2022): privatization matters in 5 of 7 NAS programs.
  - Polyhedral compiler survey (2024): parallel efficiency 5-35%, with correctness failures.
- **Runtime and speculative:**
  - Rauchwerger inspector/executor (1995).
  - LRPD (1999).
  - SUIF dynamic evaluation (2000).
  - Privateer (2012): 11.4x on 24 cores for general C/C++.
  - Perspective (2020): 23x on 28 cores.
  - SCAF (2020).
  - APOLLO.

  Recommendation: extract the cheap legality and planning mechanisms first. Do not reproduce speculative runtimes; KNC's communication costs make them questionable.
- **Infrastructure:**
  - NOELLE (MIT, LLVM): use as a reference.
  - HELIX (2012): needs fine-grained communication, so deprioritize.
  - PROMPT (2023).

## Section 3: vectorization of irregular and branch-heavy code

- **Papers:**
  - Aleen (KNC, up to 25%).
  - Nuzman interleaved data (2006).
  - goSLP (2018).
  - SuperVectorization (2022).
  - Fine-Grained Program Versioning (2025): 1.50x over LLVM -O3 on PolyBench/TSVC without restrict.
  - Whole-Function Vectorization (2011).
  - VeGen (2021).
  - Tian (2015).
  - Huo, Höhnerbach and Polychroniou, as references.
- **Major lead, filtering and compaction:**
  - Example: `if (in[i] > t) out[j++] = in[i];`
  - An upstream GCC patch series (submitted 2026-11-12, nine parts) recognizes conditionally incremented indices and adds a vector-compress internal function, active-lane count and scalar remainder. It targets x86 compress and is not confirmed merged: https://www.mail-archive.com/gcc-patches%40gcc.gnu.org/msg425311.html
  - There is a related LLVM compress-store/expand-load proposal.
  - KNC has `vpackstore`/`vloadunpack` (memory-oriented, with different boundary behaviour), so AVX-512 lowering cannot be copied.
  - The multicore version is stable two-pass filtering.
- **Conditional execution by mask density:** skip when the mask is empty, run unmasked when it is full, masked otherwise. Measure whether the tests pay off.
- **Histograms:** KNC has no conflict detection. Use worker-private histograms, proven-disjoint indices, or bounded software conflict handling.

## Section 4: translating and widening existing x86 SIMD

- **Revec** (Mendis et al., CGO 2019, DOI 10.1145/3302516.3307357, github.com/revec/llvm-revec) automatically widens narrow intrinsic code: SSE to AVX2 1.145-1.16x, SSE to AVX-512 1.195-1.43x, plus 216 image and stencil kernels. It is the precedent for SIMDe followed by IMCI re-widening.
  - **Keep typed vector semantics as long as possible.** A compatibility layer that scalarizes early loses the information needed for re-widening.
- **Also relevant:** SIMDe, sse2neon (a mapping can need many instructions), VeGen, goSLP and Aleen.
- **Legality when re-widening:**
  - preserve the original vector boundaries for horizontal operations, lane-local shuffles, saturating arithmetic, byte compares, scalar SSE operations and NaN/signed-zero min/max;
  - four 16-byte accesses do not authorize one 64-byte load;
  - accepting x86 flags is not the same as advertising the hardware feature.

## Section 5: cost models

- Intel autopar documentation.
- Feedback-driven threading (2008).
- Adaptive execution.
- Parcae (2012).
- Many-core fine-grained scheduling (KNC; reference).

The cost-model dimensions to audit:
- work per iteration;
- team readiness;
- placement;
- packing cost;
- private footprint and merge;
- repeated dispatch across adjacent loops;
- bandwidth saturation;
- guard cost.

Let the Milestone B gate decide whether the current model is adequate. No transplantable published model exists; our own calibration is the best basis.

## Section 6: FP reductions

- Three distinct contracts:
  - serial-equivalent;
  - reproducible parallel;
  - correctly rounded.
  Example: 1e16 + 1 - 1e16 sums to 0 serially and 1 exactly.
- References: ReproBLAS (about 4x slower than MKL), Demmel-Nguyen (2020), accurate accumulation, LLVM ordered reductions.
- Implement:
  - independent reductions;
  - expensive contribution generation separated from ordered accumulation, where profitable;
  - provably order-independent reductions (integer, exact FP).
- Proving a product exact is not the whole FMA proof: the following addition's rounding also matters.
- Near term: integer and min/max reductions as one general family (SUIF reduction analysis covers scalar, array, nested and indirect cases). Mind signed overflow, argmin tie-breaking and NaN/signed-zero handling.

## Section 7: ranked families

1. General reduction, privatization and bounds analysis (SUIF, Polaris, Cetus).
2. Re-vectorization of SSE/AVX (Revec, SIMDe, goSLP).
3. Automatic filtering and compaction (the GCC Nov-2026 patch series, the LLVM proposal, database SIMD).
4. Grouped memory operations and packing reuse (Aleen, interleaved vectorization, VeGen).
5. Combined function-effect analysis and fine-grained runtime versioning (SUIF, FGPV, NOELLE).

## Sections 8-9: method and handoff

- Distinguish direct, enabling, foundational and research mechanisms in acceptance. Do not insist that every enabling analysis accelerates an application on its own.
- AutoParBench is an extra coverage reference.
- Classify each mechanism as present, partial, absent, ineffective or rejected. For each absent one, give:
  - the pattern;
  - reusable GCC code;
  - the legality needed;
  - the KNC lowering;
  - the time coverage;
  - the smallest decisive experiment;
  - the numerical contract;
  - the whole-application criterion.
- Do not reopen virtual IMCI, synthetic core, LUT arithmetic, the alignment peel or the parked prefetch work.
- Do not expand the current sprint; refine S19-S21.
- Focus the next capability audit on SUIF, Revec and upstream filtering.
- Caveats: the IMCI manual pages for pack/unpack were not retrieved, so verify against the manual and the hardware. The repository was not inspected.
