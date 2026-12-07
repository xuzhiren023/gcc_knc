# S15-10: loop-nest transformations on KNC (census, model, go/no-go)

**Conclusion.** The installed compiler (gcc-knc-16.2.0-4, knc 04233740366) performs no interchange, no tiling
and no fusion on any profiled dense nest of the development units, at -O2 or -O3. Loop distribution fires only
to turn zeroing loops into `memset`. Unroll-and-jam fires only at -O3, in WRF (advect_scalar_pd, MYNN DMP_mf),
and the M5 WRF build uses -O2. **Graphite is unavailable: both installed compilers are configured
`--without-isl`.** On PolyBench the blocker for interchange and unroll-and-jam is legality, not cost.
The arrays come from an opaque allocator, so dependence analysis fails ("dependence analysis failed",
`scev_not_known`). The vectorizer versions loops for aliasing; linterchange and unroll-and-jam do not.
Card A/B (S15-10 jobs, 7120, one thread; `.work/_state/s15-10-card/`) of hand-transformed nests, exact per-element
order, max_rel_diff <= 4e-15: ludcmp factorization ikj 22.97x, PolyBench input build r-s-t 6.19x, jacobi-2d
skewed fusion 1.391x, heat-3d 1.063x, gemm k-blocking 1.046x, atax unroll-and-jam 1.025x. Real work reaches the
5% whole-program gate in only one program per transformation: ludcmp for interchange (+57%) and jacobi-2d for
fusion (+29%). **All four transformations are no-go under the two-program gate.** Graphite builds are ticket S15-15.

Sources: profiles in m4-baseline.md (S11-15 card PC samples, an older compiler at -O2: the PB and CG regions;
MG OpenMP function shares, unqualified). WRF shares are PhiWeather's routine critical-path shares from their
build, as quoted on S12-26, not ours. Opt-info: `python tools/s15_10_census.py`, summary at
`.work/_shared/S15-10/census/summary.txt` (outside git). Machine values: knc-machine.yaml
(L1 32 KiB, L2 512 KiB, 64 DTLB entries x 4 KiB; memory 19.48 and L2 5.96 TSC ticks per line at four threads,
which bounds one thread from below only conditionally; x87 add latency 3.02 ticks; one bundle per 2 cycles per
thread).

## Census

Verdicts: applies = legal and modelled to gain; legal, no gain; illegal; n/a = the nest has no such shape.
GCC columns give the opt-info events at that nest (vec = loop vectorized, dist = distributed into memset;
"dep fail" = linterchange/unroll-and-jam dependence analysis failed). Gains are modelled regional speedups (s)
with the whole-program effect 1/(1-p+p/s); the card A/B checks the PB ones.

