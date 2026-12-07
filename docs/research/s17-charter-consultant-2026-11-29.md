# S17 sprint plan proposed by the consultant (GPT 6.2), forwarded by the owner 2026-11-29

Owner's instruction: "To make sure s17 is a concise and successful sprint, I asked gpt 6.2 consultant to make the
sprint plan. Please review it with a Fable 5.2 agent. If you two agreed with its principle, start preparing s17
sprint base on it."

This file records the proposal as received (lightly reformatted). It is input for review, not an adopted decision.

---

S17 should have two measurable objectives: make automatic parallelization safe enough for ordinary users, and capture
most of the readily available parallelism that the compiler currently fails to exploit.

I would not make achieving 2x performance the sole Sprint Goal. That would create pressure to chase benchmark numbers,
relax correctness, or expand the sprint indefinitely. Instead, establish a performance target, an
optimization-headroom target, and a stopping condition.

## 1. Performance targets for S17

| Metric | Proposed S17 target | Purpose |
|---|---|---|
| Population B whole-program geometric mean | 2.0x | Principal research objective |
| Small-input performance regression | At most 5%, according to ADR-0017 | Prevent automatic parallelization from harming users |
| Median worker-selection regret | <=5% | Validate the profitability model |
| 90th-percentile worker-selection regret | <=15% | Prevent poor execution decisions |
| Capture of demonstrated existing parallelization savings | >=90% across qualified test cases | Establish Milestone B maturity |
| Capture of demonstrated savings from newly supported parallel patterns | >=80% on selected representative cases | Establish Milestone C effectiveness |
| New general-purpose parallelization mechanisms | 2-3 | Expand applicability |
| Unresolved correctness defects affecting promoted features | Zero | Protect compiler reliability |

These are proposed engineering targets, not guarantees that the current compiler or available development capacity
can achieve them.

The 2x target should remain frozen across the eight Population B programs: NPB-CG, MG, EP, IS, HPCG, tramp3d-v4,
Bullet and MilkyWay. STREAM and Jacobi-2D remain mechanism-validation benchmarks in Population C.

## 2. How to know whether you have harvested the low-hanging fruit

**Metric A, selection regret.** For every computational region, compare the adaptive execution policy against the
best tested legal configuration, including serial execution: R = T_adaptive / T_best_tested - 1. Example: serial
100 ms, fixed 15 workers 20 ms, fixed 30 workers 12 ms, fixed 60 workers 15 ms, adaptive 12.4 ms: regret 3.3%.
Once selection regret becomes consistently small, further refinement of the profitability model becomes less
valuable. That gives Milestone B a finish line.

**Metric B, parallelism capture ratio.** Compare automatic parallelization against a correct manually parallelized
reference: C = (T_serial - T_automatic) / (T_serial - T_manual). Example with serial 100 s and manual 10 s:
automatic 80 s captures 22.2%, 40 s 66.7%, 28 s 80%, 19 s 90%, 10 s 100%. If GCC-KNC captures 80-90% of the saving
demonstrated by a comparable manual implementation, it becomes reasonable to investigate a different region instead.
The manual implementation must use equivalent work and numerical semantics. It is a practical reference, not
necessarily a mathematical hardware limit.

**Low-hanging fruit** is an optimization that satisfies all of:
- available parallelism can be demonstrated;
- ADR-0003 numerical semantics can be preserved;
- existing GCC or libgomp infrastructure can support most of the implementation;
- the mechanism applies beyond a single hard-coded benchmark;
- it offers a plausible improvement of at least 5% to one important application's current end-to-end execution
  time, or meaningful gains across several applications;
- implementation and validation fit within the remaining sprint budget.

S17 has exhausted the identified low-hanging fruit when no unresolved opportunity in the reviewed candidate inventory
satisfies those conditions. It cannot establish that no undiscovered opportunity exists anywhere.

## 3. Sprint Goal and backlog

Commit to an outcome rather than a rigid collection of tickets. The Scrum Guide allows the sprint backlog to evolve as
the team learns, provided the Sprint Goal is protected and quality does not decrease; a sprint is timeboxed to one
month or less. The lead previously estimated 1-2 weeks for Milestone B and 2-3 weeks for Milestone C, so completing
both could exceed a conventional sprint if executed sequentially. Retain S17 as the dedicated automatic
parallelization phase, with internal delivery checkpoints, and negotiate committed scope against actual capacity.

