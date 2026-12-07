# S14-48 Pointer-chasing tree walk: model, emitted-code audit, next-node prefetch

Ticket S14-48 (research, standard tier, no GCC change, no card job). Region: MilkyWay Barnes-Hut force walk
(`nbGravity`, threaded tree via Next/More), knc-boinc large case. Inputs are knc-boinc's, read-only:
`docs/research/s8-force-model.md` (counted tree, S8-08), `.work/S12-01/docs/research/s10-force-walk.md` and
`s10-walk-memory.md` (twin runs on the real linked `nbGravity` and captured trees, S10-02/S10-07), their `STATUS.md`
windows 8 and 14 (2026-11-17), and the repros `probes/walk-prefetch.c` (copied to `s14-48/walk-prefetch.c`) and
`probes/s10_walk_scalar.c`. The S8-08 paths named in the ticket moved to knc-boinc `.work/S12-01/` (same content).
All card numbers below are knc-boinc measurements from 2026-11-17 (before the 2026-11-20 ECC-off boot); nothing here
is compared with a newer run.

## Verdict

The "4-5x above model" gap is a timing-scope error, not a walk problem. The 13.0 s figure is the whole force phase;
knc-boinc's own walk profile (window 8) puts the walk (`nbGravity`, accumulated per thread) at **3.05 s** of 12.43 s
active force-loop time. The other ~75% is other force-phase work outside the walk: external potential, LMC,
dispatch, clock reads and gaps between chunks (window 8's active-minus-walk). S12-01's x86 split puts the external
potential alone at only about 4% of active time, so the 75% is not mainly the potential.

The walk itself is at about **0.9x the core's x87-unit occupancy floor** at 4 threads per core. Each accepted
quadrupole cell needs 4 x87 divides and 1 fsqrt, the divider is not pipelined, and the four threads share it. That
ratio assumes all four threads on a core load the x87 unit at once. The walk is only ~25% of each thread's active time,
so the comparison holds only if the siblings' other force work loads the unit as hard as the walk does. Against the
walk's own per-thread chain, a residual of about 1.2-1.9x is not settled (section 1). Next-node
prefetch removes miss stalls from each thread's chain, but at 4 threads per core those stalls are already hidden behind
the other threads' x87 work. So it cannot pay there. The model says <= 1.1x, the twin predicted 3%, and the card gave
+0.9% (null). It can pay only at 1-2 threads per core, and those configurations stay at or above the 4-thread baseline
even with the hint. No new compiler ticket and no card job: no measurement on the staged list could change a decision.

| Rank | Cause | Share of the 13.0 s vs ~2.9 s gap | Follow-up |
| --- | --- | --- | --- |
| 1 | Force-phase timer includes other force-phase work: external potential, LMC, dispatch, clock reads and gaps (12.43 - 3.05 = 9.4 s in the active loop outside the walk; the potential alone is ~4% of active time on x86, S12-01) | about 93-99% | source-level, knc-boinc's side (they already moved speed work to real-steps, their S10-06) |
| 2 | x87 unit occupancy: 1,432 divides + 402 fsqrt per walk on a non-pipelined divider shared by 4 threads | the walk's own 2.76 s floor; knc-boinc's 1.6-2.5 s model left out fsqrt and the non-divide x87 work | S14-44 (scalar double in zmm lane 0: no-go, closed); fewer divides needs reassociation, so the compiler may not do it under strict binary64; knc-twin calibration `latency.x87_sqrt` would firm up the floor |
| 3 | Residual walk time above that floor (about 0.3 s, ~10%): x87 stack spills and reloads, memory-operand forms, compare/status chains, imperfect packing | ~3% of the gap | S15-04 (closed no-go: legal fixes model about 1.3% whole-program); S14-03 (folded memory-operand cost, done) |
| 4 | Dependent Next/More chain latency (misses) | ~0 at 4 threads per core: hidden by sibling threads | no ticket: next-node prefetch only helps at 1-2 threads per core; S15-27 measured the generic chase case; S12-27 does not apply (one walk's iterations are serially dependent; walking two bodies per thread is a source-level change) |

## 1. Model

```text
Model
Region / fixed work / profile share p / plausible s / Amdahl cap: nbGravity walk, large case 20,000 bodies, 111 maps,
  2,220,000 walks; p(walk of force phase) = 3.05/12.43 = 0.25 (window 8 profile); s for prefetch <= 1.1 at 4 t/c;
  force-phase cap 1/(1 - 0.25) = 1.33 for a free walk.
Hardware / profile / cores / threads per core / compiler: 7120 full, 60 cores x 4 threads (240), card runs used
  knc-boinc's GCC-KNC -O2 -march=knc -ffp-contract=off -fno-math-errno build; repro asm from gcc-knc-16.2.0-5.
Accounting unit / time unit / evidence date: one body walked; core cycles at 1.238 GHz (TSC 1.232 GHz, 0.5% apart,
  ignored); evidence 2026-11-16..18; uncertainty band 15%, wider where marked "assumed".
```

Workload facts per walk (S8-08 counted actual tree): V = 489.8 node visits, I = 402.2 accepted interactions
(C = 314.0 quadrupole cells, B = 88.2 bodies), O = V - I = 87.6 opened cells, 1,087 distinct 64-byte lines.
9,250 walks per thread, 37,000 per core. Instructions per path, counted from
`s10_walk_scalar.c` at -O2 -march=knc (section 2): opened cell 28, body 60, quadrupole cell 126; per walk
87.6x28 + 88.2x60 + 314x126 = **47,309** (96.6 per visit). The twin's dynamic count on the real linked `nbGravity`
is 43,939-51,121 per walk (S10-07/S10-02), so the repro matches.

Measured: 3.05 s per thread = 3.776e9 cycles / 9,250 = **408k cycles per walk per thread = 102k core cycles per walk**
at 4 threads per core (window 8, `WALK_PROFILE`, balanced: max thread 12.64 s of loop time).

| Term | Formula | Inputs | Source | Per walk (core cycles) / card s |
| --- | --- | --- | --- | --- |
| x87 divider occupancy (rigorous part) | (4C + 2B) x div occupancy | 1,432.4 divides; 37.94 ticks/divide/core | S8-08 counts; `x87_core_reciprocal_throughput.divide` [R] | 54.3k per core / 1.62 s |
| fsqrt on the same unit | I x sqrt cost | 402.2; 70 cycles | knc-twin `latency.x87_sqrt` [assumed, P5 prior, not measured on KNC] | +28.2k / +0.84 s |
| x87 unit occupancy, all x87 work | C x 247 + B x ~156 + O x ~10 | 247 cycles per quad interaction | S15-04 census, twin `bounds` on the same loop [assumed fsqrt] | **~92k / 2.75 s** |
| Core issue | instructions / (1 or 2 per bundle) | 47,309 | counted repro; `core_bundle_rate` 1 [V], x87 issues alone (twin) | 23.7k (all paired) to 47.3k (none) / 0.71-1.42 s |
| Thread chain, x87 dependencies | per path: opened ~30, body ~190, quad ~380 (dist 15, compare 7, sqrt 70, 2-4 divides 39 each, accumulators) | `x87_dependency` 3.02 / 39.25 [R]; `x87_compare_chain` 7.1 / 13.1 [R]; sqrt [assumed] | counted asm | ~139k per thread |
| Thread chain, misses | 180 memory x 357 + 489 L2 x 24.4 + 142 DTLB x 29 | twin S10-07 cold sample on the captured tree (8 walks) | `memory_load_latency_idle`, `l2_load_latency_idle` [R]; twin DTLB [assumed] | ~80k per thread |
| Thread chain total (in-order: stalls add) | sum of the two rows above | | | ~219k per thread = 55k per core at 4 t/c |
| Compare/status chains | 402 sites x 7.1-13.1 | | `x87_compare_chain` [R] | 2.9-5.3k per thread (inside the chain row) |
| Spills, reloads, memory operands | 3/visit target reloads; 5/interaction eps copy; 6+6 accumulator load/store; 6 quad temps | ~9.7k instructions per walk (20%) | counted asm | inside the issue row; S15-04 modeled the legal fixes at 3.7% of compute |
| All-cold latency (knc-boinc S8-08) | 1,087 lines x 356.5 | | S8-08 | 388k per thread; a scenario, not additive with x87 at 4 t/c, and the twin sees only ~180 memory misses per walk |

T_lb (4 t/c, per core): 54.3k rigorous (divider, R), 92k conditional on the assumed fsqrt cost and the twin's x87
occupancy (S15-04). That is 1.62 s / 2.75 s on the card.
T_pred: per core = max(x87 unit, issue, thread chain / threads), plus 0-20% for imperfect packing.

| Threads per core | x87 unit (per core) | Thread chain / threads | T_pred per walk (core) | T_pred card | T_meas |
| --- | --- | --- | --- | --- | --- |
| 4 | 92k | 55k | 92-110k | 2.75-3.3 s | **3.05 s** (window 8) |
| 2 | 92k | 110k | 110-130k | 3.3-3.9 s | not measured |
| 1 | 92k | 219k (+ issue at 2 cycles/bundle not hidden) | 220-300k | 6.6-9.0 s | not measured |

Utilization at 4 t/c: T_lb/T_meas = 0.53 (rigorous) / 0.90 (conditional); T_pred/T_meas = 0.90-1.08;
x87 unit 0.90, issue 0.23-0.46, thread chain 0.54. These are modeled ratios, not PMU readings.

Per-core division assumption: these per-core ratios divide the per-thread walk time (408k cycles per walk) by 4, as if
all four sibling threads were walking at the same moment. In window 8 the walk is only ~25% of each thread's active
time. So the 0.53 and 0.90 hold only if the siblings' non-walk force work (other ~75%) loads the x87 unit as hard as
the walk does, and that is not measured. Per thread, the measured 408k cycles against the modeled 219-300k per-thread
chain leaves a residual of about 1.2-1.9x that is **not settled**. It could be sibling x87 or issue contention, more
misses than the cold twin sample shows, or a model error. Also, S15-04's twin gives 363 cycles per quad interaction at
4 contexts (314 x 363 = 114k per walk per core), which is above the measured 102k. So the assumed fsqrt/x87 prior is
probably high, and the 0.90 conditional floor ratio is probably an overestimate. If the division assumption holds,
the walk sits inside the 15% band of its conditional floor: stop tuning code order or latency. A substantial gain needs fewer x87
divide/sqrt operations or more x87 units, and neither is the compiler's to give under strict binary64.

## 2. Emitted-code audit: GCC-KNC 16.2.0-5 vs MPSS GCC 5.1.1, same source, -O2 -fno-math-errno -ffp-contract=off

Compiled from `s10_walk_scalar.c` (and `walk-prefetch.c`) with both compilers on 2026-11-20 (`-march=knc` for
GCC-KNC; 5.1.1 targets k1om by default). Outputs in `.work/_shared/S14-48/` (not kept in git).

| Path, instructions | GCC-KNC | GCC 5.1.1 |
| --- | --- | --- |
| opened cell | 28 | 31 |
| body interaction | 60 | 62 |
| quadrupole cell | 126 | 131 |
| per walk (counted mix) | 47,309 | 49,318 (+4.2%) |

| Instruction class (per occurrence) | GCC-KNC | 5.1.1 | Avoidable? Producing pass or cost |
| --- | --- | --- | --- |
| target x/y/z reloaded from the stack, every visit | 3 | 3 | x87 register allocation (IRA/LRA plus reg-stack). The quad path needs depth ~14 against 8 stack registers (S15-04), so the invariants spill. Not avoidable on x87 |
| `eps` copied to a local array, indexed load, every interaction | 2 load + 2 store + 1 indexed (third element only on its branch) | 3 + 3 + 1 (always) | SRA cannot scalarize a variable index (S15-04 mechanism B, 0.6%, no-go); source-level |
| accumulators a.x/y/z as load-add-store | monopole 3+3, quad 3+3 | 2+2 and 2+2 (z kept in a register) | store motion does promote them at GIMPLE; the spill comes from the x87 depth limit in LRA (S15-04 mechanism A, no-go). 5.1.1 keeps one more in a register: 4 more memory ops per quad cell for GCC-KNC, about 1% of instructions |
| quad temporaries qx/qy/qz spilled and reloaded | 2 stores + 4 reloads | 3 stores + 6 reloads | same x87 depth limit |
| opening test | `fcoml mem; fnstsw; testb; je` (4) | `fldl; fxch; fucom; fnstsw; fstp; testb; je` (7) | GCC-KNC is better. `fcom` is also the right form for C `>=` (signals on NaN); `fucom` is the quiet form |
| `fxch` | 6 on the quad path | 6 on the quad path + 1 on the opening test | reg-stack.cc stack permutation; inherent to x87 |
| duplicated stack-pop tails (4-5 `fstp`) at each exit | 3 copies | 3 copies | reg-stack equalizes stack depth at the join; bb-reorder duplicates the tail. One copy runs per visit |
| fsqrt / fdiv | 1 / 2 (body), 1 / 4 (quad) | same | source arithmetic; strict mode keeps all of them |

No regression against 5.1.1: GCC-KNC emits 4% fewer instructions per walk. Every avoidable class is an x87
stack-depth spill or the indexed local array, both measured no-go in S15-04. `walk-prefetch.c` gives the same picture.
Both compilers keep x/y/z and the sum in x87 registers. GCC-KNC uses `fcoml` where 5.1.1 uses `fldl; fxch; fucom`.
An accepted body takes 22 instructions with either compiler. An accepted cell takes 26 with GCC-KNC and 29 with
5.1.1. Neither emits a prefetch.

## 3. Next-node prefetch

**Transformation.** At node q, hint both possible successors, `*Next(q)` and `*More(q)`, before the opening test
decides between them. This is what knc-boinc's guarded `vprefetch0` (`WALK_PREFETCH`) does. The hint then has the
current node's work to hide behind: about 30 cycles for an opened cell, ~190 for a body and ~380 for a quad cell,
against 357 for a memory miss.

**Legality.** The hint itself is legal for any address, including NULL or garbage: R27 (ISA 327364-001) p.641,
VPREFETCH0. The manual says the instruction is a hint that may be dropped and may name invalid addresses without
memory faults. Verified in the source; architectural specification, not a production stepping experiment. The
obstacle is the load of the successor field. A one-node-ahead hint must read the field that the chosen path does not
use, which is a speculative load. GCC may hoist a load only when it can prove it cannot trap
(`tree_could_trap_p`, if-conversion's same-base, same-offset rule). A different field of the same `*q` is not proven
by an access to `q->x`. In MilkyWay's baseline layout, a body's `More` slot (offset 72 in a 96-byte body) lies inside
the body, so the read is in bounds even though its value means nothing. Only the hot layout (`More` at offset 128)
reads past a body. The hand code avoids `More` of a body either way. The compiler cannot see layout facts like these
in general. So a compiler pass may hint only the successor that the taken path has
already loaded, which buys no lead. The source-level `__builtin_prefetch` is the right tool. GCC-KNC lowers it to
`vprefetch0 (reg)` at locality 3 (checked on a 3-line probe).

**Is there a GCC pass?** No. `tree-ssa-loop-prefetch.cc` gathers only references whose address is an affine
induction variable (`gather_memory_references_ref` -> `analyze_ref` -> `idx_analyze_ref`, `simple_iv`). A pointer
loaded from the previous node is not an IV, so the walk's references never enter the pass. The `-fdump-tree-aprefetch`
dump for `walk-prefetch.c` shows "Processing loop 2" with no references. The `s10_walk_scalar.c` dump lists only
loop-invariant step-0 references. The "unsupported use in stmt" message in knc-boinc's missed list comes from the
vectorizer (`tree-vect-stmts.cc:544`), not from the prefetch pass. Side note, already known (`knc-costs.md`):
`-march=knc` maps to `PROCESSOR_GENERIC`, so this pass sees generic cache sizes (dump: L2 256 kB; KNC has 512 KB per
core).

**Gain bound from step 1.** The hint can remove at most the miss part of each thread's chain (80k of ~219k cycles,
less after opened cells, where only ~30 cycles of work hide 357). It costs about 3 instructions per visit
(+1.5k per walk, +3%).

| Threads per core | Without hint (pred) | With hint, bound | Gain bound | Evidence |
| --- | --- | --- | --- | --- |
| 4 | 2.75-3.3 s (meas 3.05) | x87 unit floor 2.75 s | <= 1.1x | twin S10-02 0.968 (3%); card window 8 force 12.82 vs 12.71 s (+0.9%, null), in place, no copy |
| 2 | 3.3-3.9 s | max(x87 92k, chain 70k) per core | <= 1.2-1.35x, result ~2.75-3.0 s | not measured; at best equals the 4 t/c baseline |
| 1 | 6.6-9.0 s | chain 139k + issue | <= 1.3-1.5x, result ~4.6-7 s | not measured; still slower than 4 t/c |

Falsifiable: a 4 t/c in-place walk-only run with the hint more than 1.15x faster than without would reject the x87-unit
floor (most likely through the assumed fsqrt cost). For the generic shape, S15-27's card runs already show the
mechanism: one worker on a 16 MiB random chase gains 1.80x from the next-node hint when per-node work is close to the
miss latency (W=48) and 1.03x when there is no work. MilkyWay is neither memory-resident enough (twin: ~180 memory
misses of 1,087 lines per walk) nor short of x87 work.

The lead's 2026-11-17 note asked for an in-place test without the copy. Window 8's `WALK_PREFETCH` build is that test:
in place, no layout copy, null at 240 threads. The 1/2 t/c points cannot change a decision, because the best
predicted case equals the existing 4 t/c baseline. **No card job list is staged.**

**knc-twin.** The ticket's premise is outdated. knc-twin T1-07 (pointer-rich captures mapped at the twin's own
addresses) is done (2026-11-16). knc-boinc already simulated the whole linked `nbGravity` on captured real trees with
status ok (S10-02, S10-07; `unvalidated_scenario_estimate`; 148k core cycles per walk per core cold, 1.45x above the
card's 102k). To rank variants of this region it still needs:
1. a measured x87 `fsqrt` latency and occupancy. `latency.x87_sqrt` is an assumed 70-cycle prior, and it moves T_lb
   between 0.53 and 0.90 of measured.
2. warm, shared-tree cache state across many walks. Cold 4-8-walk samples overstate misses.
3. a validated tree-walk shape. The held-out set has none, and the ring mode is unvalidated.

## Not proven

- The fsqrt cost and whether it occupies the divider are not measured; the 0.90 floor ratio depends on them. S15-04's
  twin result suggests the prior is high. The 0.53 divide-only ratio uses only measured costs.
- Both per-core ratios assume the siblings' non-walk force work loads the x87 unit as hard as the walk does. That is
  not measured.
- The residual of about 1.2-1.9x between the measured per-thread walk time and the per-thread chain model is not
  settled.
- The 1 and 2 threads-per-core predictions are unmeasured.
- The window 8 prefetch result is a force-phase delta (walk about 25% of it). A walk gain above ~10% would have shown
  as 0.3 s, but the run spread was not reported.
