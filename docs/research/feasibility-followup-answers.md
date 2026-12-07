# Consultant follow-up: Virtual IMCI (S16-105) and Synthetic Big Core (S16-106), consolidated answer

**Bottom line**
1. Both NO-GO decisions stand. The lead rechecked every number against the raw records and found none wrong. Some wording, scope and classifications needed corrections, which are marked below.
2. Virtual IMCI: running a single result in an IMCI lane gains nothing. The arithmetic ties x87 (4.03 vs 4.09 ticks/update), and staging operands into the lane costs extra. Packing 2-4 independent results works (1.49x / 2.43x) only when 2-4 independent recurrences exist and enough work stays in registers to pay for the packing and unpacking.
3. Synthetic Big Core: most of the gain came from scheduling within one thread. Interleaving the serial loop took it from 545 to 305 ns/value, which left the sibling pipeline only 1.04x, at 1.92x the context-time. In-thread prefetch beat the NPB-IS helper thread.
4. S20: GCC's SLP leaves 2-4-wide independent recurrences scalar. Pricing partial-width packs in SLP is a research-backlog item, and it needs no virtual SSE2 model.
5. S19: before any helper-thread or pipeline idea, compare against in-thread prefetch and a serial schedule that overlaps the same stages. No S19 gain has been demonstrated, and no synthetic-core infrastructure is needed.

Sources:
- A = `.work/_shared/S16-105/`: Results = `run-state/logs/s16_105_results-20261130-234403.log`; Model = `run-state/logs/s16_105_model-20261130-233329.log`; also `one.out`, `two.out`, `research/s16-105/{build.py,region.c,driver.c}`.
- B = `.work/_shared/S16-106/{card.out,extended.out}`; R = `.work/S16-106/docs/research/s16-106-feasibility.md` (line numbers, worktree commit 33685904, not yet on main); `research/s16-106/{probe.c,extended.c}`.
- Units: medians of 7 trials, in TSC ticks per output unless stated.

## 1. Virtual IMCI

**1. Results by width.** One context, 65 ordered adds, loads and stores included. Each cell is scheduled x87 / plain IMCI (Results, `1 scheduled` / `1 plain`, rounds 65).

| Type | 1 result | 2 results | 4 results | Full width |
|---|---|---|---|---|
| FP64 | 287.85 / 283.94 (1.01x) | 210.93 / 141.90 (1.49x) | 172.45 / 70.95 (2.43x) | W8: 170.85 / 35.47 (4.82x) |
| FP32 | 287.86 / 283.79 (1.01x) | 210.90 / 141.90 (1.49x) | 172.45 / 70.97 (2.43x) | W16: 161.25 / 17.74 (9.09x) |

The full-width column is not a gain from virtual IMCI. Ordinary GCC auto-vectorization already reached 37.85 at FP64 W8 and 18.87 at FP32 W16, so hand IMCI beat GCC by only 1.07x and 1.06x there. GCC auto stayed scalar at the following widths (Results lines 5, 7, 9):

| Width | GCC auto (scalar) | Scheduled x87 |
|---|---|---|
| FP64 W2 | 215.92 | 210.93 |
| FP64 W4 | 174.96 | 172.45 |
| FP32 W8 | 269.98 | n/a |

**2. Single lane: slower whenever the operand must be staged (lead-corrected).**
- Resident and prepacked arms tie x87: masked 285.83 and plain 283.94 vs x87 287.85. Marginal cost is 4.03 vs 4.09 ticks/update.
- Every staged variant lost, for both types and both densities:

| Case | IMCI vs scheduled x87 |
|---|---|
| FP64, 65 steps, compact | 0.932x |
| FP64, 65 steps, pack_in | 0.941x |
| FP64, 65 steps, extract | 0.960x |
| 1 step, compact | 26.21 / 53.22 = 0.49x |
| 1 step, mask | 0.93x |
| Two siblings, 65 steps, compact | 154.22 / 174.26 = 0.885x |

