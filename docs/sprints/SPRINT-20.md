# Sprint 20: advanced SIMD and Scalar Escape

Adopted 2026-11-30 from the owner's whole-program roadmap (`docs/research/whole-program-roadmap-2026-11-30.md`), with
the lead's amendments (review summary in `SPRINT-19.md`). ADR-0024 decisions 7 and 8 carry it. The release (M7)
placement is an owner decision pending in the inbox.

Moves one sprint later in time: S17B was inserted before S18 (owner, 2026-12-01).

## Goal

Reduce the remaining scalar execution by expressing independent computation through KNC's IMCI vector hardware,
including computation that ordinary loop vectorization misses, on unchanged source under ADR-0003 and standard GCC
options. A higher share of vector instructions alone is not success; application time is the metric.

## Entry (no story starts without it)

- S16-39's full run in S19 (one capture with S16-97) gives each escape class its share. A story opens only for a class
  that reaches its stopping-rule share on two important programs; the others stay in the research pool with that
  measurement as their reopen record. If no class qualifies, S20 reports so and closes early.
- A baseline at the S20 start revision (S16-85 rerun as a sibling ticket) and the S19 integration frozen.
- The scalar-escape opportunity population, fixed in this charter's terms before any prototype: every census or
  population B program whose S16-39 residue share in escape classes other than "stays scalar" is at least 10% of card
  serial seconds, selected blind and frozen. llama.cpp and other LLM code stay on S18's scoreboards and are excluded.

## User stories (each maps to existing tickets; no parallel tickets)

- **20-A, automatic SIMD function variants.** Upstream GCC makes SIMD clones only for `declare simd` functions. If
  20-A opens (it also needs a program in the corpus that uses the form; S15-19 found none), it is restricted to
  internal, non-exported, non-interposable functions as compiler-local clones under the ordinary `-O`/`-ftree-vectorize`
  authorization, with no new public symbols. It needs an ADR-0023 decision 1 row and an ADR-0014 Amendment 2 extension
  (compiler-generated local clones, if-converted inbranch bodies) before code. It reuses 19-B's effect summaries.
  Uniform and varying arguments, masks, vector returns, tails, nested calls, memory, numerics, ABI and code size are in
  scope; lane-by-lane scalar calls never count as SIMD unless measured faster. Math-library calls already go through
  libknc_vmath (ADR-0014); S15-122/S15-123 found math vectorization paid little because the loops were refused for
  other reasons.
- **20-B, independent-output vectorization.** S16-01 (one-context independent outputs, with its falsifier) plus
  S15-125 (the next step after S15-117), promoted through S16-39 evidence; the thread-level form stays S17 US2 and
  S19 US3. Outer-dimension vectorization, multiple independent reductions (exact in ordinary mode; relaxed forms only
  under upstream options, ADR-0022 category B), nested computations, small matrices (S15-55 found under 0.3% share) and
  private state. FMA and excess-precision rules kept; S16-59 default-on is the owner's decision (ADR-0020 decision 8).
- **20-C, cross-region vectorization.** The existing tickets S16-60 (masked control flow), S17-03, S17-04, S16-37 and
  S16-50, each re-entered only when S16-39 shows its class at the stopping-rule share. Bounded extensions of GCC's SLP
  and loop vectorizer (global pack selection, predication, runtime-guarded, multidimensional); no vectorizer
  replacement; Graphite stays an analysis oracle. S16-50, S16-51, S16-57 and S16-60 may open in S17B on S16-153
  evidence.
- **20-D, alternative scalar representations (conditional research).** This is S16-52's card battery, reopened only
  as ADR-0024 decision 8 says: dependent IMCI arithmetic is slower than x87 (4.02 against 3.02 ticks, S16-70), so only a
  measured win including conversion, mask, memory, calling and register costs promotes it, opt-in until the owner
  decides (ADR-0020 decision 8). A default change would require amending ADR-0003 point 1.

Every story keeps results independent of the worker count when combined with S17/S19 autopar (tested at two or more
worker counts, including serial fallbacks), and runs under existing options.

## Targets (indicators, not gates)

Owner's planning figure (2026-11-30): a further 1.3x geometric mean on the scalar-escape opportunity population against
the S20 start revision, confirmed or replaced at checkpoint 1 and then never moved. No prior measurement supports a
number yet (the corpus S16-39 run has not happened); the only measured instruction-domain split is LLM code (vector
0.5%, x87 8.2%, scalar integer 90%), which is S18's. Reported beside the unfiltered population B and the S19 indicator.

## Checkpoints

1. **Entry and targets:** S16-39 verdict on the frozen build, qualifying classes, frozen opportunity population,
   confirmed target. Owner reviews.
2. **Feasibility:** smallest decisive experiment per qualifying class.
3. **Implementation:** the strongest one or two mechanisms; a third only by explicit decision.
4. **Integrated validation:** with S17/S19 autopar, under ordinary and explicitly relaxed GCC modes (relaxed results
   reported separately, never in an indicator), independent validation per the owner's decision on population V.

## Capacity and allocation

S20 is the owner's dedicated vector sprint; its stories are gated per item, so ADR-0024 decision 1's rule (work driven
by demonstrated bottlenecks) still holds inside it. Agent C (SIMD clones, vectorizer, target lowering) may study
feasibility during S19 inside the 10-20% research cap; substantial S20 implementation waits until the S19 analysis
interfaces (S16-98) settle.

## Definition of done

Increased profitable SIMD coverage in classes the entry admitted; reduced time in previously scalar regions; a
whole-program improvement on the frozen opportunity population and its report beside the unfiltered population;
correctness preserved under ordinary and relaxed modes; integration with S17 and S19 autopar; independent validation.

## Consultant literature review (2026-12-01, owner: after Milestone C)

- **20-C:** add a conditional escape class "indexed AoS multi-field gather / constant-stride small struct" (Aleen, Ma).
  - Gate: S16-128's count on the S16-126 development corpus.
  - The constant-stride part is design input to S20B.
- Lane refill and SIMD filtering (Krzikalla/Wende/Höhnerbach, Polychroniou) stay research under S16-51 and S16-60, at the "masked irregular lanes" class's stopping-rule share.
- 20-A: vector-function cloning (Tian) under its existing gates.
- 20-B: partial-width SLP only as the S16-105 follow-up.

## Consultant review: general-purpose automatic acceleration (2026-12-01 14:52 EST)

- **20-C, S16-51 (compress-store and expand-load for filter loops).** Track the upstream GCC series "[PATCH v7 0/9] Vectorize a predicated-index store as a compress store" (under review, not merged, x86 lowering only) and LLVM's merged compress-store vectorization.
  - Reuse the target-independent parts.
  - Lower to a fused KNC memory compress-store (vpackstorel/h), never to the AVX-512 register compress.
  - Gates: first a card micro-benchmark of masked vpackstore cost, which has never been measured; then S16-39's masked-irregular class share.
- **20-C, S16-60: mask-density dispatch** (skip when the mask is empty, unmasked when full, masked otherwise), as a measured variant.
  - Gate: a card micro-benchmark showing that the density test pays.
