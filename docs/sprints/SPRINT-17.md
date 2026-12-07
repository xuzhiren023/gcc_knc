# Sprint 17: dependable automatic parallelization (ADR-0020 Milestones B and C)

**In plain words:** turn GCC-KNC's automatic parallelization into something an ordinary user can switch on safely,
and capture the parallelism the compiler now misses on real programs. Success is measured on applications, not on
the number of tickets or passes.

**Source:** the consultant's charter (`docs/research/s17-charter-consultant-2026-11-29.md`), reviewed independently
by the lead and a Fable 5.2 reviewer (2026-11-29). Both agreed with its principles. This document adopts it with the
amendments below. **Precedence:** ADR-0003, ADR-0017, ADR-0020, ADR-0021, ADR-0022 and ADR-0023 and the owner's
gates win over anything here that disagrees.

**Status:** prepared 2026-11-29; starts when S16 closes (Milestone A and the open S16 tickets). **No timebox**
(owner, 2026-11-29): S17's length depends on Claude and GPT usage and on roadblocks. Checkpoints are ordered gates,
not dates. The sprint ends at the exit assessment: when the goal is met, or the bounded inventory holds no remaining
low-hanging fruit, or the owner closes it.

## Sprint Goal

A dependable, profitable automatic many-core capability for unchanged C, C++ and Fortran source: complete Milestone
B, and deliver the highest-value practical Milestone C mechanisms, with ADR-0003 numerics, upstream GCC option
semantics (ADR-0023) and developer control intact. The objective is minimum execution time per correct application
result.

## Scorecard

