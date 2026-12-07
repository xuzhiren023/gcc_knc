# ADR-0020: Automatic whole-card acceleration is the principal objective

**Status:** Accepted 2026-11-28. Consolidated 2026-11-28 at the owner's request ("Rewrite 0020"): the original decision
and amendments 1-4 are folded into one current text. The earlier text is in git history (commit before this rewrite).
The table at the end maps every former reference ("amendment N point M") to its section here.

**Sources:**
- the consultant's direction review (2026-11-28) and reviews 01, 02 and 03, which the owner forwarded and the lead
  adopted;
- the owner's decisions of 2026-11-28 ("Milestone c run before s17"; "Agree, start Milestone C now");
- the owner's decision of 2026-11-29 ("Move all milestone b/c to sprint 17, original s17/18 become 18/19; s16
  finished when original s16 ticket and milestone A items all completed");
- the lead's assessment and supplement: `docs/research/consultant-assessment-2026-11-28.md` and
  `consultant-autopar-supplement-2026-11-28.md`.

**Sprint 17 charter (2026-11-29):** `docs/sprints/SPRINT-17.md` runs Milestones B and C under this ADR, which wins
where they differ.

**Read with:** ADR-0021 (`-mphinix` identity), ADR-0022 (numerical transformation categories A/B/C), ADR-0023 (GCC
option compatibility).

**Does not change:** ADR-0003 (FP contract; decision 7 clarifies it), ADR-0013 (clean room), ADR-0017 (whole-card
metric; this ADR adds a scorecard), ADR-0018 (LLM scope), ADR-0019 (acceptance rules for single-thread tickets in
flight).

## Why

The product the owner wants is ordinary C, C++ and Fortran, compiled unchanged, automatically using the whole card,
with correct results. At the start (supplement Q1-Q12):
- thread autopar was off by default, not in `-mphinix`, and had no cost model, adaptive worker count or milestone;
- pragma-free programs gained about 1.0x (small inputs 0.75x);
- about 40% of tickets had gone to single-thread code generation, against 3.6% to automatic whole-card work;
- manual OpenMP reaches about 30x on MG, 50x on EP and 31x on IS.

The project had mostly made the resources already in use run faster.

## Decision

1. **Principal objective.** Minimum time per correct result for unchanged source on the whole card, under ADR-0003.
   Serial fallback that prevents a regression counts as a success. The goal is not the number of loops parallelized.

2. **Single-thread work** (since 2026-11-29 governed by ADR-0024: bottleneck-driven, with an entry gate).
   - S16 tickets in flight finish under ADR-0019: S15-54, S16-49, S16-56, S16-61 and S16-63.
   - A draft single-thread ticket starts only if it answers the proposal questions (decision 6) with a measured share
     of whole-program time.
   - S16-49 (indexed prefetch) is merged, opt-in and outside Milestone C. A default would need, at minimum:
     real-application time coverage, regime selection beyond a footprint threshold, behaviour under many cores and
     contexts, and no reproducible regression across the supported domain.
   - Its resident-loop gap (S16-53) is not reopened without new evidence of broader relevance. If reopened, its first
     case is the 2x2 register-assignment against compare-form experiment with PMU counters.
   - The GCC slot order is in decision 11.

