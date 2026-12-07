# Optimization review, 2026-11-18 (lead, owner request)

Owner: "overview the optimization efforts we did throughout the project; compare with all existing compiler
optimization and see if we miss anything. If yes, add in as s15 ticket." Part 1 is the lead's gap review (probes on
gcc-knc-16.2.0-4, `-march=knc`). Part 2 is the inventory of every optimization ticket. A sonnet helper compiled it
from tickets, research docs and BACKLOG; rows rest on the approve notes, and twin numbers are marked.

## Part 1: gaps against ICC (MIC), GCC 16 and LLVM

| Optimization (who has it) | GCC-KNC today (probe or record) | Action |
|---|---|---|
| OpenMP `declare simd` clones (ICC, GCC x86) | **Compile error**: "SSE, AVX and MMX options are not supported with '-march=knc'" under -fopenmp / -fopenmp-simd, C and Fortran | S15-05 (deep, ADR-0014 amendment) |
| Scalar POPCNT/LZCNT/TZCNT (ICC) | `__builtin_popcountl` calls libgcc `__popcountdi2`; ctz/clz use bsf/bsr; k1om `as` accepts popcnt | S15-06 |
| FP->int conversion without control-word switching (ICC) | `(int)d` = fnstcw + 2 fldcw + fistpl per conversion; no fisttp on KNC | S15-07 (S15-04 lead) |
| Vector memcpy/memset (ICC libirc) | fixed 256-byte memcpy tail-calls k1om glibc memcpy (0.57 GB/s per thread measured in WRF) | S15-08 (BACKLOG E5-10) |
| Early-break vectorization, versioning for converting loads (GCC 14+ at -O3) | search loop and `uint8->float` loop vectorize at -O3, stay scalar at -O2; knc-boinc -O3 = -19.4% force | S15-09 |
| Interchange, unroll-and-jam, distribution, graphite tiling (ICC HLO, GCC -O3) | no ticket ever; naive ijk matmul at -O3 gets neither interchange nor vectorization | S15-10 |
| 2 MiB data pages (ICC runtime/MPSS) | only probed (S12-12 G08); MPSS now 3.8.6 | S15-11 (BACKLOG E5-13) |
| Histogram / scatter-add vectorization (ICC; AVX-512CD elsewhere) | `h[k[i]]++` scalar at -O2 and -O3 | S15-12 (S12-19 candidate) |
| LTO / IPA across files, devirtualization (ICC IPO) | S14-07 running | S14-07 |
| Per-program thread density (ICC/KMP affinity guidance) | S13-02 card: 1-2 per core beats 4 by 13-43% on 5 programs | S13-02 phase 2 |

Checked and not a gap: libm calls are CSEd and hoisted with -fno-math-errno (knc-boinc's claim (b) not reproduced on
a reduced case); predictive commoning is NOT on at KNC -O2 (S15-09 engineer, `-Q --help=optimizers`; the inventory row for S8-09 overstates it), so it is measured in S15-09; prefetch, streaming stores, gather/scatter, masked tails,
vector math, memory-operand folding are landed. Deliberately parked with reasons: outer-loop vectorization, AoS->SoA
(knc-optimization-gaps.md section 3), software pipelining (S14-02/S14-26), branch cost (S14-06), scheduler model
(S14-03), x87 register allocation (S15-04), short tails (S14-54).

Not ticketed, lower value or owned elsewhere: E5-15 vaddsetsps, E7-11 ICC pragmas, E7-13 misaligned scalar moves,
E7-17 auto-parallelization in -mphinix, E7-18 autotune driver, AMAC/helper threads (application level), one-flag
PGO (Sprint 16 plan), eviction hints (G10), cache-set conflict warning (G13), `_Float16` storage (G12).

## Part 2: inventory