| Unit | Region | Share | Nest | Interchange | Unroll-and-jam | Distribution/fusion | Tiling | GCC -O2 | GCC -O3 | Modelled gain |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PB-gemm | vector GEMM inner loop | 84.26 | gemm.c:92-94 i-k-j, j contiguous | legal, no gain (already stride-1) | applies (k by 2 halves C load/store; dep fail) | n/a | applies (k-block 64: B from L2 instead of memory) | vec j | vec j, dep fail | tiling s 1.6-3x, whole 1.5-2.3x; u&j s <= 1.2 |
| PB-gemm | GEMM setup/outer/scalar path | 1.54 | gemm.c:90-91 beta scaling, x87-vector bridge | n/a | n/a | n/a | n/a | vec | vec | none (scaling is 1/512 of the work) |
| PB-atax | matrix initialization | 77.42 | atax.c:34-37 init, x87 divide per element | n/a | n/a | n/a | n/a | vec | vec | none: divide bound (init code) |
| PB-atax | strict reduction | 16.13 | atax.c:79-80 tmp[i] reduction, scalar x87 | n/a | applies (i by 2: two chains, one x load) | illegal (fusion with update: needs final tmp[i]) | n/a | not vec (strict FP) | not vec | u&j s 1.0-1.3 on 21.5%: whole <= 1.05x |
| PB-atax | vector update | 5.38 | atax.c:81-82 y update | n/a | applies (halves y traffic) | illegal (see above) | n/a | vec | vec | inside the row above |
| PB-cholesky | matrix initialization | 96.38 | cholesky.c:47-50 t-r-s, A[s][t] 4 KiB stride | applies (r-s-t keeps the t order of each B[r][s]; dep fail) | n/a | applies (zeroing loop to memset, done by GCC) | n/a | dist only | dist only, dep fail | s 10-20x; init code, no gate credit |
| PB-cholesky | factorization reduction | 2.97 | cholesky.c:93-101 k inner, rows contiguous | legal, no gain | n/a (triangular) | n/a | n/a | not vec (strict FP) | not vec | none |
| PB-ludcmp | matrix initialization | 60.65 | ludcmp.c:59-62 same t-r-s nest | applies (as cholesky) | n/a | applies (zeroing loop to memset, done by GCC) | n/a | dist only | dist only, dep fail | s 10-20x; whole 2.2x; init code |
| PB-ludcmp | factorization reduction A | 19.48 | ludcmp.c:106-111 ijk, A[k][j] column | applies (ikj row form: same order per element; triangular, imperfect) | n/a | n/a | n/a | not vec | not vec (inner count not invariant) | A+B s 15-40x on 37.8%: whole 1.55-1.6x |
| PB-ludcmp | factorization reduction B | 18.34 | ludcmp.c:113-118 ijk, A[k][j] column | applies (as A) | n/a | n/a | n/a | not vec | not vec | with A above |
| PB-jacobi-2d | unrolled stencil A | 42.65 | jacobi-2d.c:76 B sweep | legal, no gain | n/a | applies (fuse with A sweep, one-row skew) | applies (time skewing; graphite only) | vec | vec | fusion: memory 12 to 8 MiB/step, s 1.1-1.5, whole 1.08-1.37x |
| PB-jacobi-2d | unrolled stencil B | 38.24 | jacobi-2d.c:79 A sweep | legal, no gain | n/a | applies (as A) | applies (as A) | vec | vec | with A above |
| PB-heat-3d | stencil A | 26.53 | heat-3d.c:75 B sweep, 64^3 | legal, no gain | n/a | applies (one-plane skew) | applies (time skewing) | vec | vec | s 1.0-1.5 (bound not established), whole <= 1.27x |
| PB-heat-3d | stencil B | 36.73 | heat-3d.c:85 A sweep | legal, no gain | n/a | applies (as A) | applies | vec | vec | with A above |
| NPB-CG | indexed reduction | 84.24 | cg.f90:521-526 row loop, k gather | n/a (non-rectangular) | applies (2 rows: hides load-use; non-rectangular, not GCC's u&j) | n/a | n/a | no event | no event | s 1.3-1.8 if load-use dominates; not a GCC nest pass |
| NPB-CG | sparse setup search | 7.02 | cg.f90 sparse_ search | n/a | n/a | n/a | n/a | no event | no event | none (search loop, setup) |
| NPB-MG | resid_ | 23.08 | mg.f90:607-626 i3-i2-i1, i1 contiguous, u1/u2 temps | legal, no gain | n/a | illegal (2nd i1 loop reads u1(i1+1)) | applies (i2 block: 3 planes of u in L2; plane is 532 KiB) | vec both i1 loops | vec both | memory 48 to 32 B/point: s <= 1.5 on OpenMP panel only |
| NPB-MG | rprj3_ | 11.54 | mg.f90:650-738 restriction | legal, no gain | n/a | illegal (temps) | applies (as resid) | vec | vec | s <= 1.3 |
| NPB-MG | psinv_ | 8.97 | mg.f90:508-574 smoother | legal, no gain | n/a | illegal (temps) | applies (as resid) | vec both i1 loops | vec both | s <= 1.5 |
| WRF | mp_thompson | 5.81 | module_mp_thompson.f90:1476-4017, one column per call, k loops with dependent chains | n/a (1-D k loops) | n/a | applies (4 zeroing loops to memset, done by GCC) | n/a | vec 15, dist 4 | vec 26, dist 4 | none (math and chains, S12-26) |
| WRF | advect_scalar_pd | 2.54 | module_advect_em.f90:5963-7777, j-k-i flux nests, i contiguous | legal, no gain (i already inner) | applies (-O3 jams 4 nests; M5 builds -O2) | legal, no gain (dist 6 to memset) | n/a (WRF tiles itself, 5x3 per rank) | vec 44, dist 6 | vec 44, dist 6, u&j 4 | not modelled; at most 2.5% of WRF |
| WRF | mynnedmf | 2.27 | module_bl_mynnedmf.f90:157-1063, column k loops; callee DMP_mf ip-k | n/a (column) | applies (-O3 jams 9 ip-k nests in DMP_mf) | applies (110 zeroing loops to memset, done by GCC) | n/a | vec 18, dist 110 | vec 19, dist 112; DMP_mf u&j 9 | not modelled; at most 2.3% |
| WRF | rk_update_scalar | 2.00 | module_em.f90:1587-1799, j-k-i streaming updates | legal, no gain | n/a | legal, no gain | n/a (WRF tiles) | vec 9, dist 2 | vec 9, dist 2 | none |
| WRF | advance_uv | 1.76 | module_small_step_em.f90:654-967, j-k-i, i contiguous | legal, no gain | n/a | legal, no gain | n/a (WRF tiles) | vec 16, dist 2 | vec 16, dist 2 | none |

## Model

Model (standard tier). Hardware: 7120 (S11-15 runs, one worker); compiler of record for T_meas: the S11-15 build,
older than knc 04233740366, so T_meas is the reference only until the A/B runs. Unit: seconds per kernel region.
Uncertainty: memory terms use four-thread throughput, so one-thread T_lb is conditional (a floor only if one
thread streams no faster than four do).

| Term | Formula | Inputs | Value (s) |
| --- | --- | --- | --- |
| ludcmp ref issue | 67.1 M iterations x 4 x87 ops x 2 cycles / 1.238 GHz | N^3/2 iterations; thread_issue_interval | 0.43 |
| ludcmp new memory | rows k<i re-read: N^3/2 x 8 B / 64 x 19.48 ticks | memory_effective_load_reciprocal_throughput [R] | 0.13 |
| ludcmp new issue | 8.4 M vector iterations x about 5 bundles x 2 cycles | counted from the form, not yet from .s | 0.07 |
| gemm ref memory | B 2 MiB per row of C: 16.8 M lines x 19.48 ticks | same key | 0.27 |
| gemm new L2 | 16.8 M lines x 5.96 ticks | l2_effective_load_reciprocal_throughput [R] | 0.08 |
| gemm issue | 16.8 M vector FMAs x about 6 bundles x 2 cycles | m4 code properties (63-byte loop) | 0.16 |
| init ref | 134 M iterations, each a new page (512 pages vs 64 DTLB) | small_page_dtlb_entries [R] | latency term, unknown per miss |
| init new issue | 134 M x 6-8 cycles (x87 chain 3.02 ticks, issue bound) | x87_dependency [R] | 0.65-0.87 |
| jacobi ref memory | 100 x 12 MiB / 64 x 19.48 ticks | traffic counted from the sweeps | 0.31 |
| jacobi fused memory | 100 x 8 MiB / 64 x 19.48 ticks | same | 0.21 |

T_lb (conditional): ludcmp new 0.13 s, gemm new 0.16 s, jacobi fused 0.21 s, init new 0.65 s.
T_meas (S11-15 profile x user seconds): ludcmp kernel 6.65 s, gemm 0.72 s, jacobi 0.56 s, heat 0.32 s,
cholesky init 11.99 s. T_lb/T_meas of the references: gemm 0.37 (memory 0.27 s / 0.72 s), jacobi 0.55 (0.31 s / 0.56 s),
ludcmp 0.07 (issue 0.43 s / 6.65 s). The ludcmp and init references are far above any throughput term, so
latency dominates: the column walk takes a DTLB miss on every iteration. That diagnosis is what the A/B tests.
Measured (card, one thread, medians of 3; region seconds ref -> new, speedup, whole-program 1/(1-p+p/s)):

| Pair | Predicted s | Measured | Whole program | Model verdict |
| --- | --- | --- | --- | --- |
| lu (ludcmp ikj) | 15-40x | 7.198 -> 0.313 s, 22.97x | ludcmp +57% (p 0.378) | confirmed; new is 2.4x T_lb 0.13 s |
| init (r-s-t) | 10-20x | 11.50 -> 1.857 s, 6.19x | init only, no credit | diagnosis confirmed (>= 5x); new 1.5-3x slower than the issue model |
| jacobi (fused) | 1.1-1.5x | 0.566 -> 0.407 s, 1.391x | jacobi-2d +29% (p 0.809) | confirmed; new is 1.9x T_lb 0.21 s |
| heat (fused) | 1.0-1.5x | 0.424 -> 0.399 s, 1.063x | heat-3d +3.9% (p 0.633) | in range; not memory bound |
| gemm (k-block) | 1.6-3x | 0.767 -> 0.734 s, 1.046x | gemm +3.9% (p 0.858) | rejected, see below |
| atax (u&j 2) | 1.0-1.3x | 0.209 -> 0.204 s, 1.025x | atax +0.5% (p 0.215) | in range |

**gemm.** The new variant was not full tiling. It blocked only k, by 64 rows of B (256 KiB), so B comes from L2
instead of memory. It did not block i or j for L1 and did no register tiling. The model was wrong because it took
the four-thread memory throughput as the reference's cost. On one thread, the L2 streamer already prefetches B,
so moving B into L2 removes little. The term that remains is the in-order load-use stall on each new B line from
L2, once per 8-FMA iteration. That gives 16.8 M x (24.4 ticks L2 latency + about 20 cycles issue) = 0.60 s,
against 0.73 s measured for both variants (prediction/measured 0.82). The lever is L1 blocking (a C strip and a
B tile under 32 KiB), vprefetch0, or more threads per core. L2 blocking is not. Full tiling is untested here and
would come from graphite (S15-15).

## Decision

| Transformation | Verdict | Reason |
| --- | --- | --- |
| interchange | no-go | Real work in one program only (ludcmp +57%); the 6.19x input build is init code. The ludcmp nest is triangular and imperfect: GCC's linterchange cannot do it even when aliasing is proven (checked with restrict: no event). |
| unroll-and-jam | no-go | atax measured +0.5%; CG rows are non-rectangular; -O3 fires only in WRF, which builds at -O2. |
| distribution/fusion | no-go | One program above 5% (jacobi-2d +29%); heat-3d +3.9%. GCC has no fusion pass; skewed fusion needs graphite (S15-15). |
| tiling | no-go | gemm +3.9% with L2 k-blocking; L1/register tiling unmeasured; needs graphite (S15-15). MG plane tiling is OpenMP-panel only. |

graphite: not available. Both prefixes report `--without-isl`, and `-floop-nest-optimize` gives "sorry,
unimplemented". The isl build is ticket S15-15: one slot, isl-0.24 (the version `contrib/download_prerequisites`
names) in-tree or through `--with-isl=<prefix>`, `--without-isl` dropped at tools/toolchain.py:75 for that slot only,
about 45 min for all-gcc (gcc-16-timing.md) plus about 10 min for isl. Then rerun this census with
`-floop-nest-optimize` and the A/B pairs, jacobi-2d and heat-3d fusion and gemm tiling first.

**Candidate (no ticket): runtime alias checks for linterchange and unroll-and-jam.** The vectorizer versions
these PolyBench loops for aliasing; the two nest passes give up instead. With aliasing proven (restrict, host
compile at -O3), linterchange fires on the input-build nest, moving t one level in (r-t-s, inner stride still
4 KiB), and unroll-and-jam fires on gemm's k-j pair. Neither fires on the ludcmp factorization. So this candidate
does not reach the measured ludcmp gain (7.198 -> 0.313 s, 22.97x, +57% whole program, p 0.378). That gain needs
a triangular, imperfect interchange (graphite with isl, S15-15). It is a middle-end change, not an ADR-0006 hook.
