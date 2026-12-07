# Automatic-parallelizer capability audit: GCC-KNC against ICC, Polly, upstream GCC and SUIF

**1 December 2026. First issue 08:17 EST; this revision 08:43 EST, after three independent verifiers
checked the first issue.** Owner question: are we discovering new general auto-parallelization mechanisms
instead of adding the established ones, and is that work low gain? GCC-KNC audited at knc `2e522e3a1b9`
(S16-102 merged; S16-108 not yet merged).

## Executive summary

1. **The concern is right about the kind of work and wrong about the gain.** The three open mechanism
   tickets (S16-108 level scheduling, S16-14 exact ordered fold, S16-110 first-hit search) are all
   techniques from the research literature that none of ICC, Polly, upstream GCC or SUIF ships. They are
   not off the shelf. But two of them hold the measured seconds: S16-108 covers 483 s and S16-14 about
   62 s. All the missing off-the-shelf mechanisms together are about 22-25 s gross at default flags.
2. **Only S16-110 fits "low-gain new general autopar".** At most 7.0 s, two programs, verification code
   only. Park it.
3. **The off-the-shelf gaps are real.** 56 compile probes on today's head confirm nine classic capabilities
   the inherited GCC 16 parallelizer lacks: call effects beyond `const`, array privatization, last-value
   scalars, bounds-aware dependence tests, reductions under an `if`, array (histogram) reductions,
   signed-integer sums, reductions into a memory location, and max-with-index. On this census they are
   small because HPCG, clox, MilkyWay, EP and Bullet hold 92% of the serial seconds.
4. **Where the 529.6 s of refused seconds are.** MilkyWay 168.8 s and clox 161.8 s: no established
   parallelizer reaches either (MilkyWay's hot loop is an uncounted `while (1)` driven by an FP
   recurrence). Bullet 73.7 s: 16 s is classic-shaped but in short loops. EP 69.3 s (about 105 s with
   callees): reachable. The other 21 programs: 56.0 s, of which about 23 s is classic.
5. **EP has two routes.** The off-the-shelf one is category B: ordinary parallel reductions under
   `-ffast-math`-class options. It needs conditional and histogram reductions that GCC lacks, and it gives
   nothing at the census's default flags. The exact one (S16-14, category A) exists because ADR-0022 asks
   for exact results first; it has no production precedent and its design is 920-1,180 lines.
6. **Graphite is not a shortcut.** As a parallelizer it took more loops and was never faster on the card,
   and it gave a wrong NPB-MG result (S15-83). The release compiler is built without isl.

## 1. How this was checked

- **Source.** `gcc/tree-parloops.cc` at knc (6,136 lines; +2,136/-81 against GCC 16.2 base `78d4ac73dd3`),
  `gcc/tree-data-ref.cc` (unchanged from the base), `gcc/passes.def`, `gcc/toplev.cc`, `gcc/params.opt`,
  `libgomp/config/linux/knc/`.
- **Build.** `HAVE_isl 1` only in `.work/_shared/gcc-build-3/gcc/auto-host.h` (`ISL_SLOTS = {'3'}` in
  `tools/gcc_build.py`). The installed `gcc-knc-16.2.0-6` answers `-floop-parallelize-all` with "isl is not
  available". The older `gcc-knc-16.2.0-5` was built with isl (S15-58).
- **Probes.** 56 small C loops compiled to assembly with the slot 3 head compiler
  (`-O3 -march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized`, some with
  `-fdump-tree-parloops2-details`), then with upstream options. Host only, no card time. Appendix A.
  44 are from the first issue (a verifier reran about 30 of them); 12 were added in this revision.
  A probe shows that the compiler takes or refuses a shape. It does not show a speedup.
- **Static count.** The frozen S16-64 `parloops2` dumps of the 13 census programs that have a `-large`
  build directory: 2,282 loop candidates, 376 accepted, 619 without a single exit. This counts loops, not
  seconds, and uses the frozen s16base compiler.
- **Seconds.** All from `docs/research/s16-109-dependence-coverage.md`. Every figure in a "census" column
  is a **gross estimate**: eligibility, fallback and speedup are unmeasured unless a ticket is named.
  Denominators: 1,352.5 s whole census; 529.6 s refused residual after delivered and assigned work.
- **Reference systems.** Facts come from the sources in section 6, fetched today where a URL is given.
  A cell marked † is from general knowledge of that system and was not found in a public source today:
  treat it as unverified. No held-out unit was used or looked up.

## 2. Capability matrix

Columns ICC (classic `-parallel`), Polly, GCC (upstream 16.2: parloops plus Graphite) and SUIF: **Y** has
it, **part** limited, **no** absent. GCC-KNC class is exactly one of:

- **SUPPORTED**: works and fires in our measurements or probes.
- **INEFFECTIVE**: inherited from GCC 16 but disabled, not built, rarely fires, or blocked.
- **REUSABLE**: exists upstream, small work to enable.
- **ADAPT**: exists in a reference system, real work for GCC-KNC or for exactness.
- **MISSING**: not in upstream parloops and not in GCC-KNC.

Category: **A** exact by default (ADR-0022); **B** only under upstream reassociation or fast-math options
(ADR-0023). Seconds are gross census estimates.

### 2.1 Dependence analysis

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Basic tests: ZIV, SIV, GCD, distance vectors | Y | Y | Y | Y [S3] | SUPPORTED | `tree-data-ref.cc` unchanged; 376 of 2,282 candidates accepted; p01, p16, p18, p23 | Already accepted | A |
| 2 | Bounds-aware tests for coupled subscripts: Banerjee inequalities, symbolic range test, Fourier-Motzkin | Y [I6] | Y (isl) | no: `analyze_miv_subscript` proves independence only by GCD on a constant difference, otherwise "unimplemented" | Y [S3] | ADAPT | Probes lu, lufull refused with that message, also under Graphite flags. The message appears in 7 census programs' frozen dumps | LU upper columns 3.9; up to about 7 of Rows | A |
| 3 | Integer-exact tests (Omega, isl) | part (Fourier-Motzkin, not integer-exact [I6]) | Y | part (isl inside Graphite; Omega removed) | Y [S3] | INEFFECTIVE | isl only in slot 3 and the old -5 prefix. S15-83: Graphite as parallelizer took 282 loops against 132, was never faster (spectral-norm 0.90x, heat-3d 0.93x) and NPB-MG was wrong | At most about 6 (row 36) | A |
| 4 | Run-time alias checks with loop versioning | Y "in limited cases" [I1] | Y [P4] | no in parloops (vectorizer only) | part [S5] | SUPPORTED | S15-93 `parloops_overlap_guard`; `tests/t1/knc-parloops-alias-guard.c`; p15 runs behind a 2-pair check | Delivered | A |
| 5 | Index-array property analysis (subscripted subscripts proved at compile time) | no | no | no | no | MISSING | Not in the four references. Cetus has it [E3]. A compile-time alternative to the inspectors in rows 40-42 | Overlaps rows 40-42 (CG and HPCG indirect 5.5) | A |

### 2.2 Privatization and scalars

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 6 | DOALL detection and outlining | Y | Y | Y | Y | SUPPORTED | `gen_parallel_loop`; every accepted region | n/a | A |
| 7 | Scalar privatization | Y | Y | Y | Y | SUPPORTED | `separate_decls_in_region`; p08 | n/a | A |
| 8 | Last-value scalars (lastprivate) | Y † | n/a | no: a live-out must be a reduction or a computable final value | Y † [T5] | MISSING | lv, lv2 refused: "not a part of reduction" | Unmeasured; hides inside the 76 "not a part of reduction" refusals | A |
| 9 | Array privatization | part † | part (experimental static expansion [P7]) | no | Y [S1] | ADAPT | Narrow form only: `parloops_private_rows_p` (S16-72), NPB-MG alone. p09, qd, qe, e2 refused | Scratch 18.1 (15.4 delivered, 2.7 left); gate for EP's batch loop | A |
| 10 | Induction-variable substitution | Y | Y | Y (SCEV) | Y | SUPPORTED | p27 | n/a | A |

### 2.3 Reductions

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 11 | Integer sum and product reductions | Y | no (not run in parallel [P1]) | Y (wrapping types) | Y | SUPPORTED | qb, p24t | n/a | A |
| 12 | Signed-integer sums without `-fwrapv` | Y | no | no (parloops requires wrapping overflow) | Y | INEFFECTIVE | p02 refused, fires with `-fwrapv`. The vectorizer already sums in the unsigned type | Under 2 | A |
| 13 | FP reductions with reassociation | Y by default (fp-model fast [I5]) | no [P1][P2] | Y under `-ffast-math`, `-funsafe-math-optimizations`, or `-fassociative-math -fno-signed-zeros -fno-trapping-math` | Y | SUPPORTED | p03, p28 fire under those options. `-fassociative-math` alone is switched off by GCC with a warning. No card run of this path found; S16-80's hand tree is a different shape | HPCG dot 4.1, MG 0.5, STREAM 0.4 = 4.9; Bullet 1.6 | B |
| 14 | Exact FP: independent fold per output | Y | Y | Y | Y | SUPPORTED | p16, qa; S15-96 NPB-CG 7.03x exact | Rows | A |
| 15 | Exact FP: parallel map, ordered serial fold (distribution with scalar expansion, buffered commit) | part † (distributes; no buffered fold) | part | part (`-ftree-loop-distribution`, cost-driven) | part [S4] | ADAPT | Not in the compiler. Hand prototypes: EP 20.03 s against 100.25 s, 5.00x exact at 60 workers (S16-80; I75 4.95x). S16-14 held | EP map 88.9 of about 105 | A |
| 16 | Reductions under a condition | Y † | no | no in parloops: it runs before if-conversion | Y [S1] | MISSING | p24, qc, c1, c2 refused, also with `-ffast-math`; only the branch-free p24t fires. KNC's second parloops pass sees if-converted loops but takes reduction-free loops only | Masks 0.05 (Bullet 3.2); gate for EP under B | A integer, B FP |
| 17 | Array (histogram) reductions | no † | no | no | Y [S1]; Cetus [E2] | MISSING | p07, qf, p30 refused, also with `-ffast-math`; S16-10 is a draft | IS 1.6, CG and zlib 0.02; gate for EP bins under B | A integer, B FP |
| 18 | Reductions into a memory location (scalar replacement first) | Y † | part | part (store motion, blocked by aliasing) | Y † | INEFFECTIVE | p26 refused, also with `-ffast-math -fipa-pta` | Unmeasured | A integer, B FP |
| 19 | Integer min/max reductions | Y | no | Y | Y | SUPPORTED | p05 | n/a | A |
| 20 | FP min/max without finite-math options | Y | no | no (compare-select becomes `MAX_EXPR` only with `-ffinite-math-only -fno-signed-zeros`) | Y | INEFFECTIVE | p04 refused; fires with those two options or `-ffast-math`, not with the reassociation options | Part of Extrema | A with a first-winner rule |
| 21 | Argmin/argmax (value with index) | unverified | no | no | no | MISSING | p06 refused. Not found for any of the four; an idiom in Polaris [T5] | Extrema 1.0 (Bullet 3.1) | A with a first-winner rule |