### Charter

1. **Sprint Goal.** Deliver a dependable, profitable automatic many-core acceleration capability that lets developers
   compile unchanged C, C++ and Fortran source and automatically exploit KNC wherever legally and profitably
   possible. Complete Milestone B and deliver the highest-value, practically achievable mechanisms from Milestone C.
   Preserve ADR-0003, established GCC option semantics, and developer control over numerical and execution policies.
   The objective is minimum execution time per correct application result, not maximum parallelized loop count.

2. **Performance objectives.**
   - Primary research objective: 2x whole-program geometric-mean autopar speedup over the frozen eight-program
     Population B; preserve the population, inputs, numerical contract and methodology; Population C kernels do not
     count; existing source OpenMP or manually rewritten source is not credited.
   - Milestone B: ADR-0017 small-input threshold; median regret <=5%, p90 <=15%; capture >=90% of demonstrated savings
     from already-supported parallel regions across a predefined qualified population; include decision, guard,
     dispatch, synchronization and worker-management overhead.
   - Milestone C: 2-3 high-value general mechanisms subject to feasibility and capacity; capture >=80% of comparable
     manually demonstrated savings on selected representative cases; useful computational acceleration (not setup or
     verification alone); applicability beyond application-specific special cases.
   - The targets are proposed; the lead reviews feasibility against completed Milestone A evidence before committing
     the backlog. The frozen 2x objective must not be changed retrospectively.

3. **US1 Safe automatic acceleration (mandatory).** S15-88 and S16-68 as one profitability model (work size, useful
   computation, team readiness, worker count, memory behaviour, dispatch cost); serial when unprofitable; respect
   user thread limits; prevent uncontrolled nesting; pass S16-69; report against serial and best tested fixed
   configurations.

4. **US2 Independent outer-loop work (high).** Identify the enclosing region; independence by static analysis or
   correct runtime guards; preserve FP semantics; preserve or improve SIMD; unchanged-source acceleration on real
   workloads; exact or ADR-0003-compliant evidence. Candidates: HPCG disjoint-output sparse rows, independent
   outer-loop analysis, improved guarded parallelization.

5. **US3 Privatization of temporary state (high).** Prove observable behaviour preserved; handle initialization,
   definition-before-use, live-out values, lifetime, alignment, aliasing; per-worker memory; preserve inner-loop
   vectorization; MG-style scratch arrays plus independent representative tests. Extend GIMPLE/parloops; no Graphite
   unless new evidence overturns the existing findings.

6. **US4 Broader pattern recognition (conditional).** Candidates: integer histogram privatization, loop collapse,
   imperfect-nest transformations, independent map then ordered fold, additional alias/dependence proofs. Select the
   highest-value remaining one from Milestone A evidence and bounded prototypes. General, no unauthorized numerical
   change, demonstrated application-time savings, fallback or refusal for unsupported cases.

7. **US5 Standard GCC controls (mandatory for promoted functionality).** Standard autopar options use the improved
   infrastructure; ordinary -O3 adds no automatic threading; numerical options keep their meanings; authorized
   relaxed FP options enable applicable KNC optimizations without proprietary flags; algorithm substitutions need
   separate authorization; PHINIX never silently overrides explicit choices.

8. **US6 Explain decisions (required for the usable preview, no cosmetic work).** GCC diagnostics stay available;
   PHINIX diagnostics distinguish accepted, rejected, guarded and runtime-selected regions; refusal reasons
   identifiable; compile-time potential distinguished from runtime execution; numerical-policy changes disclosed.

9. **US7 Trustworthy validation (mandatory).** ADR-0003 and language semantics; exact-output checks or approved
   exceptions; independent correctness evidence for new legality transformations; native acceptance tests; x86
   identity; packed card testing for screening only; held-out workloads reserved for independent evaluation; kernel
   and end-to-end timings separate; regressions, failed transformations, serial fallbacks and invalid measurements
   reported.

10. **Candidate inventory before implementation.** For each candidate: application and region, baseline time share,
    current refusal reason, available manual or mathematical parallelism, expected application-time saving,
    engineering effort, card time, correctness risk, dependencies, smallest decisive experiment, stopping condition.
    Rank by expected useful time saving, confidence, applicability, engineering cost and native testing cost, not by
    isolated kernel speedup. Do not turn every opportunity into an active ticket.

