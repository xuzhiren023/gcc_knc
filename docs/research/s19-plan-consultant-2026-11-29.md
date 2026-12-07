# S19 "Competitive Performance Recovery" plan (GPT 6.2 consultant), forwarded by the owner 2026-11-29

Owner: "Yes add competitive gap analysis. And please review the consultant approach of s19 planning, then update our
sprint19 accordingly." Recorded as received, condensed. The lead's adoption is in docs/sprints/SPRINT-19.md.

1. **Goal.** Reduce GCC-KNC's measured disadvantage against realistic x86-64 alternatives through general-purpose
   transformations (advanced vectorization, scalar escape, restructuring, combined multicore+SIMD). Not merely better
   than GCC 5.1.1. Keep ADR-0003, GCC option semantics, unchanged-source acceleration, developer control.
2. **Baseline** after S17/S18: freeze compiler and populations; four arms: A host GCC unchanged source; B host GCC
   optimized source; C GCC-KNC unchanged source with validated PHINIX; D KNC manual reference where available. Equal
   work and numerical contracts; expert rewrites distinguished from compiler optimization; input-specific shortcuts not
   counted as general unless preconditions are established. Separate startup/shutdown, useful computation,
   initialization, verification/harness, transfers, whole application; high-resolution repeated timing; record
   hardware, options, libraries, placement, uncertainty. Windows/Cygwin startup is never evidence of KNC superiority.
3. **Gap decomposition.** Competitive gap = KNC parallel / host parallel = (KNC serial / host serial) x (host parallel
   speedup / KNC parallel speedup). The ~70% single-core share is not proof that 70% is recoverable. Investigate clock,
   dynamic instruction count, cycles per useful operation, scalar vs vector, pairing and dependency stalls, memory
   latency and bandwidth, branch and call overhead, parallel coverage, worker selection and synchronization, algorithm
   and contract differences. Distinguish one hardware context from one fully used core.
4. **Recoverable headroom.** Per high-impact region: current GCC-KNC, best known legal KNC implementation, host, KNC
   lower bound. Classes A demonstrated recoverable, B plausible with a bounded prototype, C uncertain, D hardware-limited
   or impractical. If a valid KNC lower bound exceeds the host time for the same computation, rescheduling cannot reach
   parity; a different legal formulation may change the bound.
5. **US1 automatic expert-level restructuring:** study S14-09's host rewrites (why faster, semantics, input dependence,
   transfer to KNC, existing equivalent, generalization); reusable transformations only.
6. **US2 escape scalar execution:** start from S16-39 or an equivalent census; candidates: register-resident scalar FP on
   IMCI, independent-output vectorization, cross-block/loop packing, runtime-guarded vectorization, predication, exact
   parallel recurrences, IMCI synthesis, data layout. Pick by measured coverage, headroom, risk, effort. Vector
   instruction count is not a metric; application time is.
7. **US3 combined execution:** after S17, choose parallel/vector dimensions, worker-private computation, reuse,
   register blocking, SIMD occupancy, software pipelining, shared traffic, dispatch amortization; whole-card first.
8. **US4 competitive workloads:** a predefined KNC-favourable set (parallel, SIMD-friendly, regular, bandwidth-heavy,
   resident data, authorized low precision) beside the broad results; wins only from useful computation.
9. **Objectives (provisional, reviewed at checkpoint 1):** >=1.5x additional geomean over the frozen post-S17/S18
   baseline on a predefined opportunity population (2x stretch); >=2 reusable mechanisms; no unresolved correctness
   defects; regression gates; benefit on unseen applications; competitiveness against the unchanged optimized host
   where feasible; no promised parity.
10. **Checkpoints:** 1 competitive attribution (gap analysis, top three recoverable bottlenecks, bounds and manual
    references, freeze population and targets); 2 feasibility prototypes; 3 implement the strongest two (a third only if
    justified); 4 integrated validation (frozen baseline, host references, independent workloads, remaining gaps).
11. **Roadblocks:** classify (analysis, lowering, numerical/language, overhead, runtime/memory, hardware); one bounded
    corrective investigation; then next candidate; no indefinite extension; no relaxed correctness; report explicitly if
    general-purpose competitiveness is unrealistic and name narrower favourable workloads.
12. **Done:** reproducible competitive baseline; attribution; ranked recoverable inventory; validated mechanisms;
    whole-application results; independent generality evidence; limits assessment; recommendation whether to invest in
    general-purpose acceleration, specialized numerical computing, LLM inference, or heterogeneous host+KNC execution.
    S19 is not an unrestricted continuation of S16.