| Measure | Target | Status in S17 |
|---|---|---|
| Population B geomean, autopar against GCC-KNC serial (ADR-0020 decision 4) | 1.5x | An indicator that autopar is now effective, never a hard performance demand (owner, 2026-11-29). Judged only when all 8 programs are complete, Milestones B and C together, unfiltered population alongside, category B/C results separate. Checkpoint 1 reports the recomputed forecast beside it; the target does not move |
| Small-input loss against one worker (ADR-0017, ADR-0020) | at most 5%, with stated uncertainty | S16-69 gate |
| Per program, adaptive against the best fixed configuration (ADR-0020) | within 5% | S16-69 gate |
| Selection regret per region, median / p90 | at most 5% / 15% | S16-69 gate, split warm, cold and nested; confirmed against S16-65's measured noise at checkpoint 1 |
| Captured saving, Milestone B (adaptive against the best fixed arm, same job) | at least 90% | Diagnostic until S16-84 writes the qualified list; then **[owner]** decides whether it becomes acceptance |
| Captured saving, Milestone C (compiler against the mechanism's exact phase-1 prototype on the same regions) | at least 80% | Same as above. Only exact, valid references count; "different" outputs are invalid references (ADR-0020 decision 10) |
| Unresolved correctness defects in promoted features | zero | Mandatory |

No mechanism-count target: S17 is judged on application time, not on how many mechanisms it adds.

**Forecast from the records (2026-11-29, before S17 work), the basis of the 1.5x target:** population B is about 1.3x today, all of it from
NPB-CG. With S16-72 (MG, at most about 3.4x) and S16-73 (HPCG SpMV, at most about 1.42x of HPCG), the bound is about
1.6x and the realistic value about 1.5x. Going beyond it needs EP's map, the IS histogram (both parked), and HPCG
SYMGS or tramp3d in the compiler. Checkpoint 1 recomputes this once HPCG-large and the S16-65 analysis land.

**Progress review (consultant, 2026-11-29; `docs/research/progress-review-consultant-2026-11-29.md`).** No new workstreams;
the sprint does not expand. HPCG integration is prioritized: on one serial baseline S16-73 saves about 206 s and S16-79
about 422 s of about 711-715 s, so the exact prototypes together bound HPCG at about 8.2-8.7x if they combine without
interference (conditional, not a forecast), against 1.03x for autopar today and 1.3x for manual OpenMP. That makes the
S16-79 follow-on (SYMGS level scheduling in the compiler) the leading checkpoint 3 candidate, still decided there on
S16-83's ranking. Milestone B is done only when S15-88 (worker count) and S16-68 (serial when unprofitable) together
prevent substantial regressions and keep the large-input gains; serial is a candidate and regret is measured against
the best tested legal configuration including serial.

## User stories

| Story | Priority | Tickets |
|---|---|---|
| US1 Safe automatic acceleration: one profitability model, serial when unprofitable, user thread limits and explicit `OMP_NUM_THREADS` win, no uncontrolled nesting, S16-69 passes; on a pass autopar joins `-mphinix` (owner decision, ADR-0021) | mandatory | S15-88, S16-68, S16-69 |
| US2 Independent outer-loop work: enclosing regions, static proof or runtime guard, FP order within each output kept, SIMD kept | high | S16-73 (HPCG disjoint SpMV rows), then S16-79 (SYMGS level scheduling: feasibility only, no compiler credit unless a follow-on ticket is chosen at checkpoint 3) |
| US3 Privatization of temporary state in GIMPLE/parloops (no Graphite) | high | S16-72 (NPB-MG scratch arrays) |
| US4 Broader patterns: histogram privatization, collapse, map then ordered fold, more dependence proofs | conditional | Parked S16-10, S16-11, S16-13, S16-14; un-parked only through S16-83's inventory and ADR-0020 decision 6 |
| US5 Standard GCC controls (ADR-0023): upstream autopar options drive it, `-O3` adds no threads, numerical options keep their meanings, PHINIX never overrides an explicit choice | mandatory for anything promoted | S16-81 findings (S16), every S17 ticket |
| US6 Explain decisions | delivered in S16 | S16-76, S16-77 |
| US7 Trustworthy validation: exact outputs or approved exceptions, x86 identity, packed jobs for screening only, held-out units measured once, kernel and end-to-end separate, failures reported | mandatory | S16-84, every ticket |

ADR-0020 order stands for Milestone C: S16-73, then S16-72, then S16-79. **S16-80** (deterministic parallel FP
reductions, ADR-0022 category B) is a side experiment on the separately authorized relaxed-math track. It never
counts toward population B.

## Workstreams

| Workstream | Scope | Tickets |
|---|---|---|
| Runtime | Milestone B | S15-88, S16-68, S16-69 |
| Legality A | outer-loop and indirect-row independence | S16-73, S16-79 |
| Legality B | privatization | S16-72 |
| Validation | scorecard, oracle, qualified population, baselines | S16-84 |
| Lead | integration, priorities, the card queue, stop decisions, the candidate inventory | S16-83 |

The legality workstreams build host-side prototypes while Milestone B runs. One card: native experiments are ranked by
decision value, every large batch starts with a canary, and the card budget per checkpoint is set in S16-84.

## Checkpoints

**Checkpoint 1 accepted (lead, 2026-11-29 15:40 EST)** after one review round with independent reviewers: S16-65 (Milestone A),
S16-83 (inventory, `docs/research/s17-candidate-inventory.md`) and S16-84 (scorecard, `docs/research/s17-scorecard-plan.md`).
One forecast table in both: Milestone A 1.28-1.36x; credited forecast (S16-73 SpMV + S16-72 MG at 80% of exact prototype
savings) 1.45-1.54x, straddling the 1.5x indicator; conditional on a SYMGS compiler follow-on at checkpoint 3, 1.62-1.73x;
Nov 29 paired-CG sensitivity 1.27-1.34x baseline, 1.44-1.52x credited. Order: S16-73 phase 2, S16-72 phase 2, then the
checkpoint 3 SYMGS decision. Restated after the post-Dec-1 CG recheck.
Owner, 2026-11-29 ("count them only if they pass that route"): a single-program mechanism counts toward the 1.5x
indicator only through the stated-share route of the generality gate (ADR-0020 decision 3 C); otherwise it is reported
separately. If both HPCG mechanisms end up outside the indicator, the credited range is about 1.41-1.50x.

1. **Baseline and feasibility.**
   - The S16-65 analysis is accepted, and the population freeze (`docs/research/autopar-target-population.md`,
     now only on `s16/S16-65`) is on main.
   - S16-83's inventory is ranked.
   - S16-84 has defined the qualified populations, the oracle configuration set, the card budget and the held-out
     plan. It has also settled CG's unstable serial baseline (29-81 s across rounds) and the small-input startup
     floor: one worker already loses 16-19% on 11 ms PolyBench-small runs from process start alone.
   - The forecast is recomputed and reported beside the 1.5x target.
2. **Profitable execution.** Milestone B's model passes S16-69, or its failure is classified.
3. **Broader legality.** S16-73 and S16-72 in the compiler; headroom recomputed after each accepted
   mechanism; the next candidate chosen from the inventory or the sprint stops adding.
4. **Integrated acceptance.** Whole compiler, interactions, population B against the 1.5x target,
   held-out once per mechanism, exit assessment A-F (charter section 15).
   Beside every geomean, report program counts at >=1.05x, >=1.5x and >5% slower from the same data, with the
   baseline named (ADR-0020 decision 3 D). The card-against-host row (ADR-0020 scorecard row 6) is deferred to S14-09.

**Checkpoint 3 and exit (consultant, adopted 2026-11-29; `docs/research/s17-scope-consultant-2026-11-29.md`).**
- Checkpoint 3 weighs: integrated Milestone B results; actual automatic acceleration from S16-73 and S16-72; Gauss-Seidel
  feasibility and remaining effort; population B against 1.5x; generality and time coverage per mechanism; open
  correctness and release blockers.
- Gauss-Seidel (S16-79 follow-on) joins only as a general dependency-preserving mechanism within a bounded budget. If it
  needs a major new compiler framework, the prototype is kept and the work deferred.
- At most one additional mechanism joins S17 at checkpoint 3, and only if: feasibility is already shown; the application
  gain is meaningful; Milestone B is not delayed; implementation and validation are bounded; S18 is not materially
  delayed. The rest go to a later advanced-autopar sprint, which is S19 (owner, 2026-11-29). Provisional order there (S16-83 decides): IS histogram
  privatization, tramp3d alias/accessor analysis, EP exact ordered map-and-fold, MilkyWay attribution, Bullet.
- Exact ordered reductions and fixed-tree reductions under relaxed GCC options are separate numerical contracts and are
  compared separately.
- Scoring: a single-program mechanism needs at least 5% of census serial seconds, net of compiler eligibility and
  fallback (owner, 2026-11-29), set before any candidate is evaluated. The
  unfiltered frozen population B geomean is always reported beside the qualified indicator; no program is dropped.
- 1.5x is neither a stop signal when reached nor a reason to continue indefinitely when missed.
- **S17 ends** when Milestone B passes its activation gate, the committed Milestone C mechanisms are implemented and
  validated or formally dispositioned, the integrated compiler has a full performance assessment, the remaining
  opportunities are ranked by evidence, and further work needs a new approved objective.

## Rules adopted from the charter

- **Low-hanging fruit:** demonstrable parallelism; ADR-0003 numerics kept; mostly existing GCC/libgomp
  infrastructure; applies beyond one benchmark (ADR-0020 generality gate: at least 3 other programs or a stated
  share, plus one sealed held-out measurement); at least 5% end-to-end on an important application or meaningful
  gains on several; fits the remaining sprint.
- **"Exhausted"** means no candidate left in S16-83's bounded inventory meets those conditions. The census leaves 16%
  of seconds with no candidate and 4.5% unresolved, so the claim never extends beyond the inventory.
- **Roadblocks** are classified A-F before more work is authorized (charter section 12). Every substantial
  investigation has a timebox, an experiment and a decision point. Class E (needs relaxed semantics) goes to the
  separately authorized track and the region stays serial.
- **Scope changes:** the goal, the populations and correctness never change. New work replaces lower-priority work.
  Numerical policy, product behaviour and acceptance criteria change only with owner approval. A failed feasibility
  experiment is a valid result.
- **Definition of Done:** charter section 14 plus DEVELOPMENT_CYCLE section 7. A pass that exists, a flag that is
  accepted, or a kernel that runs faster is not Done.
- **Exit assessment:** A Milestone B; B Milestone C mechanisms; C population B met, missed or inconclusive; D
  correctness and release readiness; E remaining identified low-hanging fruit; F longer-term research. A miss stays
  explicit.

## Milestone C after the B fail (lead, 2026-12-01 22:38 EST)

**Owner, 2026-12-01 22:10 EST:** "First I want milestone C to implement all the successful auto par from Milestone B.
Then instead of going to s18 to optimize llm, I want you to add a sprint where we use another dozen program in
non-scientific computation category ... Since original milestone B fail, we have tonget aggressive." The new sprint
is S17B (SPRINT-17B.md). This section replaces checkpoint 3's "at most one additional mechanism" rule and the "S17
ends" paragraph above.

**Reading of the ask (sent to the owner for a one-line yes or no).** Milestone C now means: every mechanism that worked
in Milestone B fires by default under -mphinix with adaptive admission, and any that does not gets a fix. Those are
S16-72, S16-73/S16-101, S16-107/S16-108, S16-112 and S16-118. Two small mechanisms already in S17 (S14-52, S16-123)
also finish here. Every other Milestone C mechanism moves to S17B. If the owner reads it differently, the lead
rewrites the exit items before any of them is judged.

**Slot names.** gcc, gcc-2, gcc-3 and gcc-4. Ticket `lane` fields keep the tools' spelling (gcc, gcc2, gcc3, gcc4).

### C0: land the B fixes

- Merge order: S16-68 (in review; its exactness fix covers the F-arm differences on PB-jacobi-2d-small and
  spectral-norm-small), then S16-140, S16-141, S16-143, S16-144. After C0: S16-133, S16-123, S14-52, then S16-174,
  then the S17B mechanisms. Milestone C tickets always merge first.
- S16-143 starts in slot gcc when S16-140 merges, on top of S16-68 and S16-140. S16-144 follows S16-140 in gcc-3.
- Chain the approvals (no main commits during an approve). One x86 batch after S16-141, one after S16-144.
- **Aggressive rule.** Once S16-140 and S16-141 have merged, a compile-time mechanism may merge if its validation is
  paired on one head (T1, assembly, reach, exact card outputs, no arm-C small-input loss). Its arm-F timing waits for
  S16-143. In S17 this covers S14-52 and S16-123.
- **tree-parloops.cc.** Until S16-174 (S17B, the KNC parloops split into separate files) merges, exactly two
  non-C0 branches with tree-parloops.cc edits may be open: S16-133 and S16-123 (Milestone C). S16-155 waits for a cap
  slot and merges after S16-174. S16-174 changes no behaviour, so it runs alongside the cap, but it rebases last and
  merges after C0, S16-133, S16-123 and S14-52. S16-111, S16-113, S16-159, S16-160 and S16-14 depend on S16-174.
  Every such branch rebases before submit. S16-174 never delays a Milestone C ticket.

### C1: pre-gate on the integrated head (S16-69 round 2, step 1)

- One card session, ABBA, 3 launches per arm, canary first.
- Programs: all 25 small inputs, plus the large inputs (the 8 population B programs and the panel's large rows).
- Arms, all in the same session:
  - C: autopar off, new head;
  - F: adaptive, new head;
  - F69: the S16-69 gate's own arm-F binaries (compiler 9ae82a06f52), rerun.
- Pass:
  - small inputs: F within 5% of C;
  - large inputs: F no more than 2% slower than F69 in the same session, with F against C beside it;
  - every output exact, PB-jacobi-2d-small and spectral-norm-small included.
- Nothing is compared against the archived S16-69 capture.
- A failing pre-gate stops the full gate. Each loser is classified (fixed cost, pricing, exactness) and goes back to
  its owning ticket.

### C2: rerun the S16-69 gate

- Same head as C1, and in the same card session as its C and fixed arms. Overnight, HPCG-large last.
- Pass: the owner's existing decision ("Autopar join mphinix") applies, and adaptive autopar joins -mphinix.
- Fail again: run the big-loop-only admission variant (S16-140's --param) as an extra arm in the same session. If only
  that variant passes, the owner decides whether -mphinix takes it. At most one more fix round; then S17B continues
  on that base.

### C3: S16-145, Milestone C integrated score, with fix-forward

- On the final post-B head under -mphinix plus arm F, check that each B mechanism and S14-52 and S16-123 fire on its
  own program and is not priced out.
- **Fix-forward.** A mechanism that does not fire, or is priced out, gets a named fix ticket (a follow-up of S16-141
  for pricing or S16-143 for runtime) before M6a is proposed. The fix is retimed in the same S16-145 session or a
  second one.
- Report per mechanism: on by default (yes or no), fires (sites), and seconds gained, paired in one session.
- Then population B against the 1.5x indicator (unfiltered beside it), the panel's small and large inputs, reach on
  the development corpus, and the held-out units once.
- The record goes to the owner with `pm.py escalate` for M6a acceptance. The lead does not edit work/milestones.json
  before the answer.

### Where every open Milestone C ticket runs

| Ticket | Where | Slot and order |
|---|---|---|
| S16-68, S16-140, S16-141, S16-143, S16-144 | S17, C0 | as above |
| S16-119 (x64 build line) | S17, correctness and onboarding gate | gcc-2, doing |
| S16-133 (volatile reductions) | S17; tree-parloops.cc cap holder 1 of 2 | gcc-2 after S16-119 |
| S16-132 (PHINIX overlap count) | S17; must land before the S17B entry prefix | gcc-3 after S16-144 |
| S14-52 (-O2 unswitch) | S17, after S16-68 merges; aggressive rule | gcc-4 after S16-141 |
| S16-123 (integer histograms) | S17, after S16-143; aggressive rule for its compile part; tree-parloops.cc cap holder 2 of 2 | gcc after S16-143 |
| S16-145 (Milestone C score) | S17, card | after C2 and S14-52, S16-123 |
| S16-111 (call effects) | moved to S17B; branch s17/S16-111 kept; depends on S16-174 | gcc-4 after S16-155 |
| S16-113 (privatization) | moved to S17B; depends on S16-174 | gcc-4 after S16-111 |
| S16-124 (fast-math FP reductions, category B) | moved to S17B; now depends on S16-154 | gcc-3 after S16-176 |
| S16-125 (FP histograms and EP, category B) | moved to S17B | gcc-3 after S16-124 |
| S16-14 (exact ordered fold) | moved to S17B. First a fresh replay of its card SIGSEGV on the existing branch build (S17B Wave 0, one card job), classified A-F. Implementation resumes after S16-111 and S16-174 merge; the outer-batch follow-up is S16-181 (draft), which depends on S16-111 and S16-113. Unmodified EP qualifies only after S16-52 or an x87 rounding proof | gcc after S16-162 |
| S16-110 (exact first-hit search) | moved to S17B, parked until its real reach scan (S16-175 row R1, Wave 2). Unparked by the lead if the row passes the generality gate | conditional |
| S16-121, S16-117, S16-130 | moved to S17B (diagnostics; census inputs) | S16-121 gcc-2; others no slot |
| S16-69 (the B gate) | S17; round 2 is C1 and C2 | card |
| S16-115, S16-116 (x64 intrinsic inventory, facts only) | moved to S17B; inputs to S16-117 and the HSF labels | lane x64simd, no GCC slot |
| S16-134, S16-135, S16-137, S16-142 (SIMDe tier) | moved to S17B; S16-142 (wrong results) must merge before S17B reports the SIMDe-tier arm beside HSF loops | lane x64simd |
| S15-119 (vector shift count re-broadcast) | moved to S17B as a gcc-3 fill-in; opens only if S16-153 shows such loops in hot code (ADR-0024) | gcc-3, fill-in |

### Card priority

1. C1 pre-gate and C2 gate, exclusive, canary first.
2. S16-145's timing.
3. S17B batches fill the hours these do not use, mainly overnight.

### S17 exit (replaces the paragraph above)

S17 ends when:
- (A) the B gate passed, or the owner decided on the big-loop variant;
- (B) adaptive autopar is in -mphinix, or the owner kept it out;
- (C) S16-145 is done, every fix-forward ticket it opened is merged or dispositioned, S14-52 and S16-123 are merged,
  and the owner has answered on M6a;
- (D) S16-132, S16-133 and S16-119 are merged;
- (E) every other open S17 item is in S17B with its id, named one by one: S16-111, S16-113, S16-124, S16-125, S16-14,
  S16-110, S16-121, S16-117, S16-130, S16-115, S16-116, S16-134, S16-135, S16-137, S16-142, S15-119.

**Exit status (2026-12-04 14:4x EST, lead).**
- (A) Met: the B gate passed (S16-69 C2, three scorings).
- (B) The owner held the -mphinix default: S16-238 is complete but merges with S16-239 (per-visit decline overhead). If S16-239 runs over about 2 days, the default ships as is.
- (C) S16-145 is done; its fix-forward findings are S16-239 and S16-240; S14-52 and S16-123 are merged. The owner's M6a answer is pending (escalated).
- (D) Met.
- (E) Met; S16-238 is also in S17B.
Every S17 ticket is done. **S17 closed 2026-12-04 14:5x EST:** the owner accepted M6a with the S16-239 condition (S16-241).
