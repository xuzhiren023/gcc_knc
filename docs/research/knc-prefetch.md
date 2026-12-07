# KNC two-level software prefetch (S8-03, E5-07)

Status: green 2026-11-08 (GCC s8/S8-03 at 8c18be9; T1 scans pass). Card results are the
lead's: the paired M2 run and s4_masks / s5_ops are staged under `.work/_shared/S8-03/`.

**Scope update, S12-13 (2026-11-14).** The rules below describe implemented
policy, not a universal hardware optimum. R01 p.19 documents the 16-stream,
4 KiB-bounded hardware prefetcher; R09 p.4's 64/8-line STREAM recipe is a
different experiment, with explicitly pre-production performance results.
R06 Table V p.55:19 is also an engineering-sample measurement. None converts
the pass's 1024 slots into hardware queue capacity. R12 CD9 pp.21–22 concerns
specific FS/GS and segment-state conditions, not all vprefetch instructions.
See [reference index](knc-references.md). S12-12 G04/G08 must establish any
change to distances, store hints or page assumptions on our actual workloads.

## Rules the T1 scans encode (`tests/t1/knc-prefetch-*.c`)

Source: `docs/research/knc-characterization.md` C2, C4, C5 and the S8-12 rerun.

- `-march=knc` turns `-fprefetch-loop-arrays` on at `-O2` and `-O3` (not `-Os`).
- Every prefetched stream gets `vprefetch1` (L2) at the L2 distance and `vprefetch0` (L1)
  at the L1 distance, L2 ahead of L1. Never L1 without L2 (C5: 1.7-2.3x slower than none).
- Distances are in 64-byte lines of the stream, the unit C5 swept (one line per row
  iteration). For a loop whose iteration moves one line this is C5's iteration count; a
  scalar loop over floats gets 16 x 16 iterations ahead for 16 lines, so a line's prefetch
  is still issued once (the pass's `prefetch_mod`). When the loop's largest step exceeds a
  line the distance stays in bytes: iterations = ceil(lines x 64 / step), at least 1, so
  WRF's k loop (51 trips, 1092-byte step; lead note 2026-11-08) gets `vprefetch1` 2 and
  `vprefetch0` 1 iterations ahead (2184 and 1092 bytes) and a 4 KiB-step loop 1 and 1.
  The four-distance trip check below uses that iteration count (4 x 2 = 8 for WRF's loop,
  not 128), so the loop is prefetched. `tests/t1/knc-prefetch-O2.c` `column_f32`.
- Defaults: `--param=knc-prefetch-l2-distance=32`, `--param=knc-prefetch-l1-distance=16`.
  The L2 distance never changes with density (C5: 32 best at 2 and 4 threads; 64 within 6%).
- L1 footprint rule: when `L1 distance x prefetched streams x knc-threads-per-core` exceeds
  a quarter of L1 (128 lines), the L1 distance halves. This reproduces every measured point:
  16 for one or two streams at 2 and 4 threads, 8 for eight streams at 2 and 4 threads
  (S8-12: 8 beats 16 by 12% at 2 threads). Unmeasured in between; halving costs at most 2%
  on stream and stencil (C5 L1 8 against 16), so the rule errs toward the smaller footprint.
- The L1 distance is kept below the L2 distance if a user sets them the other way round.
- A loop is prefetched only if it runs at least four L2 distances (the pass's trip-count
  ratio, applied to the far distance), so a 2 KiB-per-stream fixed loop gets none.
- A loop whose trip count is known only at run time is versioned on it (lead changes
  2026-11-08: on the card, M2 `short` at length 17 ran one vector iteration with four
  prefetches and their address updates, 1.30-1.33x slower). The prefetched copy runs only
  when the loop runs at least four L2 distances in iterations (128 vector iterations, 2048
  floats, for a unit-step loop); the other copy is the loop as S8-02 compiled it, with no
  prefetch. The guard is one compare and branch before the loop. A loop whose single exit
  gives no trip count (several exits, or none the niter analysis can express) gets no
  prefetch, since the guard cannot be built. `tests/t1/knc-prefetch-O2.c` `stream_f32`.
- Written streams use the read-hint forms `vprefetch0/1`, as C5's kernels did for their
  output array. `vprefetche*` is unmeasured and not emitted.

## What was built (GCC s8/S8-03, 836a0e2..8c18be9)

- `imci.md`: `knc_prefetch`, one `(prefetch ...)` insn under `TARGET_KNC`, locality 3/2/1/0 to
  `vprefetch0/1/2/nta` (Intel 327364-001 pp. 641-656); write hint dropped like the SSE path.
  `knc.md`: `knc_special` value `prefetch` puts it in a scalar slot (C2).
- `i386.md` `prefetch` expander: `|| TARGET_KNC` in the condition and an early
  `gen_knc_prefetch` emit at entry (ADR-0006 forms). `__builtin_prefetch` now works on KNC.
- `tree-ssa-loop-prefetch.cc`: target hook `TARGET_PREFETCH_DISTANCES (nstreams, &near, &far)`
  in lines (`target.def`, `tm.texi.in`, `tm.texi`; default `NULL`). When it answers, the
  pass skips its latency-derived `ahead`, counts the streams after reuse pruning, converts
  lines to iterations by the loop's largest step (smallest `prefetch_mod` below a line,
  ceil(lines x line / step) above one), checks the trip count against the far distance,
  and issues the far prefetch (locality 2, or 1 when nontemporal) before the near one for
  every stream. `i386.cc` points the hook at
  `ix86_knc_prefetch_distances`, which returns false unless `TARGET_KNC`.