- Dominant reason: operand preparation and extraction through aligned memory, not arithmetic latency. At 65 steps, pack_in costs +21.9, extract +15.9 and compact +24.9 ticks/output over plain. The arithmetic is one useful add per latency-bound vector add, about 4.0 ticks vs 4.1 for x87. (one.out / two.out, FP64 W1 rows.)

**3. Where the 2.4x at four results comes from: parallel arithmetic, essentially all of it (lead-sharpened).**
- Inner loops (disassembly of `scheduled_d4` at 0x40560f; build.py 44-47, 77-83):
  - x87: 4 fadd + dec + jne, with no fxch, fld/fstp or spills.
  - IMCI: vaddpd + dec + jne.
- x87 stack operations and register allocation therefore contribute about 0 at W4.
- Per iteration, x87 takes 10.09 ticks and IMCI 4.02 (2.51x), against a 2x instruction ratio. The lower instruction count is the same mechanism as the parallel arithmetic and does not fully explain the time ratio.
- Dynamic counts are 403 (x87) and 200 (IMCI) per call (Model lines 57, 117). These are twin-predicted counts, not PMU counts, and each includes one adapter record, so the callees are 402 and 199.
- IMCI "extraction" in the 200 is one full aligned vmovapd store to a padded block (0x405660), not scalar extraction (lead-corrected wording).
- Fixed per-call cost at 1 step: 44.2 ticks (x87) vs 26.2 (IMCI).

**4. Boundaries.**
- The 2.43x includes an aligned prepacked load, the increment broadcast and a full 64-byte padded store (build.py 63-71, 88).
- With compact scalar inputs and outputs (packing and extraction included), FP64 W4 is 79.95 vs 172.45 = 2.16x. Two siblings: 1.97x.
- Caveat (lead-added): this relies on 64 resident updates to amortize the boundary. At 1 step, compact loses: FP64 16.05 vs 11.05 (0.69x), FP32 14.06 vs 11.05 (0.79x).

**5. Why HPCG SpMV reached only 1.01x.** The consultant's six candidate reasons, in order:

| Candidate reason | Finding |
|---|---|
| Insufficient independent calculations | Partly. 256 of 512 rows formed eligible groups (64 groups), carrying 5808 of 10648 nonzeros (54.5%) (region.c `matrix()`). |
| Packing overhead | Dominant. `dot_four` (0x405f23) spends 20 scalar packing instructions per term (indexed loads and stores) for 3 vector instructions plus 4 loop instructions: 27 instructions per four row-terms vs 28 scalar (4x7). Packing consumed essentially all of the arithmetic saving. |
| Irregular memory access | Shows up as the indexed scalar packing above. |
| Memory latency | UNKNOWN; no PMU was sampled. |
| Insufficient coverage | UNKNOWN (see Q6). |
| Existing compiler optimization | No. GCC's loop is scalar x87 (`spmv_serial` at 0x403b60: movslq, fldl, fmull, add, faddp, cmp, jne). Agent A's citation for this is replaced by that disassembly (lead-corrected). |

Ratios: 436.00 / 431.49 = 1.010x at one context, with overlapping ranges (431.46-435.84 vs 435.14-456.31). Two siblings: 0.964x, with disjoint ranges.

**6. Scope.**
- The ratio covers the extracted single-rank SpMV region on the dyadic input, including grouping, fallback and extraction.
- SpMV's share of the whole application is UNKNOWN.
- The measured application share belongs to SYMGS, a different region: 483.157 of 711.065 s (68%, S16-64).

