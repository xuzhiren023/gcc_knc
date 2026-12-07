# Sprint 19: whole-program parallelism discovery and competitive performance recovery

History. Adopted 2026-11-29 from the consultant's competitive-recovery plan
(`docs/research/s19-plan-consultant-2026-11-29.md`), with the owner's additions the same day ("Yes add competitive gap
analysis", "S19 should also be advanced auto par, dont forget advanced auto tune as well"). Re-scoped 2026-11-30 by
the owner's whole-program roadmap (`docs/research/whole-program-roadmap-2026-11-30.md`; owner: "Please review this
future project purposal and update gcc knc sprint plan accordingly"): S19 adds interprocedural parallelism discovery;
S20 takes advanced vectorization and Scalar Escape (`SPRINT-20.md`); S21 is conditional (`SPRINT-21.md`). The lead's
review (inventory of existing tickets, code and research, an ADR and evidence check, and a completeness critic) is
summarized under "Review of the roadmap" below. ADR-0024 decisions 7-8 and ADR-0020 decision 3 carry the sprint line.
S17 and S18 are unchanged; S17B (SPRINT-17B.md) is inserted before S18, so S19 starts one sprint later.

**Order changed (owner, 2026-12-04 23:2x EST: "S18 will be put behind s19. S19 is the new s18"):** S19 runs directly after S17B, and S18 (LLM edition) follows S19.

## Goal

Discover profitable parallelism hidden behind function calls, shared temporary storage, abstraction-heavy source and
compilation-unit boundaries, and reduce GCC-KNC's measured disadvantage against the realistic alternatives the
business case names (owner: a lightly AI-tuned 8-core/16-thread AVX2 x64 PC, and a same-era GPU), on unchanged source
under ADR-0003, standard GCC options (ADR-0023) and developer control. The compiler needs no knowledge of the
application's purpose, benchmark identity or input.

Every implementation ticket passes the ADR-0024 decision 3 entry gate (share, headroom, smallest decisive experiment)
and the ADR-0020 generality gate (three more programs or the 5% stated share, held-out once, exact on unchanged
source, results independent of the worker count). The competitive gap ranks bottlenecks; it does not authorize work.

## What the evidence says before S19 starts