- `i386-knc.cc`: the distance rule above; `-fprefetch-loop-arrays` at `-O2`+ (not `-Os`),
  `min-insn-to-prefetch-ratio` and `prefetch-min-insn-to-mem-ratio` 1, from the existing
  `ix86_knc_vectorizer_params` call (no `i386-options.cc` change); `simultaneous_prefetches`
  1024 in the KNC cost table (the pass's slot count, not a hardware queue: eight streams at
  16 + 32 lines hold 384 slots). `i386.opt`: the two params.
- Two generic fixes the scans needed. Round 2 (lead, 2026-11-08) gated both on the two-level
  hook answering (`targetm.prefetch_distances` present and returning true, an own line in each
  condition; GCC 2fb2498): on every other target `__builtin_prefetch` in `ivopts` and the
  pass's grouping are exactly upstream's, and the KNC assembly of the T1 files and the M2
  kernels is byte-identical to 440d4a9.
  - The pass groups references whose addresses differ by a constant once expanded through
    their definitions (`tree-affine`). The vectorizer gives `x[i-1]`, `x[i]` and `x[i+1]`
    separate pointers, initialized before the loop as `x` plus separately computed offsets
    (at `-O3` with alignment peeling: prolog count, +1, +2), so the stencil counted four
    streams, halved its L1 distance and prefetched the same line three times.
  - `ivopts` treats the pointer of `__builtin_prefetch` as an address use
    (`USE_PTR_ADDRESS`, as for the masked load/store internal functions). As a generic use
    the prefetch IV was the cheapest to keep, so the loop pointer was anchored on the far
    prefetch and the accesses became `-2048(%rcx)`; the assembly was equivalent but the
    distances were unreadable in it.
- Stencil scans accept a displacement within 8 bytes of the line: the one prefetched x
  reference is the leading `x[i+1]`, and the loop pointer may be anchored on any of the
  three x accesses.
- Round 3 (lead changes after the card run, 2026-11-08; GCC 8c18be9): the pass's
  `version_loop_for_prefetch`, run only for the two-level target once every check has
  passed and before the loop is unrolled or prefetched. `number_of_iterations_exit` on
  the single exit gives `niter` (one less than the body count); a constant keeps the
  existing trip check, otherwise `loop_version` on `niter >= 4 x far_ahead - 1`, likely
  branch to the prefetched original, the copy untouched (KNC has no `storent` pattern, so
  no store in it was marked nontemporal either). The pass then resets SCEV and asks for
  a CFG cleanup as after unrolling. Checks at 8c18be9: T1 scans 4/4 (the stream file's
  run-time loop guards at `cmpq $126` / `jbe` to the plain copy, which has no `vprefetch`);
  torture compile unchanged at O0/O2/O2-g/O3 (`.work/_shared/S8-03/torture-after.txt`); x86
  identical on all 1962 corpus files at `-O2` and `-O2 -mavx512f`, and on the 14 compilable
  builtin-prefetch files at `-O3 -fprefetch-loop-arrays` (round 3 touches no i386 file; the
  shared i386 hunks are round 1's `i386.md` expander, `i386.cc` hook line and `i386.opt`
  params). M2 paired, `s4_masks` and `s5_ops` restaged under `.work/_shared/S8-03/`.