**7. Precision equivalence.**
- Synthetic timed inputs were exact in both domains, with contraction disabled.
- The probes ran in all four rounding modes, not only directed ones (lead-corrected). The difference already appears in default round-to-nearest: x87 0x1.0000000000002p+53 (sw=220) vs IMCI 0x1p+53 (mx=200020) (one.out, `FP ... 8 rc=0 case=4`).
- Default SYMGS first differs at index 2, and solver-input SpMV at index 1 (driver.c 108-122). The packed solver-input timing was therefore suppressed.
- Did excess precision eliminate a profitable path? Not as far as the evidence goes (lead inference):
  - The same SpMV path tied on exact input (1.010x).
  - Solver-input serial time matches dyadic serial (436.18 vs 436.00).
  - SYMGS resident lost to default (473.69 / 535.53 = 0.885x). Its apparent win used a store-forced volatile x87 reference.
  - The blocker is performance, not numerics. A direct measurement of packed solver-input SpMV is UNKNOWN.

**8. GCC route.** Yes in principle. SLP with physical IMCI modes can express independent outputs, and GCC already packs at full width (Q1). The missing piece is SLP cost modelling: pricing partly occupied groups, pack formation, extraction, memory extent and exception safety. Automatic profitability on a real narrow region is UNKNOWN.

**9. Decision.** Yes. Reject single-lane scalar fallback; keep partial-width packing as a selective research item. The measured W2 crossover was against non-unrolled x87. That about 4 lanes are needed against unrolled x87 is an inference.

## 2. Synthetic Big Core

**10. What let serial nearly match.**
- Independent-instruction interleaving (software pipelining) within one context: after each node load, the loop prefetches the successor (extended.c:63). It then runs 768/32 = 24 Horner steps of the previous batch on two packed accumulators (extended.c:52-72).
- Serial time fell from 545.20 to 304.74 ns/value (range 302.95-307.74).
- Batching alone already had packed evaluation plus one next-node prefetch per batch (probe.c:240-243).
- The separate shares of prefetch and scheduling are UNKNOWN.

**11. Can GCC-KNC reproduce it automatically?** UNKNOWN. GCC emitted the prefetch and the packed FMAs from hand-transformed source. Reproducing it needs three things GCC was not shown to do:
- Find independent work downstream of a dependent walk.
- Prove that buffering preserves traversal and output order.
- Schedule pieces of the previous batch between dependent loads.

No compiler-pass experiment isolated which of these is missing (R48, 92, 114).

**12. Communication costs.** Offset 0 (B, card.out / extended.out):

| Measure | Sibling | Cross-core |
|---|---|---|
| Depth-1 round trip | 85.95 ns | 1289.07 ns |
| Estimated one-way (half the round trip) | 43.0 ns | 644.5 ns |
| Batch-32 queue rate | 87.9 Mwords/s (11.38 ns/word) | 32.3 Mwords/s (30.98 ns/word) |
| Dispatch | 29.7 us (22.86-31.84) | 316 us median |

- The cross-core dispatch sample is bimodal (lead-added): 3 of 7 reps at 72.8-74.7 us and 4 at 316-338 us.
- Direct one-way latency is UNKNOWN.
- Minimum profitable granularity on a sibling lies between degree 96 and degree 768, that is 36.86-259.09 ns of isolated evaluation per value. Only degree 768 won, and the lower-degree comparisons span launches. The exact minimum is UNKNOWN.
- Cross-core execution never reached break-even (R79-86, 112).

**13. NPB-IS helper at 0.91x.** The helper did reduce stalls, but inline prefetch did better.
- Helper gain: 50.67 - 30.53 = 20.14 ns/key, measured against a matched publishing worker with a sleeping sibling. Report R56 calls the baseline "publication alone", which would give 20.10; that is a wording slip in the report, not in the answer.
- Cost of publishing and the changed loop: 50.63 - 40.70 = 9.93 ns/key over plain scatter. This includes lost key-stream prefetch and different unrolling.
- Inline prefetch (16) finished at 27.87 vs the helper's 30.53. Verification run: 27.80 vs 30.49, paired median 0.911x (0.904-0.913).
- A sleeping sibling changed nothing measurable: plain 40.72 vs 40.70. "waiting" mode parks on a condition variable (probe.c:260-261, 314-315).
- The split between memory stalls, issue and coherence is UNKNOWN; no PMU was sampled.

