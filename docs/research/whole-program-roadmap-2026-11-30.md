# Whole-program automatic acceleration roadmap (S19-S21), forwarded by the owner 2026-11-30

Owner: "Please review this future project purposal and update gcc knc sprint plan accordingly." Recorded as received,
condensed. The lead's adoption, with amendments, is in docs/sprints/SPRINT-19.md (review summary), SPRINT-20.md and
SPRINT-21.md; the release slot, population V reuse and the Einstein@Home download are pending owner decisions.

1. **Objective.** Extend GCC-KNC from an automatic loop accelerator into a general-purpose compiler that discovers and
   exploits independent computation across unfamiliar application structures, without knowledge of the application's
   purpose, benchmark identity or input. Einstein@Home is an illustrative challenge, not a target for specific
   optimization. Preserve ADR-0003 semantics, standard GCC option behavior, developer control over threading and
   numerics, unchanged-source acceleration, existing gates and general applicability. Keep S17 and S18 unchanged.
2. **Allocation.** S19 interprocedural parallelism discovery and competitive performance recovery; S20 advanced
   vectorization and Scalar Escape; S21 conditional runtime inspection and library integration. Inspect existing
   source, tickets, research and parked proposals before implementation tickets; do not duplicate S17 or S18.
3. **S19 goal:** discover profitable parallelism behind function calls, shared temporary storage, abstraction-heavy
   source and compilation-unit boundaries.
   - 19-A census of unoptimized execution time (from S16-39, the autopar census, S14-09): accelerated; unresolved
     function effects; uncertain aliases; shared temporary storage; unsupported control flow; unresolved indirect
     calls; missing SIMD implementations; unoptimized libraries; unprofitable; genuine dependences; other. Exclusive
     time accounting plus the region hierarchy; overlapping refusal reasons kept apart from exclusive attribution.
     Freeze development and validation populations first; include applications outside the numerical-kernel set.
   - 19-B interprocedural effect summaries reusing ipa-modref, ipa-pta, ipa-pure-const, ipa-reference, ipa-cp, the
     call graph, LTO, S16-11 and parloops extensions: reads/writes relative to arguments, globals, argument-dependent
     ranges, temporaries, escaping pointers, side effects, transitive callees. Start with visible direct calls; unknown,
     indirect, volatile, exception and synchronization effects stay conservative; pure does not mean independent.
     Acceptance: unchanged-source outer loops with calls parallelized, with negative tests.
   - 19-C function-level privatization: extend S17 privatization to calls through internal clones with worker-private
     temporaries; preserve initialization, lifetime, identity, live-out values, aliasing, interfaces, ABI and numerics;
     never privatize persistent state; account for memory and cache. Two independent patterns plus a negative case.
   - 19-D runtime-guarded call parallelization: exact legality condition, safe guard, overhead in profitability,
     serial fallback, reuse only when conditions are proven unchanged, never inference from a training run.
   - 19-E LTO and visibility: audit existing LTO first; -flto, IPA options, selective inlining and specialization; how
     analysis reaches the parallelizer and vectorizer; keep separate compilation, dynamic linking and interposition
     semantics; LTO not mandatory.
   - Completion: the highest-value mechanisms implemented and validated, S17 profitability reused, previously
     rejected call regions eligible, two unrelated application families benefit, compiler-generated results kept
     apart from manual prototypes, independent validation of generality.
4. **S20 goal:** reduce remaining scalar execution through IMCI, including computations loop vectorization misses.
   20-A automatic SIMD function variants (omp-simd-clone.cc and target hooks; narrow signatures first; masks, vector
   returns, tails, calls, memory, numerics, ABI, code size; no lane-by-lane scalar calls counted as SIMD). 20-B
   independent-output vectorization (from S15-117, S16-59, S17): outer dimension, multiple reductions, nested, small
   matrices, private state; FMA and excess-precision rules kept. 20-C bounded cross-region vectorization (global pack
   selection, predicated, runtime-guarded, multidimensional; no vectorizer replacement). 20-D conditional research
   on IMCI single-lane arithmetic instead of x87, promoted only if whole programs get faster with semantics kept.
   Completion: more profitable SIMD coverage and whole-program gains, correctness under ordinary and relaxed modes,
   integration with S17/S19 autopar, independent validation; vector-instruction share alone is not success.
5. **S21, conditional** on the post-S20 census showing substantial recoverable time: inspector-executor scheduling;
   schedule reuse; dispatch amortization and worker reuse; library integration; dynamic strategies for irregular
   work. Application source and separately compiled libraries are distinguished; FFTW stays held out unless the
   owner redesignates it and supplies a replacement; running several application instances is deployment
   throughput, reported separately.
6. **Scorecard.** Keep the S17 population B 1.5x indicator. S19 and S20 each get a baseline at their starting
   revision. Report whole-program and phase speedups, acceleration rate, accepted-but-unprofitable regions, remaining
   unoptimized share on a fixed baseline attribution, newly unlocked patterns, independent coverage, competitive gap,
   compile time and memory, code size, runtime overhead and correctness. Manual prototypes show headroom only.
   Provisional targets, confirmed at each sprint's first checkpoint: S19 a further 1.5x geomean on a frozen
   opportunity population; S20 a further 1.3x on a separate scalar-escape opportunity population; unfiltered
   population reported alongside.
7. **Work allocation.** Reuse the GCC slots. Agent A interprocedural summaries; B parallelizer integration, guards
   and privatization; C SIMD clones and vectorizer; D correctness, attribution and generality. The lead owns
   architecture, integration, card scheduling, acceptance and scope. C may study S20 feasibility during S19;
   substantial S20 work waits until the S19 analysis interfaces settle. The digital twin is optional.
8. **Roadblocks.** Per mechanism: share, smallest decisive experiment, correctness, benefit, cost, then implement,
   narrow, replace or defer. Unprovable legality keeps the original strategy. Finite scope and an explicit
   completion checkpoint per sprint; no indefinite research.
9. **Independent challenge.** Unfamiliar applications, Einstein@Home among them, across the H, S, N, C, G and B
   categories. No tuning against them before evaluation; a challenge that becomes a development target is replaced.
10. **Direction.** S17 profitable loop autopar; S19 independence across functions and larger regions; S20 express it
    through IMCI; conditional S21 runtime- and library-level limits.