## S15-73: no prefetch unroll without an expected trip count (GCC s15/S15-73)

Rule (`loop_prefetch_arrays`, two-level target only): a loop is unrolled for prefetching only when
`estimated_stmt_executions_int` gives a trip count, i.e. a compile-time constant or a measured profile.
That count has already passed the four-far-distance check, so it covers the prefetch distance. A
run-time trip count is otherwise bounded only by its IV type (fannkuch: 2^31-1, `likely_max`), so the
loop keeps unroll factor 1. The pass's own ratio rule (`prefetch_mod / unroll > 4`) then drops every
reference that needs more than four iterations per line: scalar streams are not prefetched, not
versioned and not unrolled. A reference that moves about a line an iteration (vector streams) is
prefetched as before, behind `version_loop_for_prefetch`'s guard. Constant-trip loops (STREAM's)
are unchanged. `tests/t1/knc-prefetch-unbounded.c`.

Why: the unrolled copy sits behind a guard (at least 2048 iterations for an int stream) that
fannkuch's 1-10 element stack arrays never pass, yet RA allocates the whole function around it.
S15-69 window 2 (2026-11-20 11:22-11:24 EST): scalar form 1.172 of GCC 5.1.1's time with prefetching,
0.830 with `-fno-prefetch-loop-arrays`.

### Model (standard tier; reuses S15-69's, `.work/_shared/S15-69/card/README.md`)

Region: `fannkuchredux`, whole program (p = 1). Unit: one permutation, 3,628,800 at n = 10, 1 thread,
TSC ticks. GCC 5.1.1 -O2: 504 ticks/perm (S15-63).

| Term | Formula | Inputs | Source | Value/perm |
| --- | --- | --- | --- | --- |
| Spill traffic, prefetched scalar form | (stores + reloads) x 1 bundle x thread_issue_interval | 26 rbp ops/perm + 2 per flip, ~10 flips | S15-69 host asm (623 lines, 26 rbp stores); knc-machine.yaml thread_issue_interval [V] 2 cycles | ~90 |
| Same, after S15-73 | as above | asm identical to the measured `-fno-prefetch-loop-arrays` scalar arm (215 lines, `cmp` equal) | host asm 2026-11-20 | 0 extra |
| Vector forms (-O2/-O3) | rbp operands | -O2 57 -> 13 (nopf 17); -O3 62 -> 17 (nopf 19); 12 vprefetch kept on the 3 vector loops | host asm 2026-11-20 | most of nopf's gain |

T_lb: not derived (no single resource bound; the claim is a removed cost, not a roof).
T_pred: scalar form = the measured nopf arm, B/A 0.82-0.86 (same code; window drift only). -O2 1.10-1.12
and -O3 1.13-1.15 (nopf measured 1.112 and 1.142; the masked gather/scatter tails stay, S15-72).
Rejects the mechanism: scalar arm B/A > 0.90.