**14. Real-application pipeline?** No.
- The only real-application region was the NPB-IS helper.
- The decoupled pipeline and extra-consumer trials used a synthetic dependent walk with a polynomial map.
- Real-application DSWP is UNKNOWN (R7-8, 24-26, 90).

**15. Did cooperating cores ever win?** Only sibling contexts, in one synthetic case: degree 768.
- Reused: 1.0385x (1.0325-1.0529). Cold, creation through drain: 1.0373x (1.0292-1.0426).
- Cost: 1.92x the context-time (2 x 38.350 / 39.943).
- Cross-core never won. The remote pipeline at batch 32 ran 316.7-318.1 ns/value vs interleaved serial at 286.6-304.7, and these comparisons span launches.
- Adding a remote consumer gave 0.994x (0.977-1.005).

**16. Scope of rejection.** Only the tested decompositions, placements and work balance.
- At the scaling point, evaluation took 259 ns/value and discovery 307 ns/value. The dependent walk bounds the pipeline, so adding consumers cannot help at this balance.
- Other balances and other applications are UNKNOWN (R110, 114-116).

## 3. Experimental confidence

**17. Repetitions and variability.** Both studies ran 7 interleaved trials per arm.
- IMCI: ranges are tight. At W4 FP64, IMCI ran 70.95-71.29 and x87 172.44-172.47. SpMV ranges overlap at one context (Q5).
- Big Core: all 7 reused sibling-pipeline pairs exceed 1 (1.033-1.053), and all 7 cold pairs exceed 1 (1.029-1.043).
- If the consultant's "1.04x" means the original sibling pipeline vs interleaved serial, it is 1.0425 (1.033-1.058), also above 1 in all 7 pairs.
- So the sign is distinguishable from noise within one launch. Stability across launches is UNKNOWN. The citation is R23, not R22 (lead-corrected).

**18. Budget and omissions.** Both budgets covered the main hypotheses:

| | IMCI | Big Core |
|---|---|---|
| Runner time | 0.082 card-minutes | 2.4784 card-minutes |
| Lead charged (of 30) | about 2 | about 6 |

Omitted, with outcome UNKNOWN:
- IMCI:
  - an unrolled hand-x87 reference
  - a once-set 53-bit x87 SYMGS reference
  - a whole application using narrow packs
  - PMU sampling
- Big Core:
  - a combined inline target and key-stream prefetch control
  - a real-application DSWP
  - a heavier map (about degree 1500 or more)
  - a second sibling consumer
  - PMU sampling

**19. Reopening threshold** (brief `docs/research/feasibility-virtual-imci-synthetic-core-brief.md:319-325`). All of the following must hold:
- Results are exact under the region's permitted numerical contract.
- The gain is at least 1.25x on a real region, reproducible across launches, with preparation, extraction, dispatch and drain included.
- The baseline is the strongest serial control: unrolled x87, or in-thread prefetch with an interleaved schedule.
- The region's measured share gives a credible route to a 5% whole-application gain, or the gain applies across applications.

For scale: even at 100% coverage, 1.039x saves only 3.75% of elapsed time.

## 4. Final assessment