Sources: work/tickets/*.md (lead approve/close notes), docs/research, docs/adr, docs/BACKLOG.md, docs/PLAN-M5-M6.md, CURRENT_STATE.md, work/milestones.json.
Sprint = ID prefix (S8 = sprint 8). State is the ticket front-matter state. "landed" = merged to knc. Numbers are as stated by the lead note; "twin" = knc-twin model prediction, not card.
Headline: M4 accepted 2026-11-16, 17 programs, median 2.194x (LB 2.162x) over GCC 5.1.1 -O2 on 7120; regular numeric 1.6-3.8x, integer/branchy/scalar-FP +5-15%, bzip2 0.927x known limit (docs/research/m4-result.md). -O3 on knc-boinc: -19.4% force-map time (CURRENT_STATE.md header, not a ticket).

## 1. vectorization-core (loop vect, masks, epilogues, peeling)
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S3-04/05/06/07/09, S3-21 | Packed modes, unaligned pairs, FP/int packed ops, first auto-vectorization with x87 peel/remainder | landed (done, s3) | simple float/double loops vectorize at -O2 | docs/adr/0005-knc-packed-vector-modes.md, docs/research/knc-packed-modes.md |
| S4-02/03/04 | Vector compares into k masks, blends/if-converted loops, V8DI carry add/sub | landed (done, s4) | conditional loops, long add loops vectorize | docs/adr/0007-knc-masks.md, docs/research/knc-masks.md |
| S4-05, S4-14 | Masked epilogues (while_ult, cond_op), guarded split for misaligned masked access | landed (done, s4) | masked epilogue replaces x87 remainder for aligned loops | docs/research/knc-masks.md |
| S5-08, S5-12, S5-16 | int/float, float/double, byte/word converting loads/stores | landed (done, s5) | s5_ops pass at -O2/-O3/fast-math | docs/research/knc-conversions.md, docs/adr/0008-knc-data-movement.md |
| S5-10, S5-11, S10-09 | Correctly rounded V16SF/V8DF div and sqrt so div/sqrt loops vectorize (ADR-0003) | landed (done, s5, s10) | all 2^32 sqrt inputs, 1.8G div cases, 268M random per double op: 0 wrong | docs/research/knc-div-sqrt.md, docs/adr/0003-fp-defaults-and-division.md |
| S5-15 | vgmin/vgmax FP min/max | landed (done, s5) | - | docs/research/knc-gather-reduce.md |
| S8-02 | Masked loop tails that never touch an unmapped page, chosen by length | landed (done, s8) | mat8 3.4x, short loops up to 1.8x, stencils 4-6%; 1-3 element remainders on unaligned data 1.2-1.3x slower | docs/research/card-runs-s8.md |
| S8-23 | Replace gather/scatter tail with masked unpack/pack tail | no-go measured (closed unmerged, s8) | 1.9-2.7x slower than S8-02 tail | docs/research/card-runs-s8.md |
| S8-04, S8-05 | Small-matrix mat8/mat16 diagnosis and scalar-add cost re-check | landed as test-only / no change (done, s8) | cause was x87 detour, removed by S8-06 | docs/research/knc-small-matrix.md |
| S8-22 | -O3 no longer flattens small inner loops or peels for alignment into x87 | landed (done, s8) | fixed -mphinix mat16 12.9x and short 1.27x losses | docs/research/card-runs-s8.md |
| S12-24, S12-38 | Vectorizer ICE fixes (negative-step induction; SLP reduction chains) | landed (done, s12/s12) | enables WRF REMEZ at -O3; 0 crashes over 8,012 torture + 2,001 vect | docs/research/s12-24-neg-induction.md |
| S12-34 | Truncating V16QI store ICE | open (draft, s14 deferred) | known limit | docs/research/m4-result.md |
| S12-19 | Missed-vectorization triage tool (hot loops joined with vectorizer reasons) | landed tool (done, s12) | only 11% of samples map to source; top-3 candidates: integer recurrences, conflict-checked indirect updates, guarded batches (never ticketed) | tools/vec_triage.py, CURRENT_STATE.md |
| S12-26 | Static classification of WRF hot scalar loops | landed research (done, s12) | 15 loop shapes | docs/research/s12-26-wrf-scalar.md |
| S14-58 | -O2/-O3 torture and vect sweep, 12,518 compiles, 1,803 -O3 execute tests | landed evidence (done, s14) | only known S12-38 ICE; all execute pass | docs/research/s14-58-o3-sweep.md |
| S14-54 | Short-tile masked tails and tiny clears (WRF) | no-go measured (done, s14) | pair tail unsafe at page end; clears <2% | docs/research/s14-54-short-tails.md |
| S14-01 | 16/32-byte generic vectors in low lanes of zmm, by-value ABI (FFTW generic-simd) | open (review, s15) | no number; T1 341 pass, x86 identity running | work/tickets/S14-01.md |
| S14-52 | Loop unswitching on loop-invariant tests does not fire (WRF motivated, recast general) | open (ready, s15) | none yet | work/tickets/S14-52.md |

## 2. SLP / BB-vect
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S11-23 | RRTM ICE incl. sub-512-bit SLP vectors, scalar float copies via RA | landed (done, s11) | RRTM/kfcps/advance_uv compile | work/tickets/S11-23.md |
| S12-38 | SLP reduction chain ICE | landed (done, s12) | see above | docs/research/s14-58-o3-sweep.md |
| S14-01 | Hook TARGET_VECTORIZE_FALLBACK_VECTOR_MODE_P keeps BB-SLP off the short modes | open (review, s15) | asm identical for code w/o short vectors | work/tickets/S14-01.md |
No ticket whose goal is SLP profitability itself.

## 3. gather/scatter
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S5-13, S5-14 | 16-lane and 8-lane gather/scatter in jknzd retry loops | landed (done, s5) | a[idx[i]] loops vectorize | docs/research/knc-gather-reduce.md |
| S6-05 | Cost table keeps scattered-index gathers scalar | landed (done, s6) | - | docs/research/knc-costs.md |
| S12-30 (+S12-40 folded) | Legal bounds-safe indirect (sparse) prefetch plus vector gather of products with ordered sum; Fortran descriptor forms; span default 48 KiB | open (review, s15; over budget 5,746 lines) | 1.61-1.63x on memory-sized sparse loops, 1.10-1.11x on CG-A-sized; no M4 program uses it | work/tickets/S12-30.md |
| S12-07 | NPB-CG indexed-load scheduling theme | no-go measured (done, s12) | already at donor parity; -fno-schedule saves 0.5-3.2% memory-resident but costs ~6% contiguous | docs/research/s12-07-sparse.md |
| S12-42 | Small sparse row loops 1.5-3% slower than donor | landed via S12-31, no change of its own (done, s12) | donor/knc 1.080-1.124 on all four cases | docs/research/s12-31-hpcg.md |

## 4. reductions
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S5-07 | vpermf32x4/swizzle reduction trees for int, min/max, logic, fast-math FP | landed (done, s5) | strict FP stays in-order x87 | docs/research/knc-gather-reduce.md |
| S6-05 | More vector accumulators at lower thread density | landed (done, s6) | - | docs/research/knc-costs.md |
| S9-19 | Auto-parallelization of FP sum | no-go measured (done, s9) | reduction not parallelized without -fassociative-math; omp 48x faster | docs/research/s9-19-auto.md |
| S12-30 | Ordered scalar sum over vector gather products | open (see 3) | - | work/tickets/S12-30.md |

## 5. outer-loop vect
No ticket. (S12-30 and S8-22 mention it only in passing.)

## 6. if-conversion / branch cost
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S4-03 | Selects, ?:, fabs, int min/max via masks | landed (done, s4) | - | docs/research/knc-masks.md |
| S14-06 | BRANCH_COST and if-conversion caps from C10 (+5 ticks/branch at 1 thr, +10.7 at 4) | no-go measured (done, s14) | no cap changes a hot loop; best case zlib slide_hash ~1.4% | docs/research/s14-06-branch-cost-model.md |
| S9-18 | Branch hints | no-go measured (done, s9) | hints at most 4% gain, can cost 4-5% | docs/research/s9-18-pgo.md |
| S12-12 (G07) | Branch/front-end probe | staged, folded into S14-06 | - | docs/research/s12-12-experiments.md |

## 7. cost model / tuning tables
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S6-03, S6-04 | Characterization corpus (latency/throughput per class, 1-4 thr), per-loop -fopt-info reports | landed enabler (done, s6) | - | docs/research/knc-characterization.md |
| S6-05 | -mtune=knc cost table + vectorizer cost model v1 | landed (done, s6) | M2 kernels no loss | docs/research/knc-costs.md, docs/adr/0009-knc-tuning-model.md |
| S8-08 | tune-flag audit: no 0x66/0x67 prefixes, 64-byte function start | landed (done, s8) | card timing deferred | work/tickets/S8-08.md |
| S8-09 | -O2 defaults: vect cost model, runtime alias/stride versioning, predictive commoning | landed (done, s8) | corpus loops vectorized at -O2 17 -> 64 | docs/gcc-knc-flags.md |
| S8-14 | 64-byte default array alignment, TLB-aware cache params | landed (done, s8) | timing deferred | docs/gcc-knc-flags.md |
| S8-15, S8-20 | Small-loop unroll default, then density-aware | landed (done, s8) | unroll<=4; S8-20 removes 3-7% affine_f64 loss on paper | docs/gcc-knc-flags.md |
| S8-16 | -mphinix: -O3 plus all measured defaults, IEEE kept | landed (done, s8) | -O3 vs -O2 on knc-boinc -19.4% force map | docs/gcc-knc-flags.md |
| S9-13 | -mknc-card=3100/5100/7100/native model tuning (prefetch distances) | landed (done, s9) | - | docs/gcc-knc-flags.md |
| S12-14, S12-22 | Audit of 42 tuning/runtime mismatches; low-risk fixes (far>near prefetch clamp) | landed (done, s12) | 9 comment fixes | docs/research/s12-14-model-audit.md |
| S12-21 | scalar imul cost 3 -> 10, keep density 4 | landed (done, s12) | density 4 beat 1 by 8.7% on NPB-MG; whole program neutral (+-1.5%) | docs/research/s12-21-phase1.md |
| S14-16 | mask-to-GPR move cost 4 so RA stops parking ints in k regs (bzip2) | landed (done, s14) | zlib 0 scalar kmov round trips; bzip2 gain twin-predicted, confirm at M5 gate | docs/research/m4-bzip2-diagnosis.md |
| S14-17 | Don't swap operands of repeated unsigned compare (fold load, reuse flags) | landed (done, s14) | byte-compare loop 7.46 -> 6.67 ns/byte (~10%) | docs/research/s14-17-cmp-flags.md |
| S14-03 | Scheduler model refresh (bypasses, folded mem cost, pairing by encoding) | no-go measured (done, s14, not merged) | no kernel measurably faster | docs/research/s14-03-model-disagreements.md |
| S14-50 | knc-machine.yaml vs twin reconciliation | landed enabler (done, s14) | - | docs/research/knc-machine.yaml |
| S6-12 .. S6-15 | M2 measurement fixtures (paired builds, power) | enabler (done, s6) | - | docs/adr/0010-knc-measurement-protocol.md |

## 8. instruction scheduling
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S6-06 | KNC scheduler v0: U/V pipes, 4-cycle vec latency, 3-cycle AGI | landed (done, s6) | stencil1 +4-7%, mat8 -10% (later fixed by S8-06) | docs/research/card-runs-s6.md |
| S9-20 | sched on/off/pre-RA/pressure experiment | landed evidence (done, s9) | 1 thr/core: helps vector 4-12%, hurts x87; 4 thr/core all within ~1% | docs/research/s9-20-sched.md |
| S12-21 | See 7 | landed | - | - |
| S14-02, S14-26 | Software pipelining / SMS on KNC (needs doloop_end), twin bound | no-go measured (done, s14) | 5 of 6 M4 hot loops resource-bound at ResMII; only CG has headroom | docs/research/s14-26-sms-bound.md |
| S14-03 | See 7 | no-go | - | - |
| S12-27 | Latency-aware scalar loops (unroll/interleave) | parked/closed (done, s12; pruned 2026-11-16) | WRF x87 chains dependency bound (RecMII 1,116 vs ResMII 412) | work/tickets/S12-27.md |
| S14-12/13/14, S13-06 | knc-twin: loop/phase sampling, 8-tile ring, schedule explorer | enabler (done, s13/s14) | - | docs/research/knc-twin-trial.md |

## 9. register allocation / spills / x87 stack
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S2-04, S11-23, S11-27, S12-29, S12-32 | scalar transfers via memory/mask scratch; RA copies between vec regs; reload bridge slot fix; alignment-checked broadcasts | landed (correctness enablers) | NPB-MG verifies: 14.1 s vs 33.8 s donor | work/tickets/S11-27.md |
| S12-08 | Register pressure in dense loops (PB-ludcmp x87 stack) | no-go measured (done, s12) | premise failed: ordered reduction storage, not spills | docs/research/s12-08-pressure.md |
| S14-16 | See 7 | landed | - | - |
| S14-44 | Scalar double in zmm lane 0 instead of x87 | no-go measured (done, s14) | best case 1.20x vs 1.5x bar; no M4 program +5% | docs/research/s14-44-lane0-scalar.md |
| S15-04 | x87 RA, small-array scalarization, fsqrt/fdiv scheduling | no-go measured (done, s15) | legal fixes together ~1.3%; x87 stack depth 8 blocks MilkyWay | docs/research/s15-04-x87-census.md |
| S12-12 (G*) | scalar RA/store experiments | staged | - | docs/research/s12-12-experiments.md |

## 10. loop unrolling / unroll-and-jam
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S8-15, S8-20 | See 7 | landed | - | - |
| S12-27 | See 8 | closed | - | - |
Unroll-and-jam: no ticket.

## 11. interchange / tiling / fusion / distribution (graphite)
No ticket. Only S11-13/S11-20/S8-22 mention it (S8-14 sets loop-blocking size to 256 KB TLB reach, in bucket 14).

## 12. software prefetch
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S8-03 | Two-level prefetch (L2 2 KiB, L1 1 KiB ahead, bytes), trip guard | landed (done, s8) | L2-sized streams 11-21%, memory-sized 2-4%, len-17 8-13%; len 5/13 9-13% slower | docs/research/knc-prefetch.md |
| S8-21 | Prefetch sees masked loads/stores (rows < vector) | landed (done, s8) | WRF 8-float rows: 58 vprefetch vs 0 | work/tickets/S8-21.md |
| S9-13 | Per-card-model distances | landed (done, s9) | - | docs/gcc-knc-flags.md |
| S12-12 (G04) | prefetch/store matrix | staged | - | docs/research/s12-12-experiments.md |
| S12-30/S12-40 | Indirect prefetch | open (review, s15) | see 3 | - |
| S11-06 | Deeper prefetch 16/128, 32/256 | no-go measured (done, s11) | within 1.3% of sweep 2 | docs/research/knc-memory-bandwidth.md |
| S14-48 | Next-node prefetch for pointer-chasing tree walk | parked (draft, s16) | walk 4-5x above model | work/tickets/S14-48.md |

## 13. streaming / non-temporal stores
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S8-01 (C1) | NGO vs normal stores | measurement | NGO 226 GB/s, 2.7x normal | docs/research/knc-characterization.md |
| S8-13 | Streaming stores for write-only loops beyond L2 | landed (done, s8) | ~30% faster beyond L2; stencil1/affine_f32 memory 0.70x time | docs/research/knc-memory-bandwidth.md |
| S11-05, S11-06, S11-09, S14-68 | Memory bandwidth research: 3 sweeps, GEMV, moonshot (14 ranked proposals) | research done; 264-299 GB/s target unmet | read 185, write 171, triad 167 GB/s; sweep-3 120-thr cyclic triad 74 -> 148 GB/s | docs/research/knc-bandwidth-moonshot.md, knc-memory-bandwidth.md |

## 14. alignment / peeling / versioning
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S4-09, S3-21, S4-14 | Don't fold misaligned loads; element-aligned unaligned pairs | landed correctness (done, s3/s4) | - | docs/research/knc-unaligned-probe.md |
| S8-09 | Runtime alias/stride versioning at -O2 | landed (done, s8) | 17 -> 64 loops | docs/gcc-knc-flags.md |
| S8-14 | 64-byte alignment, blocking size | landed (done, s8) | - | - |
| S8-22 | alignment peel off for knc (x87 prologue) | landed (done, s8) | - | - |
| S9-16 | Unaligned scalar accesses probe (C13) | measurement (done, s9) | x87 stores 8x, int 4x slower | docs/research/knc-unaligned-probe.md |

## 15. alias analysis / restrict / runtime alias checks
S8-09 (runtime alias versioning at -O2, landed). S14-52 (unswitching, open). Nothing else.

## 16. inlining / IPA / LTO / devirtualization
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S14-07 | LTO without plugin on k1om, cross-file hoisting, devirtualization, indirect-call promotion | open (doing, s15; pulled in 2026-11-18) | knc-boinc probe: callee-visible hoisting halves hot loop (x0.525), PGO without LTO -4%/0% | work/tickets/S14-07.md |
Closed earlier as "LTO out of scope" (ADR-0001, S0-01) because binutils 2.22 has no plugin; reopened here.

## 17. PGO / AutoFDO
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S9-18, S9-21, S9-22 | Branch hints and instrumented PGO experiment on card | landed experiment (done, s9) | PGO 19-21% on branchy microkernels, hints <=4% | docs/research/s9-18-pgo.md |
| S11-17 | PGO train/use on a complete program + controls | landed evidence (done, s11) | whole program 0.7-0.9%; controls: branch +2.2%, indirect +12.7%, division +39%, loop +30% | docs/research/s9-18-pgo.md |
| S11-22 | Review PhiWeather WRF PGO attempt | done (s11) | near-zero gain | docs/research/s9-18-pgo.md |
| S9-19 | AutoFDO probe | parked (done, s9) | branch stack EINVAL, no perf on card; IP-only sampling possible | docs/research/s9-19-auto.md |

## 18. vector math library (SVML-like) / libm
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S10-01 | 512-bit vector ABI (zmm0-7) | landed enabler (done, s10) | - | docs/adr/0014-knc-vector-abi-and-vmath-binding.md |
| S10-02, S10-03 | libknc_vmath v0 + -mveclibabi=knc, auto-link | landed (done, s10) | vec/scalar libm: expf 3.26x, logf 2.70x, powf 2.46x, exp 1.57x, log 1.20x, pow 2.35x, WRF theta-e column 3.14x | docs/adr/0011-knc-vector-math-names.md |
| S10-07, S10-08, S10-11, S10-12 | Remaining libmvec set, double sin/cos/tan/atan2 within 1 ULP, cbrt fix | landed (done, s10) | 0.76-0.88 ULP | docs/research/mpss-libm-long-double.md |
| S10-13, S11-16 | cbrtl safe replacement and libm hazard audit | landed (done, s10/s11) | 17M inputs bit exact | docs/research/mpss-libm-long-double.md |
| S12-18 | Double exp/log/pow slower than scalar? | benchmark bug (done, s12) | exp 1.5-1.8x, log 1.1-1.3x, pow 2.2-2.7x; double log at 1 thr/core 0.85x known limit | docs/research/s12-18-double-vmath.md |
| S12-20 | vmath accuracy/exception contract | open (draft, s16) | - | work/tickets/S12-20.md |

## 19. intrinsics / headers
No intrinsics header ticket exists (E6-05 a-e in BACKLOG; planned S16 per PLAN-M5-M6; only ADR-0013 and inventory sources). S14-42 (knc-optimize skill) and S14-46 (draft) are method tooling.

## 20. OpenMP / threading / affinity
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S9-06 | libgomp for k1om | landed enabler (done, s9) | - | docs/research/knc-libgomp.md |
| S9-07 | Spread 1 thread/core on 60 cores by default | landed (done, s9) | - | docs/research/knc-libgomp.md |
| S9-08, S9-15, S9-24 | Spin-wait with delay; DELAY 128, 200 ms spin | landed (done, s9) | passive wait 19% slower on MilkyWay | docs/research/knc-libgomp.md |
| S9-09, S9-25 | Hierarchical barrier | no-go measured (done, s9; flat default) | per-core barrier 1.5-2.5x slower | docs/research/knc-libgomp.md |
| S9-10, S9-12, S8-10 | Padding, static default, malloc arena cap, 64-byte per-thread data | landed (done, s8/s9) | false sharing costs 4-6x; tree barrier 4.7x faster than one counter | docs/adr/0012-knc-malloc-arena-default.md |
| S13-02 | Per-region thread density 1-4 | open (lead, s15) | phase 1 staged; default 240 threads already placed 1,2,3,4 per core | docs/research/s13-02-phase1.md |
| S12-25 | WRF 2-thr/core build arm | closed (pruned) | - | - |
| S9-19 | -ftree-parallelize-loops | landed evidence | triad/stencil par60 = omp60 | docs/research/s9-19-auto.md |

## 21. memory layout (AoS->SoA, struct reorg)
No ticket. Only listed as C9 in gpt-pro triage ("L, later") and as source-form cases (S14-05, draft s16).

## 22. FP semantics (excess precision, contraction, fldcw, fast-math)
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S2-05 | IEEE x87 compare selection verified | landed, no change (done, s2) | donor misses invalid flag in 312 cases | docs/adr/0003-fp-defaults-and-division.md |
| S2-15 | -ffast-math with crtfastmath (FTZ/DAZ) | landed (done, s2) | - | - |
| S12-23 | CD28 x87 clear, MXCSR bit 20, FTZ probes | landed (done, s12) | - | docs/research/s12-23 (ticket) |
| S12-06 | Strict scalar FP conversions/call boundaries | no-go measured (done, s12) | already equal/faster than donor | docs/research/s12-06-scalar-fp.md |
| S10-11 | FMA disabled only in compensated vmath steps | landed (done, s10) | no speed cost | - |

## 23. string/memory builtins (memcpy/memset/strlen)
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S14-54 | Inline short clears/memset | no-go measured (done, s14) | <2% on WRF | docs/research/s14-54-short-tails.md |
Others (E5-10 inline cpymem/setmem) never ticketed.

## 24. integer / bit ops
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S8-07 | vpmadd231d for V16SI multiply-add | landed (done, s8) | 1 insn 4 ticks vs 8 | docs/research/knc-costs.md |
| S4-04 | V8DI carry add/sub | landed (done, s4) | - | - |
| S12-21 | imul cost | landed (see 7) | - | - |
No popcnt or division-by-constant ticket.

## 25. code layout / alignment
| Tickets | What | Outcome | Key number | Doc |
|---|---|---|---|---|
| S8-08, S8-19 | 64-byte function start; stop tight-loop alignment nops on fallthrough | landed (done, s8) | cause of 1.105x mat8 loss | work/tickets/S8-19.md |
| S12-31 | HPCG 1.8% slower than donor: executed loop-padding NOPs with slow prefixes; -tune align fix | landed (done, s12) | HPCG 1.088x vs before, ~7% faster than GCC 5.1.1; zlib -2.5% accepted | docs/research/s12-31-hpcg.md |
Hot/cold splitting appears only inside PGO builds (S9-18).

## 26. -O3 / flag defaults
S8-09, S8-15, S8-16 (-mphinix), S9-13, S14-58 (sweep), S2-15. Open: -mphinix contents by corpus measurement (E7-14, S16), S14-04 M5 method (done).

## 27. model-first / tooling that drives optimization (added bucket)
S13-05 model-first skill, S13-06/S14-10..14/S14-18..39 knc-twin, S14-04 M5 measurement method, S14-42 knc-optimize skill, S12-19 triage, S6-04 loop reports. All done (s6, s13, s14).

## 28. WRF / corpus bring-up (added bucket, optimization enablers only)
S11-21..26, S12-35, S14-30 (closed: WRF GCC-KNC build 1.21x slower per step than PhiWeather production build; not pursued), S15-02 (M5 WRF unit, review, s15), S14-56 (done), S11-11/S11-18 corpus harness.

---
## Buckets with no ticket at all
outer-loop vectorization; loop interchange/tiling/fusion/distribution (graphite); unroll-and-jam; AoS->SoA/struct reorg; intrinsics/header (planned S16, none yet); popcnt/division-by-constant integer idioms; inline memcpy/memset/strlen expansion (only S14-54 negative result); alias/restrict beyond S8-09 (no dedicated ticket); hot/cold splitting outside PGO; software pipelining already no-go. Dedicated SLP profitability: none.

## Ideas mentioned in docs/notes but never ticketed
- E5-10 inline cpymem/setmem with IMCI (docs/BACKLOG.md; WRF glibc word copy 0.57 GB/s per thread).
- E5-15 vaddsetsps add-and-sign-mask combine (BACKLOG).
- E7-10 alignment peeling/versioning at -O2 for long loops (BACKLOG; turned off by S8-22).
- E7-11 ICC pragmas prefetch/noprefetch/vector nontemporal/aligned (BACKLOG).
- E7-12 unroll 4 for long streams at 1-2 thr/core (BACKLOG; S8-20 chose 2).
- E7-13 stop emitting misaligned scalar moves (C13: x87 stores 8x slower) (BACKLOG).
- E7-15 fix x87 scheduling reservations; pressure-aware sched for vector code (BACKLOG, from S9-20).
- E7-17 auto-parallelization in -mphinix (BACKLOG; light).
- E7-18 knc-autotune driver (owner idea 2026-11-10, BACKLOG).
- E7-19 cheaper short remainder than S8-02 gather/scatter (BACKLOG).
- E6-09 retune per-core barrier (BACKLOG).
- E4-03 division by constant via reciprocal and one FMA (BACKLOG).
- E5-13 2 MB huge-page allocator path (BACKLOG; only probed in S12-12 G08).
- E7-06 exclusive prefetch (vprefetche) for non-streaming stores; S8-03 note: "vprefetche stays out until measured".
- vfmadd233ps/vpmadd233d scale-and-bias (BACKLOG parked, with quantized blocks).
- AMAC pointer-chain interleaving, helper/prefetch threads per core, calibration stage picking tiles (gpt-pro triage R2-R4, C9, C10; docs/research/gpt-pro-2026-11-15-triage.md).
- S12-19 top-3 candidates: integer recurrences, conflict-checked indirect updates, guarded conditional batches (CURRENT_STATE.md, S12-19 approve).
- "Scalar addressing, control and call overhead" theme S11-20 rank 1 (docs/research/code-style-coverage.md; listed "new" in PLAN-M5-M6.md, no ticket).
- One-flag PGO (owner 2026-11-13, PLAN-M5-M6.md Sprint 16, no ticket).
- E8-01 llama.cpp/quantized GEMV: S14-08, S14-28 are draft/parked (s16).