3. **Milestones** (M6a in `work/milestones.json`). Milestone A finishes in sprint 16. Milestones B and C are sprint
   17 (owner, 2026-11-29: "Move all milestone b/c to sprint 17, original s17/18 become 18/19"): S15-88, S16-68,
   S16-69, S16-72, S16-73, S16-79 and S16-80 keep their ids and work already in flight continues. The open sprint
   formerly numbered 17 was briefly sprint 18; under ADR-0024 decision 7 (owner, "Use consultant's order") sprint 18
   is the LLM edition (ADR-0018, tickets keep S17-nn ids), sprint 19 is integrated profiling and bottleneck-driven
   optimization, and sprint 20 is the release.
   Sprint 16 is finished when its remaining tickets and Milestone A are all complete.

   **A. Attribution and baseline.**
   - Tickets:
     - S16-64: the census (done);
     - S16-41, then S16-65: the panel fix, then the ablation;
     - S16-66: the historical claims (done);
     - S16-67: the runtime cost table (done).
   - A is done when, for each important program, the project can say whether legality, profitability, the runtime or
     the backend stops it.
   - **Census rules (S16-64):**
     - phase accounting that does not overlap;
     - two representations, exclusive attribution (each sample once) and the candidate-region hierarchy;
     - for each major refusal, whether the obstacle holds for the candidate loop only or for every meaningful
       enclosing and nested alternative;
     - dispatch frequency and the gaps between regions recorded, so dispatch amortization is decided on numbers;
     - the frozen revision measured is named (7fabe5e308c).
   - **Ablation rules (S16-65):**
     - Three populations:
       - A, the general panel, including failures and fallbacks;
       - B, the automatic-acceleration research population, frozen before tuning: NPB-CG, MG, EP and IS, HPCG,
         tramp3d-v4, Bullet and MilkyWay, all large;
       - C, mechanism kernels, which never stand in for applications.
     - Every important benchmark reports its computational-phase and end-to-end speedups.
     - The held-out units are never tuned against.
     - Preliminary results are not generalized, and population B is never changed in response to them.
   - **Where the time goes.** After acceleration, each report states the original phase shares, the time left in each
     phase, and what the rest is: initialization, allocation, verification, synchronization, harness or other
     computation. This guides priorities; it does not by itself create tickets.
   - **Each report includes:**
     - completed applications and configurations, counted apart from individual comparisons;
     - valid, invalid, incomplete and timed-out arms;
     - kernel and end-to-end speedups;
     - automatic against manual performance under comparable semantics;
     - small-input losses;
     - evidence for Milestone C.

     Exact comparisons are correctness evidence, not independent application validations.

   **B. Profitable automatic execution.**
   - Tickets:
     - S15-88: worker count chosen by a cost model;
     - S16-68: a work-based guard and serial fallback;
     - S16-12: the nesting rule (done);
     - S16-69: the gate.
   - **Wait policy is cooperative.**
     - The compiler passes cheap per-region facts: estimated work, recurrence, and whether a following region is
       predictable.
     - libgomp keeps final authority over waiting and team state.
     - Generated code never changes global OpenMP settings; it uses an internal KNC autopar interface.
     - Explicit OpenMP keeps its documented behaviour.
     - Start from the existing parked and sleeping mechanisms, plus a cheap readiness query, separate dispatch costs for
       ready and sleeping teams, and a work-based guard.
     - Barriers and synchronization are counted once, against S16-67's fork/join rows.
     - Adaptive timeouts come only if measured losses show the fixed policy is the cause.
   - **Calibration (S15-88, S16-68).** For the same pattern at small and large sizes, tabulate:
     - serial time;
     - dispatch cost and team readiness;
     - work per iteration;
     - useful parallel time;
     - the crossover size;
     - the best tested worker configuration.

     The first model eliminates the small-input losses (0.70-0.86x) and keeps the large gains.
   - **Default worker density: vendor best practice first (owner, 2026-11-30).** The owner's rule: "Our fall back
     rule must comply with our ref doc's intel knc best practice first, then we only change them if proved other
     config is better."
     - **References.** `docs/research/knc-optimization-sources.md` I-11 and item 6, and
       `knc-best-practice-review.md` row 10.
       - A core needs at least 2 threads to fill the vector pipe (PRACE §2.1.1; SSDG p.17).
       - Tuned code saturates at 2 threads per core; most code needs 3-4 (PRACE §6.1.2, §9).
       - Pure streaming is the stated exception: 1 per core (McCalpin).
     - **Fallback.** When work is unknown or unclassified, the fallback is **2 threads per core** (120 workers on 60
       cores), not one per core. That is the low end of the vendor range, and our own data already favours it
       over 4:
       - S13-02: 4 per core lost to the best density on all five programs, and CG and EP were best at 2;
       - one core reaches one vector op per cycle at 2 threads.
       One per core applies only to regions classified as pure streaming maps.
     - **Changing it.** A different density replaces this only with matched card evidence:
       - same build and region;
       - the baseline and candidate arms run in the same rounds;
       - exact output;
       - a gain beyond the 5% repeat band.
       The evidence is recorded on the ticket that makes the change.
     - **What this supersedes.** S15-88's start of "one context per core unless matched evidence supports more"
       for unknown work.
     - **Unchanged.** Serial or parallel admission is still S16-68's decision, and a wider team's first-use cost
       counts in its price.
   - **The cost model prices every density (owner, 2026-11-30).** The owner's rule: "Make sure the cost model
     count all 1,2,3,4 threads cost so we could pick an optimized setting."
     - **Candidates.** At every core count, the one time function prices serial and **1, 2, 3 and 4 threads per
       core**. The core counts are 15, 30, 60, or the available cores.
     - **Dispatch, cold start and resize.** These come from the measured `autopar_runtime_costs` rows in the
       machine file. Each of `contexts_1` to `contexts_4` has rows at 15, 30 and 60 cores, both parked and cold.
     - **Useful time per density.**
       - Each density has its own throughput term; core count alone is not enough.
       - For compute: one context issues at most every other cycle, so 2 or more contexts are needed for full
         issue.
       - For memory-bound and gather work, credit 3 and 4 contexts with latency hiding.
       - Calibrate each density's term on the card.
     - **Calibration.** Paired rounds, exact output, and the S16-65 streaming slopes. Measure the missing
       3-per-core streaming row before 3 per core can be selected. S6-01 found 60x3 timing bimodal (10.6% spread),
       so 3 per core also needs its imbalance measured.
     - **Choice.**
       - Take the cheapest predicted configuration.
       - Within the 5% noise band, keep the vendor default, not the smallest team: 2 per core for compute and
         unknown work, 1 per core for a region positively identified as a pure streaming map (lead, 2026-11-30,
         S16-102 review).
       - Compute is credited for at most 2 issuing contexts per core. A 3- or 4-per-core gain counts only per class
         (memory, gather), each with its own paired, exact evidence.
       - A density whose useful-time term is still uncalibrated is not selectable; the region uses the vendor
         default.
   - **B is bounded.** Amdahl bounds are per application. The full census puts 3.87% of pooled seconds in accepted
     regions (3.65% accelerated). HPCG-large is 52.6% of all pooled serial seconds (711 of 1,352 s); without it, 7.75% is accepted. So the
     aggregate bound is about 1.04x. B is a simple, state-aware, measurable first policy, not an exhaustive runtime
     study. The program mean is never put into Amdahl's law as a bound on the geometric mean.
   - **The gate (S16-69)** is judged by selection quality, not coverage. A region correctly run serially is a success.
     The gate's switch is a development control (ADR-0023). It reports four measurements:
     - **A. General performance.** Median, geomean and distribution against the same GCC-KNC with autopar off, over
       every eligible program, including fallbacks and failures.
     - **B. Small-input safety.** ADR-0017's 5% rule with repeated measurement and stated uncertainty, so one noisy
       run neither passes nor fails a case.
     - **C. Selection regret** (S15-88's design and the S16-69 gate). Per region, T_oracle is the fastest of serial
       and all tested legal fixed configurations, and regret = T_adaptive / T_oracle - 1.
       - Report the median, a high percentile and the worst reproducible regret, the serial selections, small inputs
         and end-to-end time.
       - Dispatch and selection overhead count in T_adaptive.
       - Warm, cold, resizing and nested conditions are reported separately.
       - Where one decision changes the next region's team state, region sequences and end-to-end time are also
         measured.
     - **D. Coverage** (diagnostic; it selects Milestone C work and does not pass or fail the gate): accepted,
       accelerated, neutral, regressing, rejected and serial fallback, both program-mean and seconds-weighted.
   - **Pass:**
     - no small-input loss above 5%;
     - within 5% of the best fixed worker configuration per program;
     - exact outputs.

     The best fixed configuration is the best of 15, 30 and 60 cores at one context and 60 cores at 2 and 4
     contexts (S16-65 arm E). 240 contexts are not 240 cores: S15-83 found a fixed 60 threads best or tied in every
     taken case.

     Proposed targets, to be confirmed against S16-65's uncertainty: median regret under 5%, and 90th percentile
     under 15%. Reproducible outliers are investigated one by one.
   - **Joining `-mphinix`** (owner, 2026-11-28: "Autopar join mphinix"): when S16-69 passes, autopar and the adaptive worker choice join `-mphinix` with no further decision. Until it passes, they stay out, so `-mphinix` never takes on the small-input losses. The production authorization is
     upstream `-ftree-parallelize-loops`: the bare form for a run-time worker choice, `=N` for a fixed count
     (ADR-0023).

   **C. Wider parallelism (runs now, alongside B).** It does not wait for S16-65 to finish, but S16-65's results
   still feed each mechanism's gate.
   - Category A mechanisms first (ADR-0022): exact, legality-only. They prove more loops legal without changing any
     result.
   - **Order:**
     - S16-73 (HPCG SpMV disjoint rows; no O(nnz) validation per call unless measured to pay) is first: the largest exact target in the census, 210.6 s, 15.6% of pooled
       seconds. Choosing it for its seconds weight is an explicit decision.
     - S16-72 (NPB-MG scratch privatization) runs alongside for breadth.
     - S16-79 is a bounded feasibility study of dependency-preserving level scheduling for HPCG SYMGS (about 483 s;
       category A).
   - **Phases.** Each mechanism starts with an exact hand prototype on the card, without a GCC slot (phase 1). The
     GCC implementation follows when a slot frees (phase 2). Prototype speedups are opportunity evidence, never
     compiler results (ADR-0022 point 7).
   - **Parked:** S16-10, S16-11 and S16-13, because the census found little or no measured target. S16-14's fold is
     category B (opt-in, S16-80 measures it first); its independent map is category A.
   - **Each candidate states:**
     - its phase and serial time share;
     - the exact legality obstacle;
     - its demonstrated manual acceleration;
     - its memory and synchronization costs;
     - its applicability beyond one benchmark;
     - its smallest exact prototype;
     - the compiler changes it needs;
     - its interaction with vectorization.

     A large manual speedup alone does not select a candidate. HPCG's seconds weight displaces broader candidates
     only by explicit decision.
   - **Each mechanism shows:**
     - generality, measured (owner, 2026-11-28):
       - **reach:** it fires on at least three programs besides the one it was designed for, across the census
         programs, the M4 corpus, the par60 corpus and the generality set, or covers a stated share of corpus time;
       - **held-out:** it is measured once on the sealed held-out units (bzip2, Q3, Q5, PB-adi, PB-durbin, FFTW)
         before acceptance, never tuned against;
       - a mechanism that helps only its motivating program may be kept as a documented special case, but it is not
         Milestone C progress;
       - **population B counting** (owner, 2026-11-29: "count them only if they pass that route"): a mechanism
         that fires only on its motivating program counts toward the 1.5x indicator (decision 4) only if it passes
         the stated-share-of-corpus-time route. A special case that passes neither route is reported separately,
         outside the indicator. The stated share is measured in census serial seconds, net of compiler eligibility
         and fallback (S16-83: HPCG SpMV 15.6%, SYMGS 35.7% before those reductions);
       - **the required share is 5%** of census serial seconds, net of compiler eligibility and fallback (owner,
         2026-11-29: "Keep it as 5% so we dont corner ourselves"), set before any candidate is evaluated;
     - exact results on unchanged source;
       (lead, 2026-11-29, S16-95): output must not depend on the worker count, including how a parallelized loop's
       per-worker chunks are vectorized (vector body against scalar or x87 tail);
     - independent correctness evidence;
     - whole-program gain;
     - regressions within the limit.

     MG privatization stays in GIMPLE/parloops. Graphite may be a dependence or schedule oracle for affine nests,
     not the code generator, unless a new measurement overturns S15-15 (3.9-11.6x slower as a code generator).
     S15-59 is parked.
   - **The three requirements stay separate:**
     - exploit found parallelism (Milestone B);
     - discover parallelism in serial regions (Milestone C);
     - avoid unprofitable parallel execution (Milestone B).

   **D. Automatic accelerator preview** (folded into M7):
   - a documented KNC acceleration mode;
   - the supported languages and runtime features;
   - the numerical policy;
   - parallelization diagnostics (accepted and refused, with reasons);
   - held-out validation;
   - a published distribution that includes failures and fallbacks.
   - **Population V, independent product validation** (lead, 2026-11-29, from the coverage review in
     `docs/research/coverage-scorecard-consultant-2026-11-29.md`): about 30 previously unseen programs. Selection
     criteria and a per-stratum quota over the six code strata (H/S/N/C/G/B, `docs/research/code-style-coverage.md`)
     are declared first. The selector sees no results, engineers never see the sources, and each program's stratum is
     fixed before measurement. V is selected and frozen early in S19 (S16-93) and measured once on the final
     compiler before the release; it is never tuned against. Owner's roadmap (2026-11-30) adds S20 and wants
     independent validation after S19 and after S20: whether V is split (V19/V20) or a second sealed set is frozen at
     the S20 start is the owner's decision (inbox, 2026-11-30); until then V stays single-use. It fulfils ADR-0017 rule 5's next sealed set.
   - **Every reported share** (programs faster, unchanged, slower) states its baseline (GCC 5.1.1 on KNC, GCC-KNC
     autopar off, or x64), its threshold, its input size and its stratum. Duplicates and kernels are not separate
     votes (one vote per program; clox scripts and TSVC loops collapsed). Setup-only gains are not acceleration.
     Shares on about 30 programs carry roughly +/-18 points, so they are reported, not used as gates.
   - **Coverage is a report, not a gate:** the release gates stay exact results, S16-69's no-loss rule, and no >5%
     regression against GCC 5.1.1 without a confirmed cause. Numeric acceleration targets, if any, are the owner's
     decision after S16-85.

4. **Target (an indicator, not a release gate).** At least **1.5x** geomean automatic-threading speedup over GCC-KNC
   serial on population B, under Milestones B and C together, never B alone. Owner, 2026-11-29: "If 1.5x is what a
   realistic forecast that prove we have sufficient auto par, set the target as 1.5x. It is never a hard performance
   demand, but an indicator of our likely now effective auto par." It replaces the provisional 2x, as this decision
   foresaw, using the evidence-based forecast from the S17 charter review (`docs/sprints/SPRINT-17.md`).
   - Not every program must reach 1.5x, and the target is not called met or missed until population B is complete.
   - The unfiltered population is always reported next to it.
   - The 1.5x indicator is not moved again in response to S17 results. Checkpoint 1 still recomputes the forecast
     with HPCG-large and reports it beside the target.
   - Population B keeps its strict numerical contract. Results under ADR-0022 category B or C modes are reported
     separately.

5. **Scorecard.** Every Milestone B and C ticket reports the rows that apply, never only its wins:
   1. single-thread against GCC 5.1.1;
   2. SIMD against no SIMD;
   3. autopar against GCC-KNC serial;
   4. autopar against the manual equivalent, with the manual source changes and numerical contract stated;
   5. GCC-KNC against GCC 5.1.1 under the same explicit parallelism;
   6. the card against the x64 host on the 8-core/16-thread AVX2 profile, plain and three-prompt hobbyist arms
      (S14-09, S16-92), with the same-era GPU estimate (S16-91) beside it;
   7. the adaptive policy against the best fixed configuration;
   8. unseen programs;
   9. end to end, including setup and transfer.

   **Captured saving = (T_serial - T_auto) / (T_serial - T_manual)** where manual is faster than serial.
   - Kernel, setup, verification and harness are reported separately. A setup speedup is never presented as a kernel
     speedup.
   - A whole-card figure against a one-worker GCC 5.1.1 figure is labelled as such.

6. **Proposal questions.** Every new product-track ticket answers, in its first paragraph:
   - which bottleneck it addresses;
   - what share of time that bottleneck is;
   - what evidence shows headroom;
   - whether it is release-critical;
   - which layer it belongs in (compiler, library, runtime or OS; the program has no OS ticket and no Linux redesign);
   - the smallest experiment that would falsify it;
   - what work it displaces.

   Without a measured share it is research, not product.

7. **ADR-0003 clarification (no policy change).**
   - `-ffp-contract=off` removes FMA contraction only. Bit-identical results also need the same code path (vector
     against x87 differs), the same compiler and the same libraries.
   - `-fexcess-precision=standard` is C/C++ only.
   - Excess precision stays as upstream GCC defines it, per language mode; there is no KNC-wide override. Hotspot3D's
     questions are in S16-70.
   - The reproducibility contract is stated per language in the M7 numerical-policy document.
   - The cost of historical x87 self-equivalence is measured by one bounded experiment: S16-70, one ticket, no
     sprint.

8. **Exception path for legal rounding changes.** Exact on/off comparison stays the default defect detector. A
   transformation that changes historical rounding but stays inside ADR-0003 may pass if:
   1. it states its ADR-0003 class;
   2. an independent reference bounds the difference, and the bound is in the note;
   3. program-level verification passes;
   4. it is opt-in until the owner turns it on by default.

   For parallelizing transformations, ADR-0022 narrows this: category B is explicit opt-in through upstream options,
   and category C needs application-specific authorization. GCC 5.1.1 is a performance baseline, not the authority on
   correctness.

9. **Research track.** The moonshot tickets (S15-101, 102, 108, 109, 111, 115) and the speculation and pipeline ideas
   are in lane `research`. They enter the product only through decision 6.

10. **Correctness and defects.**
    - **Differences are explained, never waved through.**
      - Only records proven to be instrumentation are excluded.
      - A numerical difference goes through decision 8 after legality is established; anything else is a wrong-code
        ticket.
      - Full-precision outputs are kept.
    - **Reference differences are classified by comparison:**
      - A: against GCC-KNC with the optimization off;
      - B: against GCC 5.1.1;
      - C: against manually parallelized source.

      Each discrepancy reports:
      - the first divergent output;
      - its magnitude and distribution;
      - the language and option requirements;
      - whether the same computation and contract are compared;
      - independent evidence;
      - whether decision 8 applies.

      A manual reference that changes reduction semantics is not valid for strict autopar. A valid type-A comparison
      is not discarded because a B or C comparison is unresolved. Each type is reported with its own acceptance
      status.
    - **Invalid arms.** An invalid arm (for example a failed reference validity check) is fixed or reported as
      excluded, with its reason and population effect. It never enters a mean or counts as a serial fallback.
    - **Output hygiene.** Every benchmark driver separates semantic output from instrumentation output. Instrumented
      builds stay apart from performance measurement, and their numerical compatibility is established, not assumed.
    - **Compiler defect severity.**
      - **A:** normal compilation or generated code is affected. Fix it before further performance-dependent
        acceptance, and invalidate affected measurements.
      - **B:** normal builds execute invalid operations or use invalid data, without demonstrated wrong code. Fix it
        on a GCC slot before any affected mode is promoted or released.
      - **C:** the checking path only. Fix it before release.

      A clean default-checking compile is not by itself grounds for C. Never silence checking, skip the failing
      query or add arbitrary fallback costs to get green. If a fix needs a backend redesign, report the cause, scope
      and repair before going further.

      **Scheduling hold.** No scheduling-dependent change merges while a scheduler defect is unclassified, or, under
      class A or B, until its fix has merged. That covers scheduling tables such as S16-61's, and any knc.md
      latency or reservation change. S16-75 (class B) held this until its fix merged on 2026-11-28 (knc 2fac28635b3); no hold is active now.

11. **Card budget and infrastructure.**
    - Packed card jobs (S16-63) are screening only. They never certify a 2%-or-smaller threshold, release acceptance,
      calibration or whole-card scaling.
    - The new default memory caps are validated against an exclusive run before packing grows wider (S16-74).
    - A canary runs before every large batch: archive extraction, binary identity, inputs, retained outputs, parsing
      and phase attribution.
    - A long job is shortened only if it keeps its memory and scaling regime.
    - Results are analysed as they land; host work never waits for a batch.
    - Correctness-checking steps are never weakened to save card time.
    - A valid reference is reused where reproducible. A long run that fails keeps its partial artifacts.
    - The twin is not a prerequisite for this program. Card cost is tracked as card-minutes per accepted improvement
      (S16-71).
    - Infrastructure serialization (builds, x86 checks, lead-only GCC commits) is an opportunity, not a workstream.
      It is addressed only when the time saved pays for the work. x86 identity requirements do not change.
    - **GCC slot order:**
      Since 2026-11-29 (B and C moved to sprint 17), sprint 16 closes first:
      1. correctness: S16-78, then S16-75's merge (both done);
      2. open sprint 16 GCC tickets: S16-82, S15-54, S16-61, S16-77, then S16-76 (after S16-77);
      3. Milestone B (S15-88, S16-68);
      4. Milestone C phase 2.

      New single-thread drafts take a free slot only after Milestone B (formerly decision 2). Card jobs follow the
      same order: Milestone A's first, then sprint 16 tickets', then sprint 17's.

## Consequences

- The board has S16-64 to S16-81 for this program.
- Card time favours autopar arms. Single-thread drafts wait unless they show a measured share.
- Nothing is open for the owner (as of 2026-11-28).

## Former references

Tickets and notes written before the consolidation cite the old numbering. They resolve as follows.

| Former reference | Now |
|---|---|
| decisions 1-9 | decisions 1-9 (same numbers; decision 7 also holds the excess-precision rule and S16-70). Decision 2's "free GCC slots go to Milestone B first" is now in decision 11. |
| "Lead review of the report" (consultant sections) | §1, 4: decision 1. §3: decisions 7-8. §6.1, 6.3: done (S16-64, S16-66). §6.2: decision 3 A. §7: decision 3 B. §8, 10: decision 3 C. §11: decision 6. §12: decision 9. §13: decision 5. §14: decision 11. §15: decisions 3-4. §16: decision 6. |
| "Owner decision on order" | decision 3 (opening paragraph) |
| amendment 1 point 1 (wait policy) | decision 3 B, wait policy |
| amendment 1 point 2 (dispatch amortization) | decision 3 A, census rules |
| amendment 1 point 3 (populations) | decision 3 A, ablation rules; the population B target (1.5x since 2026-11-29) is in decision 4 |
| amendment 1 point 4 (regret) | decision 3 B, gate C (also S15-88's design) |
| amendment 1 point 5 (packed jobs) | decision 11 |
| amendment 1 point 6 (excess precision) | decision 7 |
| amendment 1 point 7 (S16-49 gap) | decision 2 |
| amendment 1 point 8 (census hierarchy) | decision 3 A, census rules |
| amendment 1 point 9 (correctness first) | decision 10 |
| amendment 1 point 10 (C candidates) | decision 3 C |
| amendment 2 point 1 (gate measurements and targets) | decision 3 B, the gate and "Pass"; the population B target (1.5x since 2026-11-29) in decision 4 |
| amendment 2 point 2 (Amdahl) | decision 3 B, "B is bounded" |
| amendment 2 point 3 and addendum (S16-75, severity, scheduling hold) | decision 10, compiler defect severity and scheduling hold |
| amendment 2 point 4 (S16-49) | decision 2 |
| amendment 2 point 5 (correctness findings) | decision 10 |
| amendment 2 point 6 (two representations) | decision 3 A, census rules |
| amendment 2 point 7 (card budget) | decision 11 |
| amendment 2 point 8 (C selection) | decision 3 C, "each candidate states" |
| amendment 2 point 9 (infrastructure) | decision 11 |
| amendment 3 point 1 (three requirements) | decision 3 C, last item |
| amendment 3 point 2 (where the time goes) | decision 3 A |
| amendment 3 point 3 (2x target) | decision 4; population B membership in decision 3 A |
| amendment 3 point 4 (calibration) | decision 3 B, calibration |
| amendment 3 point 5 (NPB-CG timeout) | decision 11 (reference reuse, checks not weakened) |
| amendment 3 point 6 (reference differences) | decision 10 |
| amendment 3 point 7 (report contents) | decision 3 A, "each report includes" and "where the time goes" |
| amendment 4 points 1-2 (C now, order) | decision 3 (opening paragraph) and decision 3 C |
| amendment 4 point 3 (result-changing) | decision 8, ADR-0022, and decision 3 C (S16-79 in "Order", S16-80 in "Parked") |
| amendment 4 point 4 (slot order) | decision 11 |
| "Read with ADR-0023" note | decision 3 B (the gate's switch; joining `-mphinix`) |

## Amendment, 2026-12-01 14:52 EST: mechanism classes and three measurement layers

This follows the consultant review in `docs/research/consultant-general-autoacc-review-2026-12-01.md`; the owner asked for the review to be applied.

- **Declared class.** Every new mechanism ticket declares its class in its first paragraph:
  - **Direct:** accepted on a whole-application, same-session, exact gain under the existing generality gate.
  - **Enabling analysis:** accepted when it contributes to a larger successful legality proof, shown on a combined candidate compiler. It is never accepted on its own reach alone. S16-111 and S16-113 are the first case: their combined acceptance sits on S16-113.
  - **Foundational compatibility:** accepted when previously failing source now compiles and runs correctly (S16-119, S16-120, S16-127).
  - **Research:** accepted on feasibility evidence, with no product claim.
- **Three measurement layers:**
  1. **Recognition:** loops accepted, from the S16-126 reach harness, compile-only.
  2. **Time share:** the original execution time in those loops, from PHINIX per-site counts or a profile.
  3. **Whole application:** the same-session exact speedup.
  The class decides which layers gate acceptance. Loop-coverage percentages are never reported as time coverage.
- **Combined candidate run:** once S16-111, S16-113 and S16-112/123 merge, the lead builds one candidate compiler and measures all three layers. That is the enabling-class acceptance.