- Against the hobbyist host the card loses every large workload (S14-09: median host/card time 0.099). About 70% of
  the log gap is one card thread against one Haswell core, mostly hardware (class D). Against the Kepler estimate the
  card wins no large workload (S16-91: Kepler 8 of 25, the GPU system's host CPU alone 11, 6 unclear).
- The census (S16-64, `docs/research/autopar-census-2.md`) measures only 0.051% of serial seconds as refused for
  unknown call effects (0.29% program mean). That is a lower bound: the sampler records only the PC, so time inside a
  non-inlined callee is charged to the callee, never to the calling loop. 17.0% of seconds sits at lines with no
  candidate and 4.5% at unresolved PCs (library time). The call-blocked share is therefore unmeasured, not shown small.
- Data-dependence analysis treats every non-const call as a memory clobber (`tree-data-ref.cc`,
  `get_references_in_stmt`), and parloops does not consume ipa-modref summaries. No existing ticket delivers
  parallelization across calls; S16-11 is one shape of it.
- HPCG SYMGS (35.7% of census seconds) and SpMV (15.6%) dominate; SpMV is S16-73 in S17, SYMGS is S17 checkpoint 3.

## Start conditions

After S17B is accepted (S18 now follows S19): freeze the integrated compiler revision, the populations and the card settings
(Turbo and ECC as restored after 2026-12-01). Host-only preparation may start earlier inside the research capacity:
S16-39 phase 0, the unresolved-PC library split (S16-97 step 1), and S16-93's selection criteria.

## Comparison arms (same work, same input, numerical contract stated per arm)

- **A** Host GCC, unchanged source, the S14-09 plain arms on the 8-core/16-thread AVX2 profile.
- **B** Host GCC after the owner's three-prompt hobbyist protocol (S14-09). Input-specialized rewrites are flagged and
  never counted as general acceleration.
- **C** GCC-KNC on unchanged source with `-mphinix` as it stands after S16-69.
- **D** A KNC reference written by project engineers, or a labelled published figure. No vendor binaries (ADR-0013).
- **E** The same-era GPU estimate (S16-91, done).

Timing: in-process phase timers on both machines (startup/shutdown, initialization, useful computation,
verification, transfers, whole application), repeated runs with uncertainty, hardware and options recorded, timing
boundaries stated and symmetric. Windows/Cygwin launch cost is never evidence of card advantage.

## Gap decomposition and headroom (checkpoint 1)

- Four factors per important program: per-thread (hardware against compiler residue), parallel coverage and
  efficiency on each side, host source rewrite, setup and I/O; the numerical contract difference is reported.
- Per high-impact program: T_host, T_now (frozen card), T_LB (best legal whole-card bound, model-first), T_AB (T_now
  after class A and B items at 80% capture). Classes: **A** demonstrated recoverable; **B** plausible with a bounded
  prototype; **C** uncertain; **D** hardware-limited. A manual reference shows what is achievable, not the limit.
- **Decision rule:** where T_LB > T_host, parity is hardware-limited and reported so; where T_AB > T_host, S19 does not
  make the program competitive and says so; if no general-purpose program reaches T_AB <= T_host, the report says
  general-purpose competitiveness is unrealistic on this hardware and names the workloads where the card pays.

## User stories

- **19-A, unoptimized execution-time census (S16-97).** One extension of S16-64's collector, not a new census: on the
  frozen S19 build add caller-side attribution (call-path capture, or static call-graph attribution on the production
  binary; the ticket chooses before work and states a falsifier for the perturbation), multi-label refusal reasons
  beside the exclusive primary, and the classes accelerated, unresolved function effects (tagged same TU, other TU,
  shared object, indirect), uncertain aliases (intra- or inter-procedural), shared temporary storage, unsupported
  control flow, unresolved indirect calls, missing SIMD implementations, unoptimized libraries, unprofitable, genuine
  dependence, other. Exclusive accounting and the region hierarchy are kept apart from overlapping reasons. Step 1 is
  host-only on retained captures (done in S17B as part of S16-149): a DSO and symbol split of unresolved PCs plus a
  single-caller static join. One capture is shared with S16-39's full run and feeds S16-92. Every census program gets
  a stratum label; a small development addition from strata B, C, G and N (outside the numerical kernels) is frozen
  before any implementation (met by the S17B dozen, S16-146), apart from population V and the held-out units.
- **19-B, interprocedural effect summaries (S16-98, absorbs S16-11).** Feasibility and design first; implementation
  only after 19-A shows a call-blocked share through one of the entry-gate routes (5% of census seconds, or reach on
  three programs). Mechanism: extend S16-111's call data references (S17B, visible direct callees) to indirect calls,
  other-TU summaries under -flto, array-section summaries and shared region facts, so dependence analysis can prove
  independence across iterations; pure does not mean independent. Reuse ipa-pure-const, ipa-reference, ipa-cp and the
  call graph; do not re-test `-fipa-pta` for vectorization (S15-25 measured null). Unknown external, indirect,
  interposable, volatile, throwing and synchronizing calls stay conservative. Callee safety: library calls only from a
  reentrant allowlist, no malloc/free in parallel callees until address determinism is shown, errno through modref or
  `-fno-math-errno`. Acceptance: unchanged-source outer loops with calls parallelized and faster, negative tests
  (conflicting calls, rand, stdio, malloc) stay serial, results identical at two or more worker counts. Runs under
  `-ftree-parallelize-loops`; no new option.
- **19-C, function-level privatization.** Opens only if 19-A's shared-temporary class reaches two programs or 5%, and
  after S16-95 and S16-72 merge; it extends S16-72's code path (no second privatizer) through internal clones with
  worker-private temporaries, using 19-B's summaries. Preserves initialization, lifetime, identity, live-out values,
  aliasing, interfaces, ABI and numerics; never persistent state; per-worker memory and cache cost in profitability.
  Two independently built patterns plus a negative shared-state case are test minimums; credit comes only from the
  generality gate. S16-72's MG result reaches no other program today, which is negative evidence to overcome.
- **19-D, runtime-guarded call parallelization.** Only the callee-summary extension of the S15-93/S16-73 guards,
  written after 19-B passes; guard reuse and amortization stay S16-73/S16-68 work. Exact legality condition, safe
  guard arithmetic, guard cost in profitability, serial fallback, reuse only when the conditions are proven unchanged.
  No legality from a training run (profitability tuning from an explicit training record stays allowed under US5).
- **19-E, LTO and function visibility.** Folded into 19-B's audit: how analysis facts reach the parallelizer and
  vectorizer, ordinary compilation against the user's `-flto`, sized on 19-A's other-TU time. Separate compilation,
  dynamic linking and interposition semantics are kept; LTO is never mandatory. The LTO-in-tuned-builds and PGO-inlining
  measurements (S15-45, S16-16, the staged S14-07 A/B) run once, under US5.
- **US1, expert restructuring (bounded research).** Classify every S14-09 host rewrite as ADR-0022 A/B/C; only
  reusable principles that transfer to KNC become candidates.
- **US2, scalar-residue inventory.** S16-39's full run on the frozen build with its stopping rule, sharing 19-A's
  capture. Its verdict is S20's entry: each escape class that reaches its stopping-rule share on two important programs
  becomes an S20 candidate. Scalar FP on IMCI is not a candidate here (S16-70 NO-GO); it reopens only through S16-52.
- **US3, combined parallel and SIMD execution.** Choice of parallel and vector dimensions, worker-private computation,
  reuse, register blocking, setup parallelization, and measured dispatch amortization (S15-23 region merging where
  S16-77/S16-64 data justify it); whole-card first.
- **US3a, advanced automatic parallelization** (the S16-83 rows S17 did not take; each implementation ticket cites
  its row id and is written after checkpoints 1-2 from the backlog tickets): IS integer histogram privatization
  (S16-123, S17); tramp3d alias and accessor analysis (shares 19-B's summaries); EP exact ordered map-and-fold
  (S16-14, moved to S17B; the exact ordered reduction and a fixed-tree reduction under upstream reassociation options
  are separate contracts); extrema and arg-extrema are S16-162 and S16-176 (S17B); MilkyWay; Bullet irregular
  dependences; the SYMGS follow-on if S17 checkpoint 3 deferred it.
- **US4, competitive workloads.** A predefined set of resident-data, kernel-dominated, regular whole-card workloads,
  reported with kernel and end-to-end times beside the broad results. A win counts only from useful computation.
- **US5, advanced auto-tuning** (S16-94 inventories and designs): profile feedback under the upstream
  `-fprofile-generate`/`-fprofile-use`; the training-record path (S15-46, S15-47, S15-48); `-mphinix` contents by
  corpus measurement (S15-43); LTO in tuned builds (S15-45) and PGO inlining (S16-16), sharing 19-E's audit; runtime
  tuning of worker count, schedule, chunk and prefetch distance joined with S15-88's selector. Results stay exact; no
  fast-math candidate; never tuned on held-out units or population V.

## Targets (indicators, not gates)

- The S17 population B indicator (1.5x, autopar against same-revision serial, ADR-0020 decision 4) is unchanged and
  carries no S19 credit.
- Owner's planning figure (2026-11-30): a further 1.5x geometric mean on the frozen S19 opportunity population, against
  the S19 start revision. It is confirmed or replaced at checkpoint 1 and then never moved. The lead's prior from the
  evidence is lower (about 1.1-1.25x on population B), because the measured call-blocked share is small; checkpoint 1
  says which.
- The opportunity population: every census or population B program whose class A+B share of card serial seconds is at
  least 10% (19-A's classes feed the A/B classification), selected by someone who has not seen prototype results,
  frozen before any prototype, always reported beside the unfiltered population B, the census-25 large set and V.
- Scorecard per S16-85 (amended): whole-program and phase speedups against GCC 5.1.1 (ADR-0017 headline) and against
  the S19 start revision (engineering metric), acceleration rate, accepted-but-unprofitable regions, remaining
  unaccelerated share on the fixed start-revision attribution (never post-optimization percentages), newly unlocked
  patterns, independent coverage, competitive gap, compile time and memory, code size, runtime overhead, correctness.
  Each IPA, LTO and clone ticket states a compile-time and code-size budget.
- Single-core research stays within 10-20% of capacity (ADR-0024 decision 4), including S20 feasibility work done in
  S19, unless the owner approves more after checkpoint 1.

## Checkpoints

1. **Attribution** (S16-92 with S16-97 and S16-39 on one capture): baseline on the frozen build, decomposition, bounds,
   classes, call-blocked and shared-temporary shares, the top recoverable bottlenecks, the confirmed or replaced
   target, the frozen opportunity population and development addition. Owner reviews targets and capacity.
2. **Feasibility:** bounded prototypes for the top candidates (19-B first if its share passes, US3a rows, US5 A/Bs);
   reject or defer what cannot pay. No 19-B/C/D card work before checkpoint 1.
3. **Implementation:** the strongest one or two mechanisms by credited application-time saving; a third only by
   explicit decision.
4. **Integrated validation:** the whole compiler against the frozen baseline and the host references; population V
   per the owner's decision on V reuse (below); remaining gaps and causes reported.

## Roadblocks

Per mechanism: share, smallest decisive experiment, correctness, benefit, cost, then implement, narrow, replace or
defer. If legality cannot be proved, the original strategy stays. If full interprocedural analysis is too costly,
narrower summaries, selective inlining or runtime guards. A story whose share does not appear at checkpoint 1 is
deferred, not researched further. No relaxed correctness to approach host speed.

## Definition of done

A reproducible competitive baseline; caller-side attribution of the principal gaps; a ranked inventory of recoverable
opportunities; the highest-value interprocedural mechanism(s) implemented and validated, reusing S17's profitability
machinery, with previously refused call regions eligible; useful whole-program benefit in at least two unrelated
application families (defined against the strata before measurement); compiler-generated results kept apart from
manual prototypes; independent generality evidence; S16-39's verdict handed to S20; a plain assessment of remaining
hardware and compiler limits.

## Work allocation

Codex engineers on the existing GCC slots, in this order: S17 leftovers, then S16-97 (attribution, no slot), then
19-B/19-C on a slot once 19-A shows a share. Roles from the roadmap map onto tickets: A interprocedural summaries
(S16-98), B parallelizer integration, guards and privatization (19-C, 19-D, US3a), C SIMD clones and vectorizer
(S20 feasibility only, within the capacity cap), D attribution and validation (S16-97, S16-92, S16-93, S16-84's
schema extended with IPA, LTO, clone and start-revision arms; no new harness). The lead owns architecture,
integration, card scheduling, acceptance and scope. The digital twin is optional.

## Independent challenge

Unfamiliar applications across strata H, S, N, C, G and B, Einstein@Home among them, are declared challenge
applications under population V's rules (S16-93): engineers never see their sources, no tuning before their one
measurement, and a challenge that becomes a development target is replaced. Einstein@Home needs a configuration
without FFTW (held out) or a frozen FFTW built outside the measurement, and its download and licence are the owner's
decision; GPL sources stay in `.work` staging, never in the repository.

## Review of the roadmap (2026-11-30, lead)

- Adopted: the S19-S21 allocation, the principles, 19-A to 19-E, the roadblock rule, the scorecard additions,
  multi-instance throughput reported separately, FFTW held out, S17 and S18 unchanged.
- Folded into existing work to avoid duplication: 19-A extends S16-64 and shares S16-39's capture; 19-B absorbs
  S16-11; 19-C extends S16-72; 19-D extends S15-93/S16-73; 19-E joins 19-B's audit and US5; S20's stories are the
  existing tickets (SPRINT-20); SYMGS, EP map-and-fold and measured dispatch amortization stay in S17/S19 rather than
  S21.
- Kept from the 2026-11-29 charter although the roadmap does not name it: US5 advanced auto-tuning (owner's earlier
  instruction), US1, US4 and the competitive decision rule.
- Owner decisions requested (inbox): where the release (M7) goes now that S20 is a development sprint; whether
  population V is split into V19/V20 or a second sealed set is selected for S20; the Einstein@Home download.

## Tickets

S16-85 (baseline score, first), S16-92 (competitive baseline and attribution, checkpoint 1), S16-97 (19-A census
extension), S16-39 (scalar-residue full run, US2 and S20 entry), S16-93 (population V and challenge applications),
S16-98 (19-B interprocedural summaries, design and feasibility), S16-94 (US5 design). 19-C, 19-D, US3a and US5
implementation tickets are written only after checkpoints 1-2, each through the entry gate.

## Consultant literature review (2026-12-01, owner: after Milestone C)

- S16-128, the literature gap-matrix addendum, runs first among the host-only preparation work.
- Conditional rows:
  - US3: Park HPCG phase fusion beyond the sweep pair, gated by the ADR-0020 generality gate.
  - US4: published KNC application rewrites (Hadade, CAMWA, CPC 2016, Al Farhan) as labelled references only, never counted as compiler results.
  - US5 (S16-94): prefetch-distance design inputs (Hadade, ISPASS 2015), and treating a user prefetch in x64 code as a hint, if S16-117 shows hand-prefetched hot loops.
- Details: docs/research/consultant-knc-literature-review-2026-12-01.md.

## Consultant review: general-purpose automatic acceleration (2026-12-01 14:52 EST)

- **19-B (S16-98) is re-scoped as SUIF-style shared region facts.** One conditional fact record per candidate region (call effects, bounds, private storage, reductions, runtime-checkable assumptions) is combined into one independence proof before outlining.
  - Gate: Milestone C accepted and S16-111, S16-113, S16-112 and S16-123 merged. The design starts host-only.
  - Acceptance is of the enabling class.
- **US3a: general reduction family.** argmin/argmax with a first-winner rule, FP min/max with NaN and signed-zero rules, and multiple accumulations into independent outputs.
  - Gate: ADR-0024, with layer-1 reach on three corpus programs (naive first) and a layer-2 time share.
- **US3a research row: multicore stable two-pass filter and compaction.** Count, then ordered prefix, then stable scatter, together with scan/prefix recognition.
  - Gate: S16-128 provides a sized, timed count of compaction loops in the corpus.
- **US3 and US5: cost-model audit checklist.** Work per iteration, readiness, placement, packing, private footprint and merge, repeated dispatch, bandwidth, guard cost.
  - Only if the S16-69 gate shows selection regret that one of these explains.
- **19-D: Fine-Grained Program Versioning (MICRO 2024)** as a design reference for run-time-guarded call parallelization.
- **S16-128 scope extended:** the consultant's three focus areas (SUIF-style cooperating analyses, Revec widening, upstream filter vectorization), with an eight-column row schema. Details: `docs/research/consultant-general-autoacc-review-2026-12-01.md`.

**Added 2026-12-03 (owner): memory work, gated by S16-217 (S17B).** S16-218: indexed prefetch on by default under `-fprefetch-loop-arrays`, plus context-aware pricing for gather loops (ADR-0020 amendment 2 criteria). S16-219: automatic NR/NGO store strategy, replacing S16-13. Each starts only on S16-217 GO: at least 3 programs across 2 strata with at least 5% of time. S16-217's report (2026-12-03) adds four gaps that no other ticket owns, under the same gate: S16-228 scatter lowering (6.4x hand vs compiled), S16-229 duplicate-key histogram (5.4x), S16-230 transpose loop blocking (4-9x) and S16-231 strided-stream prefetch schedule (2x).