### 2.4 Calls

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 22 | Interprocedural mod/ref (call effects) | Y with `-ipo` [I1] | part: calls LLVM marks as not accessing memory; read-only and argument-only calls behind a hidden option; no indirect calls [P6] | part: `ipa-pure-const`, `ipa-modref` and LTO exist; dependence analysis accepts `const` calls only | Y [S1][S2] | INEFFECTIVE | `get_references_in_stmt` sets `clobbers_memory` unless `ECF_CONST`; p10 refused; the census recipe has no `-flto` | Call 0.3 (Bullet 3.4, clox 1.9); gate for EP's batch loop (12.2) | A |
| 23 | User assertions of call effects | Y (`concurrency_safe`, Fortran `PURE`, `DO CONCURRENT` [I1]) | part | part: `const` honoured, `pure` not | n/a | INEFFECTIVE | qi (`pure`) refused; p12 (proved `const`) fires | Same gate as row 22 | A |
| 24 | Function-pointer resolution (constant propagation, inlining, devirtualization, points-to) | Y with `-ipo` † | no | Y (inlining, `ipa-cp`, `-fipa-pta`) | Y [S1] | REUSABLE | e5: a same-file constant target is resolved and the loop parallelizes. e3, e6: an unresolved pointer is refused, also with `-fipa-pta`. Across files it needs `-flto` | MilkyWay only (research-class, section 4) | A |
| 25 | Interprocedural array-section analysis | part † | no | no (`ipa-modref` keeps access ranges per parameter; loop dependence does not use them) | Y [S1] | ADAPT | No region summaries in `tree-data-ref.cc` | Same gate as row 22 | A |
| 26 | Outlining a loop that contains calls | Y | part | Y | Y | SUPPORTED | p12, qj | Limited by row 22 | A |
| 27 | Math calls treated as effect-free | Y | part | only with `-fno-math-errno` | n/a | INEFFECTIVE | p11 `log` refused, fires with `-fno-math-errno` (Fortran's default) | Small: MilkyWay uses its own math library | A under the upstream option |

### 2.5 Loop transformations

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 28 | Loop distribution to isolate a parallel part | Y | Y | part (partitions, then fuses by cost) | part | INEFFECTIVE | p25 refused; KNC's only change to `tree-loop-distribution.cc` is the memcpy/memset parameter | ATAX 0.5; mechanism behind row 15 | A |
| 29 | Loop fusion | Y | Y | Graphite only | Y [S4] | INEFFECTIVE | No GIMPLE fusion pass | None measured | A |
| 30 | Interchange to expose an outer parallel loop | Y | Y | part (cache-driven pass; Graphite) | Y [S4] | INEFFECTIVE | p19, p19b refused: unroll-and-jam runs, no parallel loop; outer loop only with Graphite flags | GEMM 0.8 | A |
| 31 | Index-set (loop) splitting to enable parallelization | Y † | Y | part (`-fsplit-loops` runs, not aimed at parloops) | Y † | INEFFECTIVE | lufull: "loop split" reported, still refused | None measured | A |
| 32 | Unswitching invariant conditions before parallelization | Y | n/a | Y | Y | SUPPORTED | us: unswitched, then all three versions parallelized | MilkyWay Case 0.5, blocked by row 22 | A |
| 33 | Loop collapse of nested parallel loops | unverified | no | no | no | MISSING | col: a 3-iteration outer loop is skipped and the inner loop forked 3 times | Bullet three-axis Rows 5.1 | A |
| 34 | Skewing, affine wavefront (DOACROSS) | no | Y | no (Graphite schedules, emits no parallel loop here) | Y [S4] | MISSING | p17: "loop nest optimized", no parallel loop | Factor 4.1 | A |
| 35 | Tiling | Y (locality) | Y | Graphite only | Y | INEFFECTIVE | Graphite not in the release; `gimple-loop-colwalk.cc` is a narrow single-thread tile | None for parallelism | A |
| 36 | Polyhedral scheduling (Pluto style) | no | Y [P3] | part, experimental [G1] | part (affine partitioning) | INEFFECTIVE | S15-15: as a nest optimizer 3.9-11.6x slower on one thread. S15-83: as a parallelizer never faster, MG wrong. S15-59 parked | At most about 6 (Factor 4.1, stencil 1.1, GEMM 0.8) | A |
| 37 | Outer-loop selection | Y | Y (outermost only [P1]) | Y | Y | SUPPORTED | p16, p23; S16-102 prices the choice | n/a | A |
| 38 | Nested parallelism handled | no by default | no | no | no | SUPPORTED | S16-12 serial version inside an active team; `tests/t1/knc-autopar-nesting.c` | n/a | A |
| 39 | Conditional stores in a DOALL body | Y | Y | Y | Y | SUPPORTED | p14 | n/a | A |

### 2.6 Irregular and run-time mechanisms (research-class: none of the four references has rows 40-48)

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 40 | Inspector-executor for indirect reads | no | no | no | no | SUPPORTED | S16-73/S16-101 `parloops_indirect_row_guard`; kernel 39.5x with guard, HPCG wall 1.433x (S16-109) | SpMV 210.6, delivered | A |
| 41 | Inspector-executor level scheduling for sparse sweeps | no | no | no | no | SUPPORTED | Runtime merged (S16-107 `GOMP_knc_sweep`). Compiler half S16-108 is in review after one changes round and is not in the audited head; its pre-merge build measured SYMGS 479.9 to 61.4 s, HPCG only | Levels 483.2, assigned | A |
| 42 | Inspector for indirect writes (conflict check, ordered commit) | no | no | no | no | MISSING | p21 refused; S15-111 not started | Indirect 26.7 (Bullet 21.2, CG and HPCG 5.5) | A |
| 43 | Speculative parallelization (LRPD) | no | no | no | no | MISSING | No runtime [T3] | Dispatch 118.3, State 17.9: no independent stream found | A only with rollback |
| 44 | Pipeline parallelism (DSWP), including uncounted loops | no | no | no | no | MISSING | Row 15 is its counted two-stage case [T2]. MilkyWay's quadrature needs the uncounted form | MilkyWay up to 150 (setup) | A |
| 45 | Early-exit and search loops | no (count known at entry, no jumps out [I1]) | no | no (`single_dom_exit`) | no | MISSING | p13, qg refused; 619 of 2,282 candidates lack a single exit | 7.0 eligible of Search 25.7 | A with proved safe over-read |
| 46 | Scan and prefix recognition | no | no | no | no | MISSING | p20 refused | 0.03 as a plain prefix | A integer |
| 47 | Parallel counting-sort scatter (per-block counts, ordered prefix, stable local scatter) | no | no | no | no | MISSING | No pass. IS `rank` cursor loop | IS 4.1 | A integer |
| 48 | Generalized recurrences (LCG jump-ahead, CRC) | no | no | no | no | MISSING | S15-109 not started | RNG 16.9 (EP 10.4, IS 5.6, MG 0.9) | A with an exact integer proof |

### 2.7 Decisions, run-time system and KNC exactness

| # | Mechanism | ICC | Polly | GCC | SUIF | GCC-KNC | Evidence | Census s | Cat. |
|---|---|---|---|---|---|---|---|---|---|
| 49 | Profitability model, thresholds, run-time serial fallback on a work estimate | Y (`-par-threshold`, `-par-runtime-control` [I1]) | part | part (`parloops-min-per-thread`) | part | SUPPORTED | S16-102 selector (serial and 1-4 threads per core), S15-88; S16-68 in progress | Milestone B | A |
| 50 | Run-time scheduling (static, dynamic, guided, chunk) | Y (`-par-schedule` [I1]) | Y [P5] | Y (params) | part | SUPPORTED | `parloops-schedule`, `parloops-chunk-size`; `knc/guided.h` | n/a | A |
| 51 | Thread count and affinity selection | Y (`-qopt-threads-per-core` on KNC [I4]) | part | part (run-time count) | no | SUPPORTED | S15-88, S16-102, S16-104; S16-103 in review | Milestone B | A |
| 52 | Profile-guided decisions | unverified | no | part (iteration estimates) | no | INEFFECTIVE | PGO works on KNC (S11-17) but no autopar run uses a profile | Unmeasured | A |
| 53 | Parallelizing after vectorization, chunks in whole vector iterations | no | no | no | no | SUPPORTED | KNC's second parloops pass (`passes.def:326`, S16-95): results do not depend on the worker count. It takes reduction-free loops only and refuses vector recurrences | Delivered | A |
| 54 | x87 excess precision kept across the outlined split | n/a | n/a | no | n/a | SUPPORTED | `parloops_excess_precision_ok`, `parloops_carry_excess` (S15-96, S16-72). KNC-specific; it is why exact transforms cost more here than in the textbook | Delivered | A |
| 55 | Idiom: memset/memcpy | Y | n/a (LLVM's own pass) | Y | no | SUPPORTED | Loop distribution; `--param=ldist-keep-vector-loops` | n/a | A |
| 56 | Idiom: matrix multiply to a tuned kernel | Y on host targets; not available for KNC [I7] | Y (generates a blocked kernel [P8]) | no | no | MISSING | No pass | GEMM 0.8 | B if it regroups |
| 57 | Reports to the user (what ran, why not) | Y (`-guide-par`, reports [I1]) | part | Y (`-fopt-info`) | part | SUPPORTED | S16-76, S16-77, S16-90 | n/a | n/a |

**Reading the matrix.** 57 mechanisms: 23 SUPPORTED, 14 INEFFECTIVE, 1 REUSABLE, 4 ADAPT, 15 MISSING.

- **Already ahead of the references:** rows 4, 38, 40, 41, 49-51, 53, 54. Upstream parloops has no
  run-time alias check, no inspector and only an iteration-count threshold. Rows 40 and 41 hold 694
  census seconds (210.6 delivered, 483.2 assigned).
- **Classic gaps, where at least one reference has it:** rows 2, 8, 9, 12, 16, 17, 18, 20, 22, 23, 25, 28,
  30, 34. These are the off-the-shelf items the owner is asking about. Row 21 is a classic idiom but
  unverified in all four. The polyhedral rows (3, 29, 35, 36) are inherited and measured no-gos.
- **Missing, and no reference has it either:** rows 5, 33, 42-48. Work here is research, not catch-up.

## 3. Are the open tickets new, or established under another name?

One standard for all three: is the technique published, and does any of the four references ship it?

| Ticket | Published as | In ICC, Polly, GCC or SUIF? | Gross seconds, reach | Verdict |
|---|---|---|---|---|
| S16-107/108 level scheduling | Inspector-executor; level-scheduled triangular sweeps [T4] | No | 483.2 s (35.7% of the census), HPCG only | Research-class, high gain. Finish |
| S16-14 parallel map with exact ordered commit | Loop distribution with scalar expansion [T1]; two-stage PS-DSWP [T2] | Distribution yes. The buffered exact fold: no | EP map 88.9 s; 62 s at 70%. EP only (MilkyWay does not qualify, section 4) | Research-class, second-largest gain. It exists because ADR-0022 puts exact results first. The off-the-shelf route to EP is category B (rows 13, 16, 17) |
| S16-110 first-hit search | Parallel search with a min-index reduction; loops with exits [T3] | No | 7.0 s, two programs, verification code | Research-class, low gain. Park |
| S16-73/101 indirect row guard (done) | Run-time dependence test with an inspector | No | 210.6 s, HPCG | Research-class, delivered |
| S16-72 row scratch (done) | Array privatization [T5] | SUIF | 15.4 s, NPB-MG only | Off the shelf, built in its narrowest form |
| S15-93 overlap guard (done) | Loop versioning on alias checks | ICC, Polly | S15-83's largest refusal class | Off the shelf, delivered |
| S15-88, S16-102, S16-68 | Profitability threshold, run-time control | ICC | Milestone B | Off the shelf, extended |

**Answer.** Nothing is invented from nothing, but the Sprint 17 mechanism tickets are research-class, and
the classic general versions (rows 2, 8, 9, 16, 17, 22) are absent. That ordering follows the census
seconds. It would be wrong only if the census is the wrong yardstick (see "Limits").

## 4. What the census says about each route

Refused residual after delivered and assigned work: **529.6 s** (S16-109, flat seconds, one denominator).

| Where | Flat s | Share | What it needs | Off the shelf? |
|---|---:|---:|---|---|
| MilkyWay-Nbody (setup) | 168.8 | 31.9% | `gauss_quad` is a `while (1)` loop: FP recurrence for the panel, step change and exit, calls through a function pointer, warnings and errno. Needs an uncounted-loop pipeline with buffered effects (row 44) plus rows 22 and 24 | **No.** All four references refuse it. A hand version ran 7.94 s against 174.08 s (S16-80), so the gain is real but the mechanism is research |
| clox | 161.8 | 30.5% | One interpreter instruction stream, hash probing, GC | **No** |
| Bullet | 73.7 | 13.9% | 16.3 s is classic-shaped (rows 13, 16, 20-22, Rows 5.1); 21.2 s indirect writes; the rest solver state | Partly. The classic part is in short loops: S15-83 measured Bullet's already-parallelized loops (17% of its time) gaining nothing |
| NPB-EP (kernel) | 69.3 (about 105 with libm callees outside the classified seconds) | 13.1% | Exact: row 15, then rows 9 and 22 for whole batches. Category B: rows 16 and 17 for the pair loop, plus rows 9 and 22 for the batch loop | The category B route is off the shelf in kind. No source shows a production compiler doing EP well: Cetus reaches 1.4x on 4 cores against 3.9x by hand [E2] |
| Other 21 programs | 56.0 | 10.6% | See the split below | About 23 s yes |

**The other 21 programs, 56.0 s** (my arithmetic from S16-109's per-application table, accepted children
removed):

- **About 23 s classic:** Rows 6.9 (LU upper columns 3.9 by row 2; GEMM, ATAX, HPCG and MG rows unresolved),
  FP sums 4.9 (category B), wavefront 4.1 (row 34; Polly and SUIF only), scratch 2.7, histogram bins 1.6,
  two-grid stencils 1.1, extrema 1.0, calls 0.3, masks 0.05.
- **About 23 s research-class:** first-hit search 7.0, RNG recurrences 6.5, IS stable scatter 4.1, indirect
  writes 5.5.
- **About 10 s with no mechanism:** carried state, time-step iteration, dispatch, unattributed leaf code.

Three consequences:

- **There is no hidden pool of off-the-shelf seconds on this census.** Outside EP, the classic gaps are
  about 23 s in 21 programs (1.7% of the 1,352 s census) plus 16 s of short Bullet loops.
- **EP is refused even under `-ffast-math`.** Probes e1 and e2, and the frozen EP dump: the 65,536-pair loop
  fails on control flow and "not a part of reduction", and it also updates FP bins under the same `if`.
  The batch loop fails on a scalar dependency. So the category B route needs rows 16 and 17 together for
  the pair loop, and rows 9 and 22 for the batch loop. S16-80's 9.04x is a hand-built fixed tree over
  staged slabs; it shows the possible gain, not what parloops would emit.
- **S16-14 alone may miss its own gate.** Its design covers 62.2 s at 70% of the map with the generator
  serial, below the 67.6 s share gate (5% of the census). Whole-batch dispatch adds the generator and loop
  control (12.2 s) and needs general array privatization and call effects (rows 9 and 22).

## 5. Recommendations

**Top 5 established mechanisms to add,** ranked by gross census seconds at the census's default flags.
Line counts are S16-109's where they exist, otherwise mine. All seconds are gross scenarios.

| Rank | Mechanism (rows) | In | Est. lines | Gross seconds | Cat. |
|---|---|---|---:|---|---|
| 1 | **Call effects in dependence analysis** (22, 23, 24): use `ipa-modref` and `pure` summaries, not `const` only; add an `-flto` arm to the census recipe | ICC, SUIF | 200-500 | 12.2 s EP generator and loop control, jointly with rank 2 and only with the `-flto` arm; Call 0.3 s (5.7 s with Bullet and clox) | A |
| 2 | **General array privatization with last-value** (8, 9): extend S16-72's proof to any scratch array defined before use and dead after, including globals | SUIF, ICC part | 300-500 | The same 12.2 s EP gate; MG 2.7 s | A |
| 3 | **Bounds-aware dependence test** (2): compare subscript ranges using loop bounds when the GCD test gives up | ICC, SUIF, Polly | 200-400 | LU upper columns 3.9 s; up to about 7 s of Rows; refusal seen in 7 programs | A |
| 4 | **Reductions under a condition, array (histogram) reductions, signed sums** (12, 16, 17) | SUIF; ICC † | 350-700 | Exact integer: IS bins 1.6 s, masks 0.05 s (Bullet 3.2 s). Under fast-math options it opens EP's pair loop: 0 s at default flags | A integer, B FP |
| 5 | **Max/min with index, FP extrema** (20, 21) | Unverified in the four | 150-350 | Extrema 1.0 s (4.1 s with Bullet) | A |

Together: about 22-25 s gross outside Bullet, under 2% of the census. Ranks 1 and 2 belong together and
carry most of it. Ranks 3-5 are within estimation error of each other.

**Open tickets.**

- **S16-108: finish.** 483 s. Report it as an HPCG-only, research-class mechanism.
- **S16-14: go, as the engineer's two tickets, with two changes.** (a) Remove the MilkyWay credit: its loop
  is uncounted and a counted-loop transform cannot fire on it. (b) Build ticket 2's call-effects and
  privatization parts as the general mechanisms of ranks 1 and 2, with a firing count on programs other
  than EP. Do not bundle conditional-reduction recognition into ticket 1: the exact commit replays the
  original predicated adds and does not need it. Expect 0.05-0.07 s per line (62 s over 920-1,180 lines),
  with EP credit only after ticket 2.
- **S16-110: park.** At most 7.0 s, two programs, verification only, no reference has it. Its first step,
  the reach scan, is cheap; run only that if a slot is idle.
- **Do not start:** Graphite or polyhedral scheduling (rows 3, 36), affine wavefront (34), an uncounted-loop
  pipeline for MilkyWay (44), speculation (43), scan and stable scatter (46, 47), RNG jump-ahead (48),
  matmul idiom (56), loop collapse (33).

**Decision for the owner.** Whether EP under category B is wanted. It is the off-the-shelf route (rank 4
plus ranks 1 and 2), it needs no new runtime, and it helps only users who pass `-ffast-math`-class options.
It does not count toward exact-by-default acceleration.

**One cheap measurement first.** Before ranks 3-5 become tickets, count the loops each would newly accept
across the census, M4, par60 and generality sets (compile only, host only). The static count gives 102
candidates refused on control flow plus a scalar or reduction failure, but 84 are Bullet; the other 18 are
in six programs, and some are last-value scalars, not reductions.

**Limits.** Probes prove acceptance or refusal of a shape at the head, not speed. The census is 25
programs with HPCG at 52.6% of the seconds, so it under-weights classic dense loops; a different workload
mix would rank the classic mechanisms higher. Cells marked † or "unverified" have no public source. The
static count covers 13 of 25 programs. Line estimates are screening figures, not budgets.

## S16-128 addendum — SIMD, memory access and cooperating analyses

This Wave 0 analysis extends the [ICC/KNC inventory](icc-knc-inventory.md) and [Xeon Phi survey](phi-literature-survey.md). It uses the later S17B Wave 0 placement for host analysis. The Milestone C, frozen-capture and implementation gates still apply to downstream work. The counts below feed S16-175's reach scan, then S16-153 and S16-182's rankings. S16-39/S16-97 supply the scalar-residue and caller-time evidence.

### New publications

Status describes GCC-KNC coverage as of 2026-12-01. Published figures belong to their cited platform and baseline. A/B/C are [ADR-0022](../adr/0022-numerical-transformation-categories.md) contracts. Where a paper's abstract leaves equivalence open, the category describes only the specifically named transformation. Coverage without application profiles is unknown. Cost is estimated for the proposed experiment: small is one host diagnostic or profile join, medium adds manual source validation or a controlled candidate comparison. Rows marked reference only have no scheduled experiment cost.

| Pattern, publication, platform and original comparison | Reusable GCC code, related tickets and status | Legality | KNC lowering | Time coverage and strata fit | Smallest decisive experiment, cost and placement | Numerical contract | Whole-application criterion |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Aleen et al.**, [IJPP 46, p. 471 abstract](https://link.springer.com/article/10.1007/s10766-016-0485-7). Automatic ICC grouping of vector memory operations in kernels and benchmarks. Reported maximum gain over the paper's baselines is 25% on KNC and 430% on KNL, with Haswell reported separately. | **Partial.** GCC data-reference grouping and `vec_perm_const` handle affine groups (S5-06 done). Shared-index field grouping is absent. S15-13 rejected wider affine groups and excluded indexed candidates. S16-167 is a draft cost experiment for individual gathers and scatters. | Same record index, known field offsets, safe load footprint, preserved alias and volatile behavior. Scatter also needs proof about overlapping destinations and store order. | Retain existing IMCI gathers and constant permutes as available primitives. Price complete retries and permutations. | Five groups in three builds (N and S, two x64-written programs). Time unknown. | Ranked item 2, medium, S16-39/S20 20-C. The owner decides the patent question before implementation. | A for memory-only regrouping that preserves observable behavior. Exactness of a specific candidate needs proof. | Same unchanged input and exact output, with the grouped path executed and enough per-application time to clear the capture gate. |
| **Ma et al.**, [HPCC 2015, p. 1615 abstract](https://doi.org/10.1109/HPCC-CSS-ICESS.2015.182), R15. Hand intrinsics on production-model KNC 7120P (Table I, p. 1619, reported by the authors). The paper reports 25–40% over ICC automatic vectorization on miniMD Lennard-Jones force and neighbor-list kernels. | **Partial.** S5-06 permutes and existing gather optabs. S15-13's negative result is for affine stride groups. Typed widening belongs to S20B. | Separate selecting a lane layout from changing object padding or repeating arithmetic. Require valid access to every byte and the original update order. | Count safe loads, full-width and lane-local rearrangements, scalar remainder and spills. | Same five sites as Aleen. N and S evidence, no times. X11 and C12 are layout probes with separate classifications below. | Same medium experiment as rank 2. Use as a KNC reference for S20B's widened-loop refusal criteria. | A for pure rearrangement. Extra or reordered FP work needs its own exception/order proof or B opt-in. The abstract supplies no serial-equivalence guarantee. | End-to-end exactness and gain on unchanged programs compared with their existing GCC-KNC paths. |
| **Huo, Ren and Agrawal**, [ICS 2014, p. 283 abstract](https://www.cs.wm.edu/~bren/files/papers/ICS14.pdf#page=1). KNC-era special API with runtime reorganization, masking and worker scheduling. Six applications compared with ICC SIMD and, separately, OpenMP threading. | **Partial.** GCC if-conversion and KNC masked operations cover some independent branches. S16-60 draft. | Dependence and side-effect proof must survive layout, control-flow and worker changes. | Existing predication applies to independent lanes. The API's reorganization has no GCC-KNC lowering. | Possible B/C and irregular S. Timed reach unknown. | Small source-and-fate join for the masked subset in S16-39. API is reference only. | A only for order-preserving semantics. FP reassociation is B and algorithm-changing reorganization is C. | Exact unchanged-source gain for any masked subset that passes S16-39. |
| **Krzikalla, Wende and Höhnerbach**, [ISC Workshops 2016, p. 354 abstract](https://doi.org/10.1007/978-3-319-46079-6_25). Hand dynamic lane refill on Mandelbrot versus static assignment. KNC and KNL both evaluated. The abstract gives no KNC-only speedup. | **Absent.** S16-60's masked control-flow work and S16-51's memory compaction are drafts. | Independent and safely reorderable work items, preserving final destination and effects. | KNC lane refill needs measured data-movement cost. The KNL register-compress result supplies no KNC timing. | B/C, possible S. No measured lane-idle share. | Small S16-39 join to find two regions with substantial idle-lane time before reopening. S20 research. | A for independent outputs with the original per-item arithmetic and ordering of observable effects. | Exact results and net application gain including refill and tail overhead. |
| **Höhnerbach, Ismail and Bientinesi**, [SC16, p. 69 abstract](https://arxiv.org/abs/1607.02904). Hand SIMD Tersoff in LAMMPS across CPU and Phi platforms, including KNC and KNL. The abstract's cluster result compares against pure MPI, without a KNC-only figure. | **Partial.** Existing field gathers and S16-60 draft are related building blocks. | A compiler mapping needs force-update dependence and FP order proofs. A precision change is outside the normal contract. | No automatic Tersoff lowering. | Irregular S/hand-tuned H. No measured unchanged-source reach. | Reference only. If S16-39 exposes comparable unchanged-source loops, screen their independent lane work separately. | A only for a proof of preserved arithmetic. Reordered folds are B. Reduced precision is outside scope. | Compare an authorized same-precision unchanged-source arm and include full force and trajectory checks. |
| **Hadade et al.**, [CPC 235, p. 305 abstract](https://ora.ox.ac.uk/objects/uuid%3Ad1e49aa3-e60e-484e-9efe-c1c197826c03). Hand-tuned unstructured CFD, including renumbering, coloring, layout and prefetch. KNC and KNL are reported separately. The lead review traces 8.6× on KNC to the paper's CFD baseline. | **Partial.** S8-03 and S16-49 delivered prefetch forms. Generic data renumbering is outside the compiler path. | Reordering is observable in FP sums and in solver iteration. Prefetch alone needs no change to arithmetic or memory safety. | Existing guarded prefetch covers a subset. Layout and graph changes are source changes. | S. The review found no matching population B or S19 workload. | Reference only for the hand-tuned comparison arm. Inspect hot unchanged-source prefetch sites under rank 5. | A for safe prefetch, B for FP regrouping, C for a changed iterative method. | Whole solver to the same numerical objective, with any authorized B/C arms measured separately. |
| **Springer, Sankaran and Bientinesi**, [ARRAY 2016 abstract](https://arxiv.org/abs/1607.01249). Explicit tensor-transposition generator. Up to 32× on KNC over ICC-generated code from the paper's input loops. Also evaluated on Haswell, AMD and GPUs. | **Absent** as a general GCC generator. S17-06 through S17-10 are scoped to LLM packing and reuse. | Preserve the permutation and handle overlap. Scaled or accumulated variants additionally need their FP semantics checked. | A generated kernel chooses its layout and tiling explicitly. No generic automatic substitution is proposed. | No mapped hot stratum or escape class. | Reference only for generator comparisons. | A for a pure transpose. Untested arithmetic variants make no exactness claim here. | Same tensor result, including packing, data movement and reuse in end-to-end time. |
| **Polychroniou, Raghavan and Ross**, [SIGMOD 2015, p. 1493 abstract](https://doi.org/10.1145/2723372.2747645). Hand-coded database operators on x86 and KNC 7120P (lead review). The abstract's order-of-magnitude headline spans operators and platforms. | **Absent** for stable compress/expand (S16-51 draft), **rejected** for the measured S15-12 SIMD histogram route. | Stable order, bounded destination, alias and overlap proof, single matching conditional index update, preserved side effects. | See the upstream filter row below for the memory-form KNC candidate. | B and S source examples below. No measured operator or application share. | Rank 4, medium, S16-175 and conditional S20 20-C. | A for stable exact selection with preserved output and effects. Application-specific algorithm changes are separate. | Check the exact stream and final count, then measure the whole caller including the consumer of the compacted data. |
| **Jha et al.**, [PVLDB 2015, p. 642 abstract](https://www.comp.nus.edu.sg/~hebs/pub/XeonPhiHashJoin-VLDB2015.pdf#page=1). Hand-tuned main-memory hash joins on KNC vs CPU and alternate join configurations. | **Rejected** as an automatic join rewrite in the lead review. S15-12 is a negative result for SIMD histogram costs, not a join test. | Preserve output multiplicity and any required order. Generic recognition of the database contract is unavailable. | No automatic hardware-conscious or partitioned join substitution. | Possible B/data processing. No matching corpus join workload in the review. | Reference only. | A for exact operator results with the specified order contract. No default algorithm substitution. | Full join time including build, probing, partitioning and materializing identical output. |
| **Paredes Lopez, Riley and Luján**, [TPDS 31(1), p. 111 abstract](https://research.manchester.ac.uk/en/publications/exploiting-parallelism-and-vectorisation-in-breadth-first-search-/), online 2019, issue 2020. KNC Graph500 bespoke framework. Journal extension of the line already surveyed in §21. | **Partial** building blocks from existing masked gather and S16-60 draft. Manual BFS, no generic automatic recognition. | Preserve visited-state effects, parent validity and any observable traversal order. | Existing masks and gathers are relevant. Traversal switching stays in the application. | Irregular B/C, no measured staged BFS share. | Reference only. Keep one BFS family in the reach ledger, linking the survey and journal reference. | A only when the application contract permits the same outcomes and side effects. | Full traversal with validated parents, depth and tie rules on the original workload. |
| **Elafrou, Goumas and Koziris**, [ICPP 2017 abstract](https://arxiv.org/abs/1711.05487). Runtime library uses CSR matrix inspection to choose an optimization, evaluated against MKL CSR and inspector-executor CSR. Mixed platforms including two Phi generations in the lead review. No KNC-only average established by the abstract. | **Partial.** S16-73/S16-101 merged for unchanged HPCG rows and S15-96 for NPB-CG. Matrix-dependent library dispatch is separate. | Representation or sum-order changes require separate authorization. Charge the inspector and its reuse checks. | Existing guarded SpMV and bounded prefetch can serve unchanged CSR. | S. Lead review records about 5.3 s of HPCG's 92.4 s run in SpMV. Other strata unknown. | Small post-S20 attribution join, S21 D reference only unless it identifies material remaining SpMV time. | A for unchanged ordered rows, B for regrouped sums, C where an iterative method changes. | Whole solve at the same stopping objective with inspector, format conversion and reuse charged. |
| **Rodchenko et al.**, [Euro-Par 2015, p. 588 abstract](https://research.manchester.ac.uk/en/publications/effective-barrier-synchronization-on-intel-xeon-phi-coprocessor/). Hand runtime barrier alternatives on a KNC coprocessor, compared across synchronization strategies. | **Partial.** libgomp barriers are present and S16-67 measures their costs. S15-23 studies region merging. | Preserve the same memory-order and rendezvous guarantees, including oversubscription and fallback. | Runtime comparison, no vector lowering. | Cross-stratum in principle. Barrier time in the new corpus is unknown. | Small existing-profile join for barrier and fork time. Runtime reference only until application evidence warrants it. | A if synchronization semantics are unchanged. | Faster whole application including small teams and mixed region lengths, with unchanged output. |
| **Dolbeau**, R22, [2014 abstract](https://www.dolbeau.name/dolbeau/publications/barrierphi.pdf). Hand barrier address selection on production-model KNC 7120P (p. 2, reported by the author). The reported 15% reduction is for the best barrier's latency under the paper's placement control. | **Absent** as an address-selection policy. S16-67 has the relevant runtime measurements. | A deployable runtime must preserve barrier semantics across ordinary allocations. | Runtime reference. | No measured application exposure across strata. | Same small profile join as Rodchenko. Reference only. | A for physical placement with unchanged semantics. | Whole-program gain under ordinary placement, including the cost of finding and maintaining it. |
| **Keliris and Maniatakos**, [DTIS 2014, p. 1 abstract](https://doi.org/10.1109/DTIS.2014.6850661). Hand large-integer multiplication with preliminary KNC results and KNL emulation. The library comparison for 1024- and 2048-bit operands belongs to the emulation. | **Partial.** S16-127's portability tier is delivered. S16-50 narrow-integer vectorization is draft. | Preserve unsigned carry, widening, wrap and lane result semantics. | Existing KNC integer lowering and a scalar compatibility path. | Possible H/B and x64, live hot coverage unknown. | Small S16-117 intrinsic-family census and S16-153 refusal join. Compatibility reference. | A for bit-identical integer operations. | Match the x64 golden result under ADR-0025. Claim performance only from unchanged-source application timing. |
| **Cebrián et al.**, [CAMWA 74(10), p. 2557 abstract](https://www.sciencedirect.com/science/article/pii/S0898122117304613). Hand modernization of 3-D stencils. Maximum 15× on KNC relative to the paper's baseline, with KNL reported separately. | **Partial.** S8-03 prefetch delivered. S15-56 shifted-stream realignment is in the research pool. | Tiling or rearrangement needs dependence, boundary and FP-order proofs. | Use existing contiguous vectors and permutations where legal. | Scientific stencil fit. N heat probe is a pattern match with no linked timing. | Reference only for the rewrite. Small S16-39 shifted-stream join before study of S15-56. | A if order and boundaries are preserved, B if FP is regrouped. | Compare full stencil steps and boundaries with identical data and numerical work. |
| **Hadade and di Mare**, [CPC 205, p. 32 abstract](https://www.sciencedirect.com/science/article/pii/S0010465516300959). Layout and SIMD tuning of multiblock CFD on KNC, Sandy Bridge and Haswell. Compares original kernels with tuned and directive-assisted versions. | **Partial.** GCC grouping and permutations exist. Whole-program layout conversion is outside scope. | Preserve field layout at interfaces and each flux's order. Prove any added reads are legal. | Existing IMCI vector paths apply to legal contiguous groups. | S only in the evidence. No time attributed to a matching corpus class. | Reference only for the hand-tuned comparison arm. | A for transparent layout with exact arithmetic, B if computation is regrouped. | Measure complete CFD steps including layout adaptation and identical output or an authorized separate contract. |
| **Al Farhan, Kaushik and Keyes**, [Parallel Computing 2016 abstract](https://www.sciencedirect.com/science/article/pii/S0167819116300564). Hand CFD flux tuning. The KNC result is approximately at optimized Sandy Bridge execution time for that scope. | **Partial.** Existing SIMD and prefetch are building blocks. No general layout or flux rewrite. | Preserve indirect update dependences and per-destination FP order. | Existing gather/scatter for eligible addresses. | S only in the evidence. Time coverage unknown. | Reference only for the hand-tuned comparison arm. | A for exact unchanged operations, B for reordered folds, C for a solver change. | Full unchanged-science application timing with matched residual, precision and output policy. |
| **Mendis et al.**, [Revec, CC 2019 abstract](https://arxiv.org/abs/1902.02816). Automatic LLVM IR widening of hand-intrinsic SSE implementations to AVX2 or AVX-512 on x86 hosts. Integer unpacking and x265 kernels are compared against the SSE versions. No Phi result. | **Partial.** S16-127 delivered the SIMDe scalar tier. GCC SLP, loop vectorization, data-reference and permutation code are reusable. Revec is a precedent, with no direct LLVM code transplant. | Prove per-128-bit-lane semantics, narrow memory footprints, tails, saturation, scalar upper lanes and FP exception/order behavior. | S20B first needs typed 128-bit IMCI vectors. Compare direct packing with the existing lane-split plan and retain the narrow fallback. | x64 H/C/B and N candidates. S16-127 probe reach describes scalar-mode recompilation. Typed widening time unknown. | Rank 3, medium after S20B story 1, from S16-117's intrinsic census and the S17B x86 comparison arm. | A only under exact narrow-to-wide semantics, including FMA policy. | Exact x64 golden output and cheaper execution of the widened region, then a whole application gain over the typed narrow baseline. |

Tian, Krishnaiyer, Mehta and Park already have entries in the inventory or survey. The distinction between Park's sweep-pair scheduling (S16-107/108 done) and fusion with SpMV (unimplemented) remains relevant to S16-175 R7. Neither the measured S15-54 alignment-peel rejection nor the S15-55 small-matrix census reopens here.

### Upstream capability rows

| Pattern | Reusable GCC code and status | Legality | KNC lowering | Time coverage | Smallest decisive experiment | Numerical contract | Whole-application criterion |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SUIF-style cooperating effects, symbolic bounds, privatization and reductions. The [TOPLAS 2005 paper, p. 662 abstract](https://doi.org/10.1145/1075382.1075385) is already source S1 above. Its automatic Fortran analysis is platform-general. | **Partial.** `ipa-modref`, scalar evolution, data-reference analysis, parloops and libgomp. S16-111 held at zero solo reach on the old corpus, S16-113 and S16-123 pending, exact integer parts of S16-112 merged. S16-118 is merged for explicit stores. S16-98 is the draft extension to interprocedural array sections and combined region facts. | Compose facts for the entire outer iteration, including may-access effects. Any unproven necessary fact needs a sound runtime guard and serial fallback, or refusal. S16-118 alone does not cover summary references. | Existing outlining and runtime dispatch. Organized around the same region proof across all consumers. | N, C, G and B probe blockers overlap. Combined real reach and caller-attributed seconds are unknown. | Rank 1. Record the full set of blockers on each refused region. Compare the combined candidate with single-analysis arms at the same source sites. | A by default. Keep B trees behind the existing option contract, separate from serial-equivalent or correctly rounded sums. | Credit enabling analyses through newly executed combined dispatches on the breadth/share gate, exact outputs and same-session whole-program timing. |
| Conditional destination increment for stable filter, with separate expand-load precedent. [GCC v7 posting](https://www.mail-archive.com/gcc-patches%40gcc.gnu.org/msg425311.html), 2026-11-12, is under review in the lead record. [LLVM PR 214491](https://github.com/llvm/llvm-project/pull/214491) merged automatic compress-store and expand-load in November 2026. | **Absent.** Reuse compatible upstream predicated-PHI and vectorizer plumbing when approved. Use GCC data-reference/dependence checks, mask counting and epilogue machinery. S16-51 is draft. LLVM is independent evidence. | Equal store and increment predicates, no pre-increment/final-index ambiguity, capacity and safe aliasing, stable lane order, correct tail and empty-mask behavior. Keep expand-load page safety separate. | Study IMCI memory-form `vpackstore` / `vloadunpack`, including split-line and empty-mask behavior. R27 §4.5.2/4.5.4 p. 62 and pp. 349–372, 405–428, reported via the lead review, early architectural specification. GCC v7's register-compress and AVX-512 lowering are x86 precedent. Masked KNC cost is unknown. | B5 fallback and replacement S9 candidates below. Caller seconds and legal SIMD fraction unknown. | Rank 4. Track upstream review and use the S16-175/R6 and S16-39 source/time join. Masked-memory cost is a later S16-51 gate. | A for stable exact filter or expand, including element ordering, memory safety and the final index. | Match the complete output stream and length across empty, sparse and full masks and tails. Charge the real caller for all stores, epilogue and fallback. |

### Host count on the S16-126 development-corpus builds

Screened the 46 paired successful `-O2 -march=knc` builds from `gcc-knc-16.2.0-5` in both serial and par60 arms, using the retained `build.log` files in `.work/_shared/S16-126/corpus/{serial,parallel}/<ID>/`. Search `KNC candidate accesses: gather N` with `N >= 2`, normalize the arm directory, deduplicate by program and source path/line/column, then inspect source bounds and base/index/field expressions. Count one group per distinct base plus non-affine index at a site, with at least two disjoint adjacent fields of the same record, including flat or column-major records. Scan log is `.work/_shared/S16-128/run-state/logs/s16_128_gather_census-20261201-232153.log`.

| Stratum | Paired builds / corpus | x64-written paired builds | Raw multi-gather sites | Confirmed groups, programs | x64-written programs with a group |
| --- | ---: | ---: | ---: | --- | ---: |
| N naive | 12/13 | 6 | 7 | 1, MOPAC7 | 0 |
| S scientific | 7/10 | 5 | 16 | 4, Phantom and MFEM | 2 |
| H hand-tuned | 8/11 | 8 | 23 | 0 | 0 |
| C abstraction-heavy | 3/8 | 2 | 6 | 0 confirmed | 0 confirmed |
| G generated | 7/8 | 3 | 2 | 0 | 0 |
| B branch-heavy | 9/10 | 5 | 0 | 0 | 0 |
| **Total** | **46/60** | **29/41** | **54** | **5 groups in 3 programs** | **2** |

| Program and loop diagnostic | Shared record | Reported by arm | Observed vectorizer outcome |
| --- | --- | --- | --- |
| N3 MOPAC7 `sympro.f:588:21` | `V`, a stride-three record selected by `IPO(I,N)`, three fields | Both, gather 3 | Vectorized in serial log |
| S3 Phantom `src/main/ptmass_tree.f90:141:63` | Three coordinates of `xyzmh_ptmass` selected by `tree%iptmassnode(i)` | Par60 only, gather 3 | Candidate, no vectorized-loop record at that site |
| S6 MFEM `fem/gridfunc.cpp:4499:24` | Two adjacent `pointmat` coordinates indexed by the same `RG` element, plus a separate `values` array | Both, gather 3 | Candidate, no vectorized-loop record at that site |
| S6 MFEM `fem/integ/bilininteg_diffusion_pa_simplices.hpp:722:31` | Three adjacent `F1` fields selected by `inverse_map2d` | Both, gather 3 | Vectorized in serial log |
| S6 MFEM `mesh/ncnurbs.cpp:946:44` | Two `ne` fields of `slaveFaces[slaveId]` | Both, gather 2 | Candidate, no vectorized-loop record at that site |

The x64 flag uses the [corpus candidate list](dev-corpus-candidates-2026-12-01.md), including its x64-threading group. MFEM has the stronger explicit x64 SIMD evidence, and Phantom qualifies via its x64-tuned threading/build path. Four LightGBM loops and two generated KPP loops share an index across **separate arrays**. The SoX counter reads two adjacent `file_t` fields through a pointer table, followed by a dereference into a second object. It belongs to a pointer-chasing class, since the selected `file_t` records have no common AoS base and stride. MFEM's CSR row endpoints overlap between successive rows. Liquid-dsp's 23 sites are affine or fixed-stride, and dlib's generic matrix template site lacks sufficient instantiated-base evidence to classify. The existing X11 report's 20 gathers/10 scatters are constant-stride wrapper evidence. C12 is an all-pairs small-value layout probe with a distinct dependence problem. Neither probe enters the five-group count. The lead's actual indexed-AoS probe on `-6` finds separate field gathers under unlimited costing and a scalar path under default costing.

This is a lower-bound screen for group recognition. Nine paired programs have no `KNC candidate accesses` records in either arm, including RAMSES with vectorization disabled in its recipe. The reports also omit loops refused before a candidate record. The 14 unsuccessful pairs, unbuilt targets, and later replacement builds are outside the denominator. Gather counts are neither dynamic instruction counts nor legal scatter candidates. Runtime coverage and outcome under S17B's frozen builds remain unknown. Join by program, source location and build arm before assigning seconds. Keep source recognition, time share and whole-application gain as distinct fields.

**Filter screen.** The lead's 79 textual hits in 16 programs included string appends, loop-invariant copies and disabled SIMD variants. Source inspection confirms a root-level delimiter compaction with a sequential depth counter in the built B5 `simdjson.cpp` fallback (line 79528). It has one write-index stream and loop-carried state. The S16-129 replacement build for S9 minimap2 supplies five further stable compaction loops in `hit.c:273,291,304`, `map.c:41` and `pe.c:40`, counting each loop once across its branches. Two hit loops use a multi-line keep test and skip self-copy. The `free` on drop paths, indirect parent accesses and the moving range cursor constrain or block automatic SIMD in several cases. This confirms a source lower bound of six sites in two x64-written programs across B and S, one in the original paired set. Dynamic share, keep density and usable SIMD coverage still need the existing capture.

### Model

Region and fixed work are the shared-index gather service, scoped to the single-context, 16-lane `gather_scattered.json` fixture in knc-twin 0.4.0. Each lane requests a 32-bit field, with 16 distinct lines. The 64 useful bytes span 1 KiB of line footprint, using `cache_line_bytes` [V], R01 pp. 22–23, architectural geometry. Cache residency is fixed in the scenario. Footprint supplies no application traffic estimate. This is a mechanism check for a production 7120P profile, one core and one context, with normalized fixture instructions (no compiler build or instruction encoding). Application trip count, residency, affinity, `p`, and congestion are unknown. Keep predicted core cycles and characterized TSC ticks distinct.

| Term | Formula or trace input | Evidence | Core cycles per complete gather |
| --- | --- | --- | ---: |
| Core issue and same-context spacing | Optimistic pairing of 33 operations, including 16 gather executions and their retry branches | Twin trace, `core_bundle_rate` and `thread_issue_interval` [V], R01 pp. 19, 23–24 and R17 slides 10–14, architectural descriptions | 17 and 33 |
| Gather unit occupancy | 16 lines × 7 cycles per line | Twin production-profile occupancy; R05 §V.D/Table II p. 4 verifies completion behavior on production-model 5110P, not occupancy on this card | 112 |
| L1 port | 16 line accesses at one per cycle under the modeled L1 port | Twin bound, qualified by the fixed-level scenario | 16 |
| Dependency path | Mask completion and branch chain with first-line and forwarding costs | Twin cold-start critical-path estimate and R05 completion behavior | 180, cold-start estimate |

The tool reported `ok` with no unsupported instructions and a functional check of `ok`. It printed a 180-cycle `conditional_bound` with `dependency_critical_path` binding. That term is a cold-start estimate. The largest remaining resource bound is 112 cycles under the profile assumptions. Simulation reported 180 cycles as an `unvalidated_scenario_estimate`, with dependency stalling (112 context cycles) and spacing (32). It models work overlapping gather occupancy where issue and dependencies allow. It assumes hot I-cache, fixed data access levels, and no encoded layout, prefix or padding constraints. Derived parameters include 11-cycle first-line latency, 2-cycle mask availability, 5-cycle vector-load latency, a one-cycle forward-branch bubble and zero extra loop-back-edge bubble. It assumes a branch cannot issue on U. Calibration is `imported_microbenchmarks_with_compiled_heldout_check`. The compiled validation shapes do not cover these application records. The `s16_128_twin_bounds` and `s16_128_twin_simulate` wrapper logs are under the ticket's `run-state/logs/`. Detailed model output is in `.scratch/twin-bounds/` and `.scratch/twin-simulate/`.

Existing S6-03 production measurement is 183.58 TSC ticks per dependent 16-line gather at one active context (`gather_dependency_endpoints` [R], `knc-characterization.md`). Converting with the machine file's characterization clocks gives about 184.5 core cycles. Used as a nearby calibration reference, this yields about 61% conditional bound utilization, 98% prediction/reference, 9% issue, 18% spacing, and 9% L1-port term ratios. The dependency estimate is about 98% of the reference. These are model comparisons to an existing dependent-chain experiment, with different fixture scope, and no application utilization claim. Other profiles and application time are unmeasured.

The potential reduction is in repeated line service and mask/retry chains across fields. The candidate must account for index work, safe loads, all rearrangements, register pressure and tails. A field load that widens the access footprint can erase the benefit even when the fields share an index. Candidate bound, prediction and regional speedup require an actual lowering and observed index distribution. Whole-program gain requires `p`. As a sensitivity only, a hypothetical 1.25× regional speedup would need a 24% application share to meet S16-39's `p >= 0.048/(1-1/s)` rule. There is no basis yet to promote the candidate from the host count.

### Ranked experiments and capture handoff

Ranked for investigation by breadth (N counts double), x64-written reach and then recoverable seconds. Where seconds are unavailable the order uses source or probe evidence. The order can change after the S16-149 time join and the S16-182 second census. S16-175 applies its reach gate of three programs beyond the motivating one or at least 5% of seconds in two strata. S16-39 applies its two-important-program stopping rule to escape classes.

1. **Cooperating region analyses (SUIF, enabling).** N/C/G/B probe blockers give the broadest route. On the existing S16-175 ledger, count regions with at least two independent missing facts and compare newly accepted source sites on the agreed S16-111/113/112/123/14 combined candidate against its single-analysis arms as they become available. Keep distinct exact and fast-math arms. Falsifier: no additional correct, executed dispatches beyond the single-analysis arms on three programs and no qualifying caller-time share. S16-98 keeps its existing entry gate.
2. **Shared-index AoS field gathers, with separate constant-stride rearrangement evidence (Aleen/Ma).** Start with the five confirmed loops and retained X11/C12 controls. In S16-39 or S16-175, join each site to actual vectorizer fate and caller time. For a hot site, compare default lowering against a compile-only opportunity arm and count complete retries and safe grouped accesses, classifying cost vs legality. Falsifier: available legal grouping leaves the same line/retry work or no indexed class reaches S16-39's two-program stopping rule. Keep scatter eligibility distinct and send any patent decision through the owner before an implementation ticket.
3. **Typed x64 widening (Revec).** After the typed 128-bit baseline is available, use the smallest hot compile-only sample from S16-117/S17B X and compare direct packing with the lane-split plan, including tails and refusal cases. Falsifier: fewer valid wide bodies than the breadth gate requires, no qualifying time share, or the wide bodies still pay enough gathers, extra permutations or narrowing work to erase the issue saving. S20B owns this comparison.
4. **Stable filter recognition and memory compaction (upstream GCC/LLVM).** Add the confirmed B5/S9 sites and multiline forms to S16-175 R6, classify independent filter vs serial predicate or side-effect barrier, then join to existing serial samples. Falsifier: neither scan finds a legal shape with qualifying breadth/share, or the measured masked-memory cost later defeats the useful work. Retain S16-51/S16-60 and S19 US3a gates. Keep two-pass parallel filtering as its own costed candidate.
5. **Treat user prefetch as a hint (X12, S16-169).** Use S16-117's prefetch locations and compare same-source opt-info with the hint retained and ignored for legality, using the existing time ledger. Include the prefetch-only fork case. Falsifier: the hint changes no genuine hot-loop fate, the fork still exists on the proposed path, or the reach gate fails. This is distinct from designing new prefetch distances.

**S16-39 lead-note text.** Split `data layout` into `indexed AoS gather group` and `constant-stride small struct`. Add the overlapping label `hand-prefetched loop`. Record same-base and same-index evidence, field count and offsets, load versus store/scatter, and vectorizer fate before attaching exclusive caller-attributed seconds in S16-97. Route stable filter candidates to the existing `masked irregular lanes` class and retain `filter/compaction` as a sublabel. Preserve the original stopping rule and a single primary class per sample.

## 6. Sources

Project records: `docs/research/s16-109-dependence-coverage.md`, `docs/research/s15-15-graphite.md`,
`docs/research/s15-83-serial-shape.md`, `docs/research/s16-80.md`, `docs/research/icc-knc-inventory.md`,
ADR-0020, ADR-0022, ADR-0023, ADR-0024, `CURRENT_STATE.md`, tickets S16-14, S16-108, S16-110, S16-68,
S16-103, `.work/S16-14/LEAD-REQUEST-1.md`, the frozen dumps under `.work/_shared/S16-64/build/knc-par60/`.

- **[I1]** Intel, "Automatic Parallelization with Intel Compilers", developer article. Covers: iteration
  count known at entry and no jumps out; `-par-schedule`; `-par-runtime-control`; `-guide-par`; run-time
  alias tests in limited cases; `-ipo` for calls; `concurrency_safe`, `PURE`, `DO CONCURRENT`. It does not
  mention min/max or index reductions, or profile feedback.
  <https://www.intel.com/content/www/us/en/developer/articles/technical/automatic-parallelization-with-intel-compilers.html>
- **[I4]** `docs/research/icc-knc-inventory.md`, threads-per-core entry (R02 p. 58).
- **[I5]** M. Corden, D. Kreitzer, "Consistency of Floating-Point Results using the Intel Compiler", Intel:
  the default fast model may reassociate; the precise model does not.
  <https://intel.com/content/dam/develop/external/us/en/documents/pdf/fp-consistency-121918.pdf>
- **[I6]** Intel C++ Compiler user guide (older release, university mirror), "Data Dependence": GCD and
  extended bounds tests, then a hierarchical solver using Fourier-Motzkin elimination.
  <https://bh0.phas.ubc.ca/C2/intel/docs/c_ug/linux327.htm>
- **[I7]** Intel C++ Compiler 16.0 User and Reference Guide (mirror), `-qopt-matmul`: replaces the nest by a
  library call; listed as not available for the Xeon Phi x100 coprocessor.
  <https://portal.nacad.ufrj.br/online/intel/compiler_c/common/core/GUID-E0B80F13-0BFA-478F-B3CA-3B8E719F85A0.htm>
- **[P1]** Polly source, `polly/lib/CodeGen/IslAst.cpp`, `IslAstInfo::isExecutedInParallel`.
  <https://github.com/llvm/llvm-project/blob/main/polly/lib/CodeGen/IslAst.cpp>
- **[P2]** J. Doerfert, K. Streit, S. Hack, Z. Benaissa, "Polly's Polyhedral Scheduling in the Presence of
  Reductions", IMPACT 2015. <https://arxiv.org/abs/1505.07716>
- **[P3]** T. Grosser, A. Groesslinger, C. Lengauer, "Polly: Performing Polyhedral Optimizations on a
  Low-Level Intermediate Representation", Parallel Processing Letters 22(4), 2012.
- **[P4]** J. Doerfert, T. Grosser, S. Hack, "Optimistic Loop Optimization", CGO 2017.
- **[P5]** Polly documentation, "Using Polly with Clang". <https://polly.llvm.org/docs/UsingPollyWithClang.html>
- **[P6]** Polly source, `polly/lib/Analysis/ScopDetection.cpp`, `ScopDetection::isValidCallInst` and the
  `polly-allow-modref-calls` option. <https://github.com/llvm/llvm-project/blob/main/polly/lib/Analysis/ScopDetection.cpp>
- **[P7]** Polly source, `polly/lib/Transform/MaximalStaticExpansion.cpp` (`polly-mse`).
- **[P8]** R. Gareev, T. Grosser, M. Kruse, "High-Performance Generalized Tensor Operations: A
  Compiler-Oriented Approach", ACM TACO 15(3), 2018; `polly/lib/Transform/MatmulOptimizer.cpp`.
- **[G1]** GCC manual, "Options That Control Optimization": `-ftree-parallelize-loops`,
  `-floop-parallelize-all`, `-floop-nest-optimize`, `-fassociative-math` and its prerequisites.
  <https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html>
- **[S1]** M. Hall, S. Amarasinghe, B. Murphy, S.-W. Liao, M. Lam, "Interprocedural Parallelization
  Analysis in SUIF", ACM TOPLAS 27(4), 2005, pp. 662-731. DOI 10.1145/1075382.1075385.
- **[S2]** M. Hall et al., "Maximizing Multiprocessor Performance with the SUIF Compiler", IEEE Computer
  29(12), 1996.
- **[S3]** D. Maydan, J. Hennessy, M. Lam, "Efficient and Exact Data Dependence Analysis", PLDI 1991.
- **[S4]** M. Wolf, M. Lam, "A Loop Transformation Theory and an Algorithm to Maximize Parallelism", IEEE
  TPDS 2(4), 1991. A. Lim, M. Lam, "Maximizing Parallelism and Minimizing Synchronization with Affine
  Transforms", POPL 1997.
- **[S5]** S. Moon, M. Hall, "Evaluation of Predicated Array Data-Flow Analysis for Automatic
  Parallelization", PPoPP 1999.
- **[T1]** R. Allen, K. Kennedy, "Automatic Translation of Fortran Programs to Vector Form", ACM TOPLAS
  9(4), 1987. K. Kennedy, R. Allen, *Optimizing Compilers for Modern Architectures*, 2001.
- **[T2]** G. Ottoni, R. Rangan, A. Stoler, D. August, "Automatic Thread Extraction with Decoupled Software
  Pipelining", MICRO 2005. E. Raman, G. Ottoni, A. Raman, M. Bridges, D. August, "Parallel-Stage Decoupled
  Software Pipelining", CGO 2008.
- **[T3]** L. Rauchwerger, D. Padua, "The LRPD Test", PLDI 1995; "Parallelizing While Loops for
  Multiprocessor Systems", IPPS 1995.
- **[T4]** J. Saltz, R. Mirchandaney, K. Crowley, "Run-Time Parallelization and Scheduling of Loops", IEEE
  Trans. Computers 40(5), 1991. E. Anderson, Y. Saad, "Solving Sparse Triangular Linear Systems on Parallel
  Computers", Int. J. High Speed Computing 1(1), 1989. A. Venkat et al., "Automating Wavefront
  Parallelization for Sparse Matrix Computations", SC 2016.
- **[T5]** P. Tu, D. Padua, "Automatic Array Privatization", LCPC 1993. B. Pottenger, R. Eigenmann, "Idiom
  Recognition in the Polaris Parallelizing Compiler", ICS 1995.
- **[E1]** S. Prema et al., "A Study on Popular Auto-Parallelization Frameworks", Concurrency and
  Computation: Practice and Experience, 2019.
- **[E2]** P. Barakhshan, R. Eigenmann, "A comparison between Automatically versus Manually Parallelized
  NAS Benchmarks", 2022 (Cetus). Table 1, 4 cores: EP 1.4x automatic, 3.9x by hand. Table 2: EP's main loop
  62.5 s automatic against about 20 s by hand. <https://arxiv.org/abs/2212.00165>
- **[E3]** A. Bhosale, R. Eigenmann, "On the Automatic Parallelization of Subscripted Subscript Patterns
  using Array Property Analysis", ICS 2021 (Cetus). Not re-read today.

## Appendix A. Probes at knc `2e522e3a1b9` (slot 3 compiler, isl built)

Base flags: `-O3 -march=knc -ftree-parallelize-loops=60`. "Par" means an "optimized: parallelizing ... loop"
message. Arrays are global unless stated. "Reassociation set" is
`-fassociative-math -fno-signed-zeros -fno-trapping-math`.

| Probe | Loop shape | Base | With extra upstream options |
|---|---|---|---|
| p01 | `A[i] = B[i]*2 + C[i]` | Par | |
| p02 | `long s += IA[i]` (signed) | refused: not a reduction | Par with `-fwrapv` |
| qb | `unsigned long s += UA[i]` | Par | |
| p03 | `double s += A[i]*B[i]` | refused | Par with the reassociation set, `-funsafe-math-optimizations` or `-ffast-math`. `-fassociative-math` alone: warning "disabled", refused |
| p28 | double FP sum over a 2-D nest | refused | Par (outer) with the reassociation set or `-ffast-math` |
| p04 | `if (A[i] > m) m = A[i]` (double) | refused | Par with `-ffinite-math-only -fno-signed-zeros` or `-ffast-math`; refused with the reassociation set |
| p05 | same, `int` | Par | |
| p06 | max with index | refused | refused with `-ffast-math` |
| p07, qf | `H[IA[i] & 4095]++` (int, unsigned) | refused: dependence | refused |
| p30 | `HF[IA[i] & 4095] += B[i]` | refused | refused with `-ffast-math` |
| p08 | scalar temporary per iteration | Par | |
| lv | scalar temporary, value used after the loop | refused: not a part of reduction | |
| lv2 | `if (A[i] > 0.5) last = i` beside a parallel store | refused: not a part of reduction | |
| p09, qd, qe | outer loop with a local or global scratch array | refused: cannot analyze | at most an inner loop with `-floop-parallelize-all` |
| p10 | call to an unknown function | refused: cannot analyze | |
| qi | call to an `__attribute__((pure))` function | refused: cannot analyze | |
| p12 | call to a same-file function proved `const` | Par | |
| p11 | `A[i] = log(B[i])` | refused | Par with `-fno-math-errno` |
| p13, qg | search with early `return` | refused: no single exit | |
| p14 | `if (B[i] > 0) A[i] = B[i]` | Par | |
| p15 | three pointer parameters | Par behind a 2-pair overlap check | |
| p16 | outer row loop, inner in-order dot product | Par (outer) | |
| qa | outer loop, inner conditional FP sum with `log`, one result per row | refused (errno) | Par (outer) with `-fno-math-errno` |
| p17 | in-place 5-point stencil | refused | Graphite: "loop nest optimized", no parallel loop |
| p18 | two-array stencil | Par (outer) | |
| p19 | outer loop carries the dependence, inner is parallel | refused | Par with Graphite flags |
| p19b | `A[i][j] = A[i-1][j] + B[i][j]` | refused (unroll-and-jam applied) | Par (outer) with `-floop-parallelize-all -floop-nest-optimize` |
| lu | LU upper column at fixed row: `A[i][j]` written for `j >= i`, `A[i][k]`, `A[k][j]` read for `k < i` | refused: "analyze_miv_subscript test failed: unimplemented", data dependencies | refused with `-floop-parallelize-all` |
| lufull | whole LU row loop, lower and upper parts | refused, "loop split" reported | refused with Graphite flags |
| p20 | prefix sum | refused | |
| p21 | `A[IA[i]] = B[i]` | refused | |
| p22 | `A[i] = B[IA[i]]` | Par | |
| p23 | triangular nest | Par (outer) | |
| p24, qc | `if (B[i] > 0.5) c++` (signed, unsigned) | refused: control flow, not a reduction | refused with `-ffast-math` |
| p24t | `unsigned c += (B[i] > 0.5)`, no branch | Par | |
| c1 | `s += (B[i] > 0.5) ? A[i] : 0.0` (double) | refused | refused with `-ffast-math` |
| c2 | `if (B[i] > 0.5) s += A[i]` (double) | refused | refused with `-ffast-math` |
| p25 | one parallel statement plus one recurrence | refused | |
| p26 | `p->s += A[i]` | refused | refused with `-ffast-math`, and with `-ffast-math -fipa-pta` |
| p27 | `A[k] = B[i]; k += 2` | Par | |
| p29 | linked-list walk | refused | |
| qh | parallel inner loop under a time-step loop | Par (inner) | |
| qj | outer loop with an inner convergence `while` per element | Par (outer) | |
| us | loop-invariant `switch` inside the loop | Par (three unswitched versions) | |
| col | 3-iteration outer loop over a 400,000-iteration inner loop | Par (inner only) | |
| e1 | EP shape: generator call into a global scratch, conditional `log`/`sqrt`, FP bins, two FP sums | refused | refused with `-ffast-math`, and with `-ffast-math -flto` |
| e2 | EP shape with a local scratch and local sums, no bins | refused | refused with `-ffast-math` |
| e3 | quadrature through a function-pointer parameter | refused | refused with `-ffast-math` |
| e5 | FP sum of calls through a pointer whose only target is a same-file static function | refused (FP sum) | Par (inner) with `-ffast-math`: the target is resolved by inherited IPA |
| e6 | calls through an unknown function-pointer parameter, one store per iteration | refused | refused with `-fipa-pta` |
| e4 | as qa, global input | refused (errno) | Par (outer) with `-ffast-math` |

## Verification notes

Three independent verifiers checked the first issue. I rechecked each correction against the source, the
frozen dumps, the slot 3 compiler or the cited page before applying it.

**Applied (confirmed).**
- `-fassociative-math` alone is disabled by GCC (`toplev.cc`, warning reproduced on p03 and p28). Row 13,
  p03, p04 and p28 corrected. p04 turned out to depend on the finite-math options, not on reassociation.
- EP under `-ffast-math` needs rows 16 and 17 together, plus 9 and 22 for the batch loop (frozen EP dump,
  loops 7 and 5). The 9.04x credit is removed from the conditional-reduction rank.
- Graphite evidence now cites S15-83 (parallelizer arm) and S15-15 only for nest optimization; isl is also
  in the old -5 prefix.
- Reductions under a condition: MISSING, not INEFFECTIVE. KNC's two parloops passes are now rows 53 and 16.
- The 102-candidate reach figure is 84 Bullet plus 18 in six programs (recounted: 76 reduction failures,
  26 scalar dependencies).
- S16-108 is not at the audited head. It was in "doing" when verified and was resubmitted for review at
  08:35 EST.
- `tree-parloops.cc` is +2,136/-81; Levels is 35.7% of the census.
- [E2] title and finding corrected (Cetus EP 1.4x against 3.9x, read from the paper's tables).
- Polly call handling, Polly static expansion, ICC Fourier-Motzkin solver, `-qopt-matmul` not on KNC, the
  [I1] contents, the dead [I2] and wrong [I3] references (both dropped), the [I5] link: all confirmed by
  fetching the source.
- GCC's OpenACC path handles scalar reductions through memory only, so row 17 reads "no".
- ICC profile feedback and ICC max-with-index have no public source: both now "unverified".
- MilkyWay's quadrature is `while (1)` with an FP recurrence (`nbody_mixeddwarf.c:133-170`). It is moved to
  row 44 and gets no credit under any classic mechanism.
- Bullet and clox seconds were counted twice in the first issue. Section 4 now uses one denominator.
- GCC's coupled-subscript test is GCD-only (source read, probes lu and lufull, 7 programs' dumps). New
  row 2; LU upper columns moved to it from interchange and polyhedral scheduling.
- S16-14's cost is the design's 920-1,180 lines, and conditional-reduction recognition is not bundled
  into its first ticket.
- S16-14, S16-107/108 and S16-110 are now judged by one standard.
- The IS cursor scatter (4.1 s) is mapped (row 47).
- Added mechanisms: rows 2, 5, 8, 18, 23, 24, 31, 32, 33, 47, 53, 54.

**Changed or not taken as stated.**
- "Classic mechanisms outside EP, MilkyWay, Bullet and clox are about 31 s, with 25 s unmapped." My
  recount from the per-application table gives 23 s classic, 23 s research-class and 10 s with no
  mechanism. The verifier's 31 s counted first-hit search as classic; no reference has it.
- "Row 1 should be INEFFECTIVE or ADAPT." Taken as ADAPT in a new row 2: upstream parloops never had a
  bounds test, so it is not inherited. The basic tests stay SUPPORTED in row 1.
- "Interchange fires on p19b." My p19b reported unroll-and-jam, not interchange. Either way no parallel
  loop results, which is what row 30 says.
- "`-fipa-pta` and `ipa-cp` make function-pointer callbacks REUSABLE." True for a same-file constant target
  (e5). An unknown pointer stays refused with `-fipa-pta` (e6), and MilkyWay's loop is uncounted anyway, so
  this unlocks no census seconds.
- Symbolic range analysis and run-time conditional parallelization are folded into rows 2 and 49 instead
  of separate rows.
- Not re-read today: [E3], [P8], and the SUIF and Polaris papers behind cells marked †.