**Census (2026-11-20, `.work/_shared/S15-73/stage.py (outside git) census/diff`, -O2 -march=knc, every development unit's TUs).**
Same code: STREAM, zlib, Q6, PB-gemm, PB-atax, PB-cholesky, PB-jacobi-2d, PB-heat-3d (their prefetch
unrolls have constant trip counts). Changed functions: NPB-CG 4 (conj_grad_ 58 -> 22 vprefetch), NPB-MG 3
(interp_, comm3_, vranlc_), NPB-EP 1 (vranlc_), NPB-IS 1, PB-ludcmp 1 (78 -> 30), HPCG 7 (no SpMV/SymGS;
scalar Residual, Prolongation, Restriction lose theirs), SQLite 23, Q1/Q2 3, Q4 4 (dgemm_ 42 -> 26),
MilkyWay 25, WRF hot modules 39. Vector loops keep their prefetches. References with 2-4 iterations
per line (for example 24-byte vec3 steps) are now prefetched every iteration instead of once per
unrolled body, which the pass's ratio rule (`PREFETCH_MOD_TO_UNROLL_FACTOR_RATIO` 4) allows.
Most removed copies sat behind guards no run reaches (1024 iterations of a double stream, 2048 of an
int stream: CSR rows, MG planes of 130-258, HPCG's 27-entry rows).

**ICE sweep, partial (2026-11-20, GCC ac041129100, `tools/torture_compile.py --level O2 --level O3 --jobs 8`).**
The run started at 13:54 EST and hung at 14:07 EST: nothing compiled after that, and the lead killed it. An
earlier attempt that day hung in the same way, on Cygwin process-lock errors. Both hangs overlapped other heavy
Cygwin work. Partial result: 22 failure logs per level, 0 ICE, each one a compile failure that
`tests/baseline/gcc16-torture-compile.txt` already lists. The 13 baseline compile-failure files pr100305,
pr106433, pr108237, pr108892, pr39928-1, pr89235, pr92618, pr97576, pr99647, vector-1, vector-2, vector-3
and vector-dup-1 have no log, so the run is incomplete. The rerun, with `--jobs 4`, waits for the lead's go.

**Card A/B (lead, 2026-11-20 13:11-15:20 EST, all exact; captures in `.work/_shared/S15-73/card/out/`).**
fannkuch, B/A against GCC 5.1.1: scalar 0.830 (predicted 0.82-0.86), -O2 1.109, -O3 1.119. Development units,
B/A ticket against base: MG 0.999, CG 0.996, HPCG 1.002, MilkyWay 1.000, Q4 0.990, Q1 1.007, IS 1.013,
SQLite 1.018, EP 1.051, ludcmp 1.210. ludcmp and EP reject the "dead copies only" prediction, and IS and SQLite
are just above it.

Why ludcmp, EP and CG moved (host asm, base 70a145d against ac04112, census `main`/`vranlc_`/`conj_grad_`):

- **PB-ludcmp, 1.21.** The hot loops are the strict-FP `k` reductions `w -= A[i][k] * A[k][j]`: x87 scalar, with
  a run-time trip count of j or i, up to N = 512. Base: the row reference (8-byte step, `prefetch_mod` 8) set
  unroll factor 8, and the guard was only 4 iterations, because the column reference's 4096-byte step makes both
  distances 1 iteration. The prefetched copy therefore ran. Its body issued 8 `vprefetch1` + 8 `vprefetch0` for the
  column lines of k+1..k+8 back to back, so up to 8 column lines (each on its own 4 KiB page) were in flight.
  Now: unroll 1, the row reference is dropped, and the column reference keeps one `vprefetch1`/`vprefetch0` pair a
  single iteration ahead. Each iteration then waits for its column line. The loss is the prefetch distance for
  steps of a line or more, which the 8x unroll had supplied by accident; the row stream's lost prefetch is not it,
  since that row is L1-resident. A fix keeps such references a few iterations ahead without unrolling. That is a
  distance change, which the S12-13 note sends to measurement on workloads (G04/G08).
- **NPB-EP, 1.05.** `vranlc_` (n = 131072 per call) is a serial integer LCG (`imulq`, `andq`) with an x87
  convert and a store to a 1 MiB array, `x(i)`. Base: unrolled 8x behind a guard of at least 1023 iterations, which
  ran. That is about 6.5 instructions an element plus one `vprefetch1`/`vprefetch0` pair per 8 elements on the
  store stream. Now: the plain loop, about 10 instructions an element (`fld %st(0)` copy, pointer
  increment, compare and branch each iteration), and no store-stream prefetch. Both changes cost time. Which one
  dominates is not measured.
- **NPB-CG.** The first window timed out because of a staging error: `stage.py` has no launch time for NPB-CG,
  used a 30 s guess, and so got `--timeout 570`. The 15:20 rerun gives 0.996, exact, but noisy (A 29.7-54.8 s).
  `conj_grad_` lost 36 of its 58 prefetches, from loops whose 1024-iteration guards the class A rows never reach.

**ICE sweep, complete (2026-11-20 15:30-15:50 EST, GCC ac041129100, `--level O2 --level O3 --jobs 4`).**
2003 files per level: pass 1981, ICE 0, hang 0, slow 0, compiler error 20, user inline asm rejected 2. All 20
compiler errors are in the 33 that `tests/baseline/gcc16-torture-compile.txt` lists. Clean. This replaces the
partial result above.

**Round 2 (lead 2026-11-20 15:50 EST; GCC a340b3db7df).** The unroll and the distance are now separate.
`--param=prefetch-unknown-trip-unroll=N` (params.opt, default 1, range 1-64) caps the prefetch unroll of a
loop without an expected trip count. A stream that steps more than a line in such a loop keeps the
latency-derived distance (`prefetch-latency` 360 / loop time). For the ludcmp-like `column_sum` that is
30 iterations instead of 1. Trip checks and guards stay on the target's far distance, so the guard is still
4 iterations there. Host facts: fannkuch scalar and -O2 code is the same at caps 1 and 2 as round 1 (with
`int`, mod 16 / 2 > 4, so the reference is dropped). Cap 4 unrolls 4x and prefetches again (scalar arm: 29 rbp
operands against 4). S12-30's sparse_rows gets 0 / 2 / 4 stream prefetches at caps 1 / 2 / 4, so its original
check passes at cap 2 or above. STREAM's asm equals the base census at every cap.
Card arms: `.work/_shared/S15-73/card-cap/README.md` (15 jobs, about 63 min).
Card note (lead): since the 15:03 EST ECC reboot the card runs at base clock (Turbo off). Both arms of every
round-2 job run in that state, so each B/A holds, but absolute times are not comparable with round 1.
Cap choice rule (lead): fannkuch scalar near 0.83, and ludcmp and EP within 1% of base. S12-30's original
check passing at cap 2 or 4 counts in favour of those caps.

**Round 2 card A/B (lead, 2026-11-20 17:11-17:55 EST, ECC off, base clock, all exact; `.work/_shared/S15-73/card-cap/out/`).**
B/A; fannkuch against GCC 5.1.1 -O2, development units against base 70a145d (16x unroll, 1-iteration wide distance).
A dash means the same code as cap 1 (not rerun).

| Unit | cap 1 | cap 2 | cap 4 | Rule |
| --- | ---: | ---: | ---: | --- |
| fannkuch scalar | 0.830 | 0.830 (= cap 1) | 1.101 | near 0.83 |
| fannkuch -O2 | 1.109 | 1.109 (= cap 1) | 1.142 | better than 1.11 |
| PB-ludcmp | 0.947 | 0.936 | 0.890 | within 1% of base |
| NPB-EP | 1.051 | 1.012 | 1.002 | within 1% of base |
| NPB-IS | 1.014 | 1.014 (= cap 1) | 1.009 | not worse than 1-2% |
| SQLite | 1.021 | 1.018 | 1.002 | not worse than 1-2% |
| S12-30 original check | fails | passes | passes | counts for 2 and 4 |

Choice: cap 2, the KNC default (`i386-knc.cc`, GCC 3bdfb70d57e). Cap 4 is the best result on every development
unit, but its 4x unrolled copies bring back fannkuch's spills (1.101). Cap 1 leaves EP 5% slower. At cap 2, EP
is 1.2% slower, 0.2 points outside the 1% band, and IS and SQLite are 1.4% and 1.8% slower, inside 1-2%. The
latency distance makes ludcmp faster than base at every cap (0.89-0.95).
Checks at 3bdfb70d57e: full T1 passes (465 log lines), including S12-30's original switch-off check and
`knc-prefetch-unbounded.c`. The prefix gcc-knc-16.2.0-2 still holds a340b3db7df (default 1). x86 and the ICE
sweep go to the lead.
Lead decision (2026-11-20): cap 2 accepted. Known small cost: NPB-EP is 1.2% slower than base (`vranlc_`
unrolled 2x instead of 8x).
ICE sweep at 3bdfb70d57e (2026-11-20 22:06-22:21 EST, `--jobs 4`): O2 and O3 each pass 1981, ICE 0, hang 0,
compiler error 20 (all in the baseline), user inline asm rejected 2. Clean. x86 identity: clean (lead).
Rebased on knc (S15-74 merged) as GCC 9c37dfaff4c. That build passes the full T1 suite. The x86 run and the
ICE sweep ran on 3bdfb70d57e, the same S15-73 change before the rebase.
The staging tool lives outside git at `.work/_shared/S15-73/stage.py`. The rebase onto knc only adds S15-74's
switch-index change, which does not touch the prefetch pass, so the x86 and ICE sweep results on 3bdfb70d57e
still hold.