| Mechanism | Classification |
|---|---|
| Virtual IMCI, single-lane scalar fallback | **Fundamentally unprofitable on KNC** under the default contract (lead-corrected from Agent A's "insufficient evidence"). Resident arithmetic has no headroom (4.03 vs 4.09), every staged variant lost (0.49-0.96x), and the only real ordered region lost (0.885x) and changed results. Caveat: one real region. |
| Virtual IMCI, partial-width packing (2-4 results) | **Technically effective but too narrowly applicable.** 1.49x and 2.43x synthetic, but the real SpMV tied. |
| Full-width IMCI on independent outputs | **Effective but already achievable through simpler compiler transformations.** GCC auto reaches within 1.06-1.07x. |
| Big Core, NPB-IS helper thread | **Effective but already achievable through simpler compiler transformations.** The helper recovered stalls, but in-thread prefetch won (0.911x). Lead classification per mechanism; Agent B classified the whole of Big Core as "insufficient evidence". |
| Big Core, sibling decoupled pipeline | **Effective but already achievable through simpler compiler transformations.** Serial interleaving captured 545 to 305 ns/value; the pipeline added 1.04x at 1.92x context-time. |
| Big Core, cross-core pipeline or extra consumer | **Insufficient evidence for production implementation.** It never broke even (0.994x; remote trailed at every degree). Heavier maps were untested. |

**Reusable compiler insights.**
1. A pack's lifetime must pay for both of its boundaries. Profitability is roughly resident updates x (scalar marginal cost - vector marginal cost) > pack cost + extract cost, measured against the strongest scalar schedule, not plain x87.
2. On KNC x87, a latency-bound recurrence costs about 4 ticks per update. Independent recurrences, not wider single results, are what vector lanes can exploit.
3. In SpMV-like loops, scalar gather-and-pack costs as much as the arithmetic it saves. Packing pays only when operands are already contiguous or reused.
4. Helper threads and pipelines must be judged against in-thread prefetch plus an interleaved serial schedule. Most "pipeline" gain is serial scheduling.
5. KNC communication scale: about 86 ns sibling and about 1.3 us cross-core per round trip. Cross-core dispatch costs 73-338 us, so fine-grained cross-core cooperation is ruled out at these work sizes.

**S19 (competitive recovery).** No demonstrated opportunity. Before proposing threads, check that GCC-KNC emits in-thread prefetch at a suitable distance and overlaps independent work with dependent loads, using existing prefetch and scheduling passes. Gains on release workloads are UNKNOWN.

**S20 (advanced vectorization).** One research-backlog candidate: SLP cost modelling for partly occupied packs of 2-4 independent recurrences, which GCC currently leaves scalar (Q1). A related candidate is packed evaluation downstream of a dependent walk. Both live inside GCC's existing SLP and vector-mode machinery; no virtual SSE2 execution model and no synthetic-core runtime infrastructure is needed. They stay in the backlog until a real eligible region meets the Q19 gate.

## Consultant decision (owner-forwarded, 2026-12-01)

- Both NO-GO decisions are accepted for production, and the investigations are closed without expanding their scope.
- **S19:** the serial interleaving result (545.20 to 304.74 ns/value) is kept as a research candidate. Investigate automatic discovery of independent downstream work, legal buffering, prefetch placement and software pipelining when a representative real application shows the same limit. Do not assume existing scheduling reproduces it. Compare any helper-thread idea with the strongest in-thread prefetch and interleaving first. No synthetic-core infrastructure.
- **S20:** partial-width packing of independent recurrences is kept as a research candidate. Before changing the SLP cost model, establish whether the vectorizer:
  1. fails to discover the independent operations;
  2. finds them but cannot represent a legal partial pack;
  3. builds the pack but rejects it as unprofitable.

  Study pack amortization across regions, reusable vector representations and the removal of unneeded pack and extract steps. Use physical IMCI modes and GCC vectorization only; no virtual SSE2 model.
- **Classification:** single-lane IMCI is rejected as a general scalar fallback for the tested workloads; this is not a universal proof. Synthetic big core is rejected for the tested configurations; real-application DSWP remains unverified. The reopening criteria stand.
- **Process model for future moonshots:**
  1. state the mathematical hypothesis;
  2. build the smallest prototype;
  3. compare it with the strongest conventional alternative;
  4. measure the full overhead;
  5. extract reusable knowledge;
  6. stop when production profitability is not shown.
- No new tickets, card experiments or changes to S17 and S18.