11. **Checkpoints.** (1) Baseline and feasibility: review Milestone A, confirm objectives are achievable, build the
    inventory, identify blockers, select first C mechanisms. (2) Profitable execution: B's model, no widespread
    small-input regressions, selection quality, stable integration point. (3) Broader legality: C mechanisms
    incrementally, unchanged-source acceleration, recompute headroom after each accepted mechanism. (4) Integrated
    acceptance: whole compiler, interactions, Population B against the frozen objective, held-out validation,
    residual limitations.

12. **Roadblock classes.** A correctness/integrity (stop promotion, reproducer, root cause, fix; unrelated work
    continues). B missing evidence (bounded investigation with question, evidence and stopping condition; no
    speculative implementation). C implementation difficulty (narrow case, reuse infrastructure, compare routes,
    substitute a better-supported candidate). D insufficient performance (recompute bound, find the new dominant
    constraint, bounded experiment, stop if the remaining gain does not justify it). E fundamental semantic
    restriction (legal alternatives, else serial; relaxed-semantics transformation to a separately authorized
    track). F infrastructure (host-side work, native experiments by decision value, canaries, card reservations and
    provenance, no duplicate investigations).

13. **Scope-change rules.** The lead may propose scope changes on new evidence, but the Sprint Goal stays stable,
    correctness is never weakened, benchmark populations are never changed opportunistically, new research replaces
    lower-priority work rather than expanding the sprint, and significant changes to numerical policy, product
    behaviour or acceptance criteria need owner approval. A blocked ticket does not justify an unlimited
    investigation. A failed feasibility experiment is a legitimate outcome.

14. **Definition of Done.** Implementation and legality rationale; regression tests; independent correctness evidence
    where necessary; reproducible performance results; breadth validation; explicit unsupported-case behaviour;
    correct option interaction; review of regressions and integration effects; documented limitations. Not done
    merely because a pass exists, a flag is accepted or a kernel runs faster.

15. **Exit assessment**, reported separately: A Milestone B completion; B Milestone C mechanisms delivered;
    C Population B target met, missed or inconclusive; D correctness and release readiness; E remaining identified
    low-hanging fruit; F longer-term research. The sprint may end with a useful increment even if 2x is missed, but
    the miss stays explicit. Low-hanging fruit is declared exhausted only when the bounded inventory has been reviewed
    and no remaining validated candidate meets the impact, feasibility, correctness and effort criteria, never merely
    because the timebox expired.

16. **Operating principle.** Convert the existing autopar infrastructure into a dependable accelerator capability;
    prioritize demonstrated application-level value over ticket count; preserve developer authority, numerical
    correctness and the familiar GCC experience; do not let open-ended research block a usable increment.

## 4. Agent organization

| Agent | Responsibility | Principal deliverable |
|---|---|---|
| Runtime agent | Milestone B | Adaptive worker selection and profitability |
| Compiler legality agent A | Milestone C | Independent outer-loop and indirect-row analysis |
| Compiler legality agent B | Milestone C | Scratch-array privatization and related transformations |
| Validation agent | Cross-workstream | Correctness, benchmark attribution, native acceptance and performance scorecard |

The lead owns integration, priorities, the hardware queue and decisions to abandon unproductive approaches. The two
C agents can work on legality and host-side prototypes while B is developed; there is only one card.

## 5. Roadblocks without losing control

Responses to a roadblock (example: MG privatization much harder than expected): continue (difficulty understood,
benefit large); simplify (a narrower mechanism captures most of the benefit); change approach; substitute another
candidate; defer to research (needs substantial new compiler capability); stop (unprofitable or incompatible). Every
substantial roadblock investigation gets an explicit timebox, an experiment and a decision point. Agile means
adapting the route to the objective, not continuously expanding the objective.

## 6. Outcomes

| Outcome | Interpretation |
|---|---|
| Profitability solved, broader parallelism achieved, 2x reached | Strong success |
| Profitability solved, broader parallelism achieved, 2x missed | Useful product progress; investigate remaining gap |
| 2x reached, but substantial regressions or correctness problems remain | Research success, product acceptance failure |
| Many optimizations implemented, but no meaningful application improvement | Sprint objective not achieved |

Recommended stopping principle: 80-90% capture of demonstrated practical parallelization headroom, not 100% pursuit
of theoretical perfection.
