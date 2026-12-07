# GCC-KNC consultant packet, 2026-12-02

This packet answers the request for the repository revision, the December 1 status and the 60-program table. Numbers come from files in the project repository, except the per-program gate table in section 4, which comes from the
lead's scoring of the raw gate captures (`.work/_shared/S16-68/card/out/`, not a committed document; headline figures are in `work/tickets/S16-69.md`). Paths are relative to the repository root. Held-out evaluation
units are left out everywhere.

## 1. Status

The Milestone B gate (ticket S16-69) **failed** on 2026-12-01, scored at compiler `9ae82a06f52`. The gate tests an
experimental adaptive autoparallelization mode (arm F) that picks the worker count per loop at run time. On small
inputs F ran at 0.56x of serial (geomean), mostly because of a fixed cost of about 30 ms paid even when every loop stays
serial. On large inputs F reached 1.41x (geomean); HPCG-large reached 6.9x. On population B (8 frozen large programs)
F reached 1.16x against a 1.5x indicator, while a fixed-team oracle reached 1.93x and bare `-ftree-parallelize-loops`
reached 1.58x. All 1,512 timed launches were exact. The adaptive mode therefore stays out of `-mphinix`.

The gate compiler `9ae82a06f52` is a commit on the S16-68 branch and already contains S16-68's estimated-work
admission guard. S16-68 is merged (2026-12-01 23:05 EST, merge `4baa063d400`); three changes came after the
gate: the serial-path rounding fix (exactness, d1ebe2e313b), the integration with S16-112's integer-sum outlining (d7f61ac23f8) and the review fix that sends unknown work back to the ICV team (6eee37ee7bc). The
remaining fixes are not merged: S16-140, S16-141 and S16-143 (no runtime cost on a declined loop, pricing for CSR-row
and sibling-loop work, lazy runtime start) are in implementation; S16-144 (reporting cost) is queued. The gate reruns
on one head: a pre-gate with arms C, F and the old F binaries, then the full gate.

The new sprint S17B (`docs/sprints/SPRINT-17B.md`) adds 12 non-scientific programs to the corpus, builds a per-loop
ledger of why each loop is or is not vectorized or parallelized, attributes execution time to those loops, and then
implements the off-the-shelf autoparallelization mechanisms (from ICC, SUIF, Polly, LLVM) that rank highest. Its
Wave 0 analysis already runs beside Milestone C (no GCC slot): S16-147 (refusal taxonomy) and S16-148 (loop ledger) in
implementation, S16-128 (literature gap matrix) and S16-185 (repeated-computation screen) done, S16-186 (its second
part) in review, S16-184 (small loops side by side) blocked on the S16-148 ledger and S16-149 seconds. Mechanism work
follows Milestone C. Its mandatory rows are:
no open wrong code, no small-input loss above 5%, no large-input regression above 5%, and x86 identity on every batch.
Its end-to-end indicator is a geomean of at least 1.15x against the S17B entry compiler.

## 2. Repository and revisions

| Item | Value |
|---|---|
| Project repository, `main` head | `d652b88305c347c6d41c4a8d9992f07d126cd9b6` (2026-12-02 02:09 EST) |
| GCC fork, branch `knc` head | `bad1a360bbf6c48b04ae2b8fc703df92f3337364` (2026-12-02 02:07 EST, merge of S16-119) |
| S16-68 merge on `knc` | `4baa063d40040b29f7b03593368828fa0756df5a` (2026-12-01 23:05 EST) |
| Compiler scored at the Milestone B gate | `9ae82a06f52`, a commit on branch `s17/S16-68` that already has the estimated-work admission guard; S16-68's rounding fix and ICV-team review fix came after it |
| Frozen census base for execution-time shares | `7fabe5e308c` |
| Last public revision of the GCC fork | `8c8cd85ee61` (S12-38, 2026-11-17); public repos carry the `m4` tag |

- **Neither head is public.** Local `main` is 2,932 commits ahead of its public remote. Local `knc` is 290 commits
  ahead of its public remote.
- Sharing these revisions needs a push by the project owner. **Whether and how to share the source is the owner's
  decision.** This packet does not include repository URLs.
- The scored results below can be checked against the cited files once the owner shares the revisions.

## 3. Integrated mechanisms

"Merged" means merged to `knc` and approved (ticket state `done`). Times are EST.

**How mechanisms are switched on (checked in the code at the `knc` head):**
- `-mphinix` expands to `-O3`, `-march/-mtune=knc`, `-fprefetch-loop-arrays`, `-munroll-only-small-loops`,
  `-malign-data=cacheline`, `-fno-math-errno` and a region-report switch (`gcc/config/i386/linux-k1om.h` lines
  101-127). It includes **no** `-ftree-parallelize-loops` and **no** `-fopenmp` (S16-82).
- `-mknc-adaptive-autopar` is off by default and documented as experimental (`gcc/config/i386/i386.opt:1408`). Per-loop
  worker selection is active only with this flag plus bare `-ftree-parallelize-loops`.
- `-floop-column-walk` (S15-117) is on at `-O3 -march=knc`, so it is also on under `-mphinix`.
- Note: the S15-88 approval note says bare `-ftree-parallelize-loops` picks each loop's worker count. The code and
  `docs/research/s15-88-adaptive-workers.md:40` say it needs `-mknc-adaptive-autopar` as well. The code is correct.

### 3.1 Autoparallelization in the compiler (parloops)

| Ticket | Merged | What it does | Switched on by | Measured effect (source) |
|---|---|---|---|---|
| S15-93 | 2026-11-23 | Loops refused only for possible pointer aliasing get a run-time disjoint-range guard, serial loop as fallback | `-ftree-parallelize-loops` | PB-cholesky 15.4x, jacobi-2d 3.1x, ludcmp 2.7x at 60 threads, byte-identical; tramp3d -5.7% on short loops (`docs/research/s15-93-parloops-alias-guard.md`) |
| S15-96 | 2026-11-23 | Row loops whose only indirect accesses are reads, exact 80-bit carry across the fork | `-ftree-parallelize-loops` | NPB-CG 7.0x whole program at 60 threads (4.30 s vs fastest serial 30.23 s, 7.03x), exact (`docs/research/s15-96-gather-read.md`) |
| S16-12 | 2026-11-28 | Autopar regions inside an active OpenMP team take the serial copy | `-ftree-parallelize-loops` | Exact; code size +0.66% (`docs/research/s16-12-autopar-nesting.md`) |
| S16-95 | 2026-11-30 | Worker chunks of whole vector iterations, so results match at every worker count (wrong-code fix) | All KNC autopar | Exact at 1-240 workers; MG class A byte-identical at 15 and 240 (`docs/research/s16-95-parloops-fp-tail.md`) |
| S16-72 | 2026-11-30 | Private per-worker copies of NPB-MG's scratch rows | `-ftree-parallelize-loops` | MG 3.12x whole program (combined kernel speedup 16.81x), bit-identical; fires on no other program; census share 1.137% (`docs/research/s16-72-mg-scratch.md`) |
| S16-73 | 2026-11-30 | Proves output rows disjoint from indirect inputs (SpMV shape), run-time row guard, serial fallback | `-ftree-parallelize-loops` | HPCG 104^3 exact and VALID at 3/15/60 workers; SpMV 14.5x; whole program 1.41x; census share 15.571% (`docs/research/s16-73-spmv.md`) |
| S16-118 | 2026-12-01 | Wrong-code fix inherited from upstream: flattened `c[i*n+j]` nests whose inner extent can exceed the row stride get a run-time extent <= stride guard | All KNC autopar | 14 cases byte-exact at 60 and 240 workers; all 12 census locations that rely on it kept (`work/tickets/S16-118.md`) |
| S16-112 | 2026-12-01 | Integer reductions: conditional counts and sums, signed sums in the unsigned type, memory accumulators behind an alias guard | `-ftree-parallelize-loops` | Exact; six small-input ratios 0.95-1.01. No application speedup measured. FP fast-math forms (S16-124/125) and histograms (S16-123) are not merged |
| S16-108 | 2026-12-01 | Recognizes HPCG in-place CSR Gauss-Seidel sweep pairs and calls the S16-107 level-scheduling runtime | `-ftree-parallelize-loops` | SYMGS 7.84x; whole HPCG 2.47x alone and 7.74x with the S16-73/S16-101 SpMV work (approved as 7.7x), every vector bit-equal, VALID. Fires only on HPCG (`work/tickets/S16-108.md`) |
| S15-117 | 2026-11-27 | Order-preserving interchange of column-walk nests behind an overlap guard (single-thread) | Default at `-O3 -march=knc` and `-mphinix` | PB-cholesky 2.78x, ludcmp 1.76x on one worker, byte-identical (`docs/research/s15-117.md`) |

### 3.2 Adaptive worker selection (experimental, behind `-mknc-adaptive-autopar`)

| Ticket | Merged | What it does | Measured effect (source) |
|---|---|---|---|
| S15-88 | 2026-11-30 | Run-time worker count per loop from card-calibrated data | Large inputs 1.451x geomean vs serial, small 0.558x, regret median 35.6% (`docs/research/s15-88-adaptive-workers.md`) |
| S16-100 | 2026-11-30 | Region timing includes row-guard inspection time | Reporting only |
| S16-101 | 2026-12-01 | Row-guard inspection uses the selected compute team | HPCG SpMV 210.0 to 5.32 s (39.5x); whole program 706.6 to 493.2 s (1.433x), exact (`work/tickets/S16-101.md`) |
| S16-102 | 2026-12-01 | Selector prices serial and 1-4 threads per core; default 2 per core | HPCG exact, SpMV unchanged; N=1000 keeps 30 workers, 12.4% faster than 120 (`docs/research/s16-102-selector.md`) |
| S16-103 | 2026-12-01 | Dense 15- and 30-core placements | Exact; HPCG unchanged |
| S16-68 | 2026-12-01 | Admits loops by estimated work instead of an iteration count; decision reused for repeated regions; reporting-path rounding fix; unknown work uses the ICV team | Exact (full-card replay 22/22, `work/tickets/S16-68.md`). The guard itself was in the gate compiler `9ae82a06f52`; the rounding and ICV-team fixes are not yet gate-timed (`docs/research/s16-68-work-guard.md`) |

### 3.3 KNC OpenMP runtime (libgomp; on for any OpenMP or autopar binary)

| Ticket | Merged | What it does | Measured effect (source) |
|---|---|---|---|
| S9-06..S9-12 | 2026-11-10 | KNC libgomp build, spread affinity, spin delay, padding, static default, card-aware start-up | Milestone M3 accepted 2026-11-11 (`docs/research/m3-result.md`) |
| S9-25 | 2026-11-11 | Flat barrier is the default | Per-core barrier was 1.5-2.5x slower |
| S13-02 | 2026-11-18 | `GOMP_KNC_THREADS_PER_CORE=1-4`, default 4 | 16-33% faster at 2 per core for short or memory-bound programs; about -10% for HPCG/MilkyWay (`docs/research/s13-02-phase2.md`) |
| S15-17 | 2026-11-19 | Fork/join, guided-schedule and spin costs | Empty region at 240 threads 321 to 146 us; guided 11.9 to 0.19 ms (`work/tickets/S15-17.md`); NPB-MG 15% faster (`docs/research/s15-17-libgomp-costs.md`) |
| S15-20 | 2026-11-19 | Surplus threads stay parked when a team shrinks | 60 to 240 threads 80 to 0.5 ms; MG replay 11.6 to 0.96 s (`docs/research/s15-20-parked-threads.md`) |
| S15-60 | 2026-11-19 | Threadprivate values persist across team resizes (bug also upstream) | 8/8 card checks |
| S15-86 | 2026-11-21 | Spread/threads per-region cost | 1.7-7.2 ms down to 37 us at 60 threads, 118 us at 240 |
| S15-94 | 2026-11-22 | Lazy libgomp init | Start-up 26.3 to 0.86 ms (`docs/research/s15-94-start-cost.md`) |
| S16-104 | 2026-12-01 | k-th thread of a core place binds to that core's k-th CPU | Removes 10-40 ms stalls; ready forks <= 0.37 ms at 2-4 per core |
| S16-107 | 2026-12-01 | Level-scheduling runtime for sparse sweeps (`GOMP_knc_sweep`) | Nine-case fixture exact; used by S16-108 |

### 3.4 Vectorization and memory

| Ticket | Merged | What it does | Switched on by | Measured effect |
|---|---|---|---|---|
| S3-07, S4-05, S5-06..S5-16, S6-05 | 2026-11-03..06 | IMCI auto-vectorization on zmm: masked epilogues, permutes, gather/scatter, reductions, conversions, cost model | Default `-O2 -march=knc` | Milestone M2 accepted 2026-11-07 (`docs/research/m2-result.md`) |
| S8-02 | 2026-11-08 | Page-safe masked short loops and tails | Default | mat8 3.4x, short loops up to 1.8x, stencils 4-6%; 1-3-element unaligned tails 1.2-1.3x slower |
| S8-03, S8-13 | 2026-11-08/09 | Two-level software prefetch; streaming stores | Default `-O2+` | L2-sized streams 11-21% faster; streaming stores about 30% faster beyond L2 |
| S8-09 | 2026-11-10 | KNC `-O2` vectorizer defaults | Default `-O2` | Corpus loops vectorized at `-O2`: 17 to 64 |
| S8-16, S8-22 | 2026-11-10 | `-mphinix`; no `-O3` flattening or alignment peel into x87 | `-mphinix` / default | Fixes `-mphinix` losses of 12.9x (mat16) and 1.27x (short loops) |
| S10-03, S10-07, S10-08, S15-122 | 2026-11-11..24 | Vector math library bound to the vectorizer | Needs `-fno-math-errno` | 1 ULP limit except double erf (1.05 ULP) and erfc (1.75 ULP), the upstream bounds (S10-08); card results within 1 ULP of scalar libm except where the card glibc 2.21 scalar powf (float) is wrong (S10-03; double pow agreed within 1 ULP); no program gain yet |
| S10-09 | 2026-11-12 | V8DF division and square root, correctly rounded | Default | 268M operands each, on the card |
| S12-30 | 2026-11-19 | Bounded indirect prefetch for CSR loops | Default `-O2+` | NPB-CG about 5% faster; HPCG unchanged (`docs/research/s12-30-phase1.md`) |
| S14-01 | 2026-11-18 | 16- and 32-byte generic vectors compile to IMCI | Default | Generic-vector SIMD code paths compile for KNC |
| S15-05, S15-19 | 2026-11-19 | `declare simd` clones for KNC | `-fopenmp` / `-fopenmp-simd` | Bit-exact on the card |
| S15-66 | 2026-11-20 | Copy/fill loops stay vectorized instead of calling memcpy | Default | STREAM copy 0.806 of the time |
| S15-72 | 2026-11-22 | Masked epilogue only for 4 or more leftover iterations | Default | dlsoda-vdp 1.282x to 1.151x of GCC 5.1.1's time |
| S15-73, S15-75 | 2026-11-20/21 | Prefetch unroll cap 2; density-independent vectorizer cost | Default | fannkuch 0.83x of GCC 5.1.1's time |
| S15-118 | 2026-11-23 | IMCI vector shifts, NOT, AND-NOT | Default | Six loop kinds now vectorize; 471,552 cases exact |
| S16-49 | 2026-11-28 | Indexed or hashed-access prefetch | Experimental flag | 5.15x on an 8 MiB indexed sum, up to 7.49x on random updates |
| S16-56 | 2026-11-28 | Short-loop mask costs | Experimental param | 7-tap FP64 1.31x; 20 shapes lose more than 2% |
| S16-59 | 2026-11-28 | Small-matrix 2D SLP | Experimental param | 3-7x on 4x4 products; off by default for rounding reasons |
| S16-120, S16-127 | 2026-12-01 | x86 intrinsic headers; SSE-AVX2/FMA through SIMDe | Default (compatibility) | Byte-exact vs x64 except a documented x87 last-bit case (`docs/research/s16-127-simde-compatibility.md`) |
| S16-119 | 2026-12-02 | x64 build lines (`-march`, `-msse*`, `-mavx*`, `target_clones`) accepted on KNC, with a warning for each ignored x64-only option | Default (compatibility) | Approved 2026-12-02 02:07 EST (`work/tickets/S16-119.md`) |

### 3.5 In flight (not merged)

| Ticket | State | What it does |
|---|---|---|
| S16-140 | implementation (red test approved 2026-12-01 21:58 EST) | Inline admission guard: a declined adaptive loop makes no runtime calls |
| S16-141 | implementation (red test approved 2026-12-01 22:04 EST) | Pricing for CSR-row and sibling-inner-loop work (today CG and MG never fork under F) |
| S16-143 | implementation | No runtime init on decline, first fork with a 5x margin, per-site cache, lazy libgomp linkage |
| S16-144 | queued | Reporting path costs one load and one branch when disabled |
| S16-133 | implementation | Reductions over volatile loads must not be outlined (bug inherited from upstream GCC 16) |
| S16-69 | owner (round 2 planned) | Pre-gate, then the full gate on one head |

## 4. Milestone B gate, per program

Gate S16-69, compiler `9ae82a06f52`, verdict FAIL (`work/tickets/S16-69.md` lines 75-84).

**Arms:** C = serial GCC-KNC. F = adaptive autopar. E15-E240 = fixed teams of 15-240 workers. Eauto = default team.
Best fixed = fastest of E15-E240. Times are medians of timed rounds (3 launches, F/R/F order); round 0 is the output
check. Speedup is C/F. Regret is F against min(C, best fixed); negative means F beat every fixed choice.

**Coverage:** 25 programs x 2 sizes = 50 cases, 47 scored. This panel is not the 60-program corpus (section 5).

| Program | Size | Script | C (s) | F (s) | Best fixed | Best fixed (s) | Eauto (s) | C/F | F/C paired | F/best (paired) | Regret | Exactness |
|---|---|---|--:|--:|---|--:|--:|--:|---|---|--:|---|
| HPCG | large | | 712.1661 | 103.3608 | E240 | 118.1790 | 308.5898 | 6.890x | 0.145-0.146 | 0.875 (0.870-0.879) | -12.5% | exact r0-r2 |
| HPCG | small | | 2.2071* | 1.7578* | - | - | - | not scored | - | - | - | invalid reference (every arm "unverified") |
| MilkyWay-Nbody | large | | 148.6706 | 149.0120 | E240 | 148.9722 | 149.1029 | 0.998x | 1.002-1.003 | 1.000 (1.000-1.001) | +0.2% | exact |
| MilkyWay-Nbody | small | | 15.0133 | 15.1641 | E15 | 15.0181 | 15.0735 | 0.990x | 0.998-1.016 | 1.010 (0.999-1.013) | +1.0% | exact |
| NPB-CG | large | | 44.1008 | 58.1751 | E120 | 3.9947 | 4.3757 | 0.758x | 0.580-2.078 | 14.563 (7.246-14.714) | +1356.3% | exact |
| NPB-CG | small | | 0.7214 | 0.7843 | E30 | 0.2013 | 0.4025 | 0.920x | 1.016-1.094 | 3.897 (3.860-3.953) | +289.7% | exact |
| NPB-EP | large | | 100.3035 | 100.8622 | E240 | 100.5163 | 100.6130 | 0.994x | 1.003-1.006 | 1.003 (1.001-1.004) | +0.6% | exact |
| NPB-EP | small | | 6.2864 | 6.2953 | E15 | 6.3397 | 6.4396 | 0.999x | 1.001-1.005 | 0.993 (0.988-0.995) | +0.1% | exact |
| NPB-IS | large | | 11.4955 | 11.4598 | E15 | 11.5252 | 13.4098 | 1.003x | 0.996-1.005 | 0.994 (0.993-1.002) | -0.3% | exact |
| NPB-IS | small | | 0.0840 | 0.1126 | E15 | 0.1172 | 0.2364 | 0.746x | 1.286-1.365 | 0.960 (0.960-0.969) | +34.1% | exact |
| NPB-MG | large | | 21.2627 | 21.7924 | E30 | 6.8820 | 9.1258 | 0.976x | 1.018-1.026 | 3.167 (3.139-3.180) | +216.7% | exact |
| NPB-MG | small | | 0.0579 | 0.0954 | E30 | 0.0620 | 0.3542 | 0.607x | 1.643-1.695 | 1.538 (1.535-1.582) | +64.8% | exact |
| PB-atax | large | | 0.4798 | 0.3364 | E15 | 0.3318 | 0.4893 | 1.426x | 0.693-0.707 | 1.014 (1.001-1.025) | +1.4% | exact |
| PB-atax | small | | 0.0089 | 0.0391 | E60 | 0.0110 | 0.1743 | 0.227x | 4.328-4.486 | 3.551 (3.389-3.660) | +341.3% | exact |
| PB-cholesky | large | | 10.0404 | 0.9198 | E120 | 0.7193 | 1.1169 | 10.915x | 0.087-0.092 | 1.279 (1.216-1.280) | +27.9% | exact |
| PB-cholesky | small | | 0.0138 | 0.0514 | E60 | 0.0158 | 0.1897 | 0.269x | 3.704-3.808 | 3.254 (3.211-3.391) | +272.1% | exact |
| PB-gemm | large | | 0.8976 | 1.1210 | E30 | 0.8901 | 42.3794 | 0.801x | 1.239-1.309 | 1.259 (1.249-1.325) | +25.9% | exact |
| PB-gemm | small | | 0.0117 | 0.0416 | E60 | 0.0134 | 0.1838 | 0.280x | 3.120-3.660 | 3.093 (2.963-3.194) | +256.8% | exact |
| PB-heat-3d | large | | 0.3845 | 0.2170 | E15 | 0.2096 | 0.3487 | 1.772x | 0.557-0.566 | 1.035 (1.023-1.041) | +3.5% | exact |
| PB-heat-3d | small | | 0.1986 | 0.1945 | E15 | 0.1821 | 0.3339 | 1.021x | 0.977-0.988 | 1.068 (1.068-1.073) | +6.8% | exact |
| PB-jacobi-2d | large | | 0.6863 | 0.2192 | E30 | 0.2114 | 0.3586 | 3.131x | 0.318-0.319 | 1.037 (1.017-1.053) | +3.7% | exact |
| PB-jacobi-2d | small | | 0.0113* | 0.0451* | - | - | - | not scored | - | - | - | INEXACT in F round 0 (fixed in S16-68, see notes) |
| PB-ludcmp | large | | 15.8386 | 9.1102 | E120 | 8.7875 | 9.6590 | 1.739x | 0.497-0.621 | 1.037 (0.970-1.134) | +3.7% | exact |
| PB-ludcmp | small | | 0.0136 | 0.0517 | E60 | 0.0155 | 0.1916 | 0.264x | 3.753-3.819 | 3.324 (3.275-3.351) | +279.2% | exact |
| Q1 | large | | 0.1729 | 0.1807 | E15 | 0.1781 | 0.1794 | 0.957x | 1.042-1.056 | 1.015 (1.011-1.023) | +4.5% | exact |
| Q1 | small | | 0.0215 | 0.0230 | E30 | 0.0226 | 0.0232 | 0.933x | 1.068-1.074 | 1.017 (0.981-1.021) | +7.1% | exact |
| Q2 | large | | 9.8232 | 7.3156 | E30 | 7.3179 | 7.8512 | 1.343x | 0.741-0.762 | 1.000 (1.000-1.023) | -0.0% | exact |
| Q2 | small | | 0.0154 | 0.0456 | E240 | 0.0198 | 0.1543 | 0.339x | 2.917-2.990 | 2.301 (2.229-2.331) | +195.1% | exact |
| Q4 | large | | 0.5394 | 0.5905 | E15 | 0.5732 | 0.7475 | 0.913x | 1.094-1.100 | 1.030 (1.028-1.033) | +9.5% | exact |
| Q4 | small | | 0.0443 | 0.0765 | E120 | 0.0490 | 0.1875 | 0.579x | 1.697-1.747 | 1.562 (1.547-1.581) | +72.6% | exact |
| Q6 | large | | 1.0313 | 0.9917 | E60 | 0.9842 | 0.9977 | 1.040x | 0.961-0.983 | 1.008 (1.008-1.012) | +0.8% | exact |
| Q6 | small | | 0.0034 | 0.0046 | E30 | 0.0043 | 0.0048 | 0.748x | 1.265-1.358 | 1.082 (0.942-1.139) | +33.7% | exact |
| SQLite | large | | 3.5166 | 4.1850 | E15 | 3.5889 | 4.5518 | 0.840x | 1.165-1.195 | 1.166 (1.130-1.170) | +19.0% | exact |
| SQLite | small | | 1.7119 | 1.9749 | E30 | 1.7291 | 2.5848 | 0.867x | 1.151-1.157 | 1.142 (1.137-1.144) | +15.4% | exact |
| STREAM | large | | 7.4289 | 1.9394 | E60 | 1.9238 | 2.0597 | 3.831x | 0.260-0.261 | 1.008 (1.005-1.008) | +0.8% | exact |
| STREAM | small | | 0.0404 | 0.0606 | E15 | 0.0579 | 0.1956 | 0.666x | 1.487-1.517 | 1.047 (1.042-1.060) | +50.1% | exact |
| bullet | large | | 64.5977 | 66.4529 | E240 | 64.2971 | 69.6523 | 0.972x | 1.020-1.035 | 1.034 (1.013-1.041) | +3.4% | exact |
| bullet | small | | 12.8469 | 13.0041 | E15 | 12.9112 | 13.7474 | 0.988x | 1.007-1.026 | 1.007 (1.001-1.025) | +1.2% | exact |
| clox | large | binary_trees | 28.2133 | 32.3904 | E15 | 28.0383 | 28.0764 | 0.871x | 1.144-1.160 | 1.155 (1.143-1.167) | +15.5% | exact |
| clox | large | equality | 46.7480 | 46.9288 | E120 | 46.8751 | 46.9157 | 0.996x | 1.000-1.006 | 1.001 (0.999-1.005) | +0.4% | exact |
| clox | large | fib | 14.6260 | 14.6880 | E240 | 14.6599 | 14.7095 | 0.996x | 1.003-1.005 | 1.002 (1.001-1.003) | +0.4% | exact |
| clox | large | instantiation | 10.4996 | 10.5358 | E15 | 10.4945 | 10.5118 | 0.997x | 1.000-1.006 | 1.004 (1.002-1.009) | +0.4% | exact |
| clox | large | invocation | 4.8985 | 4.9530 | E15 | 4.9060 | 4.9163 | 0.989x | 1.007-1.014 | 1.010 (1.005-1.013) | +1.1% | exact |
| clox | large | method_call | 2.8608 | 2.9043 | E60 | 2.8803 | 2.8817 | 0.985x | 1.015-1.015 | 1.008 (1.007-1.010) | +1.5% | exact |
| clox | large | properties | 6.7648 | 6.8204 | E120 | 6.7925 | 6.7926 | 0.992x | 1.005-1.013 | 1.004 (1.004-1.010) | +0.8% | exact |
| clox | large | trees | 38.4573 | 39.4044 | E15 | 38.5987 | 38.5877 | 0.976x | 1.024-1.025 | 1.021 (1.021-1.022) | +2.5% | exact |
| clox | large | zoo | 5.6124 | 5.6714 | E30 | 5.6267 | 5.6294 | 0.990x | 1.009-1.012 | 1.008 (1.005-1.010) | +1.1% | exact |
| **clox (program)** | large | 9 scripts | 158.6806 | 164.2966 | - | - | - | 0.976x (geomean) | 1.022-1.027 | 1.023 (geomean) | +2.5% | exact, all scripts; lox conformance 246/0 |
| clox | small | binary_trees | 0.2032 | 0.2611 | E120 | 0.2021 | 0.2047 | 0.778x | 1.285-1.333 | 1.292 (1.289-1.341) | +29.2% | exact |
| clox | small | equality | 4.6721 | 4.7175 | E30 | 4.6893 | 4.6968 | 0.990x | 1.009-1.010 | 1.006 (1.004-1.007) | +1.0% | exact |
| clox | small | fib | 0.1232 | 0.1517 | E60 | 0.1256 | 0.1263 | 0.812x | 1.220-1.232 | 1.208 (1.201-1.211) | +23.1% | exact |
| clox | small | instantiation | 1.0576 | 1.0864 | E15 | 1.0586 | 1.0611 | 0.974x | 0.994-1.029 | 1.026 (1.025-1.027) | +2.7% | exact |
| clox | small | invocation | 0.4941 | 0.5223 | E240 | 0.4970 | 0.4999 | 0.946x | 1.054-1.169 | 1.051 (1.042-1.162) | +5.7% | exact |
| clox | small | method_call | 0.2910 | 0.3205 | E15 | 0.2936 | 0.2950 | 0.908x | 1.091-1.103 | 1.092 (1.086-1.092) | +10.1% | exact |
| clox | small | properties | 0.6814 | 0.7112 | E15 | 0.6838 | 0.6856 | 0.958x | 1.042-1.045 | 1.040 (1.036-1.042) | +4.4% | exact |
| clox | small | trees | 5.5618 | 5.9845 | E30 | 5.5736 | 5.5762 | 0.929x | 1.075-1.078 | 1.074 (1.074-1.074) | +7.6% | exact |
| clox | small | zoo | 0.5651 | 0.5939 | E15 | 0.5677 | 0.5690 | 0.951x | 1.047-1.053 | 1.046 (1.045-1.048) | +5.1% | exact |
| **clox (program)** | small | 9 scripts | 13.6494 | 14.3491 | - | - | - | 0.914x (geomean) | 1.087-1.113 | 1.089 (geomean) | +9.5% | exact, all scripts; lox conformance 246/0 |
| fannkuch-redux | large | | 1.7622 | 3.7942 | E120 | 1.8521 | 1.8536 | 0.464x | 2.150-2.156 | 2.049 (2.048-2.051) | +115.3% | exact |
| fannkuch-redux | small | | 0.0051 | 0.0353 | E30 | 0.0071 | 0.0076 | 0.144x | 6.660-6.989 | 4.972 (4.824-5.026) | +594.9% | exact |
| nbody | large | | 2.0883 | 2.0960 | E120 | 2.0925 | 2.0965 | 0.996x | 0.999-1.010 | 1.002 (0.996-1.008) | +0.4% | exact |
| nbody | small | | 0.0061 | 0.0084 | E15 | 0.0079 | 0.0087 | 0.724x | 1.335-1.431 | 1.063 (1.047-1.125) | +38.2% | exact |
| spectral-norm | large | | 0.5716 | 0.0854 | E30 | 0.0900 | 0.1559 | 6.695x | 0.146-0.153 | 0.949 (0.927-0.998) | -5.1% | exact |
| spectral-norm | small | | 0.0104* | 0.0566* | - | - | - | not scored | - | - | - | INEXACT in F round 0 (fixed in S16-68, see notes) |
| tramp3d-v4 | large | | 2.5261 | 3.8100 | E15 | 2.7027 | 2.7934 | 0.663x | 1.499-1.527 | 1.410 (1.404-1.423) | +50.8% | exact |
| tramp3d-v4 | small | | 0.1474 | 0.2805 | E120 | 0.1599 | 0.2959 | 0.526x | 1.902-1.914 | 1.754 (1.739-1.764) | +90.3% | exact |
| zlib | large | | 1.3735 | 1.2602 | E15 | 1.2523 | 1.6096 | 1.090x | 0.910-0.937 | 1.006 (0.850-1.045) | +0.6% | exact |
| zlib | small | | 0.0185 | 0.0484 | E15 | 0.0547 | 0.1858 | 0.382x | 2.591-2.647 | 0.886 (0.883-0.886) | +162.1% | exact |

\* Round-0 output-check times only; not timed, not scored. "exact" means exact in rounds 0-3 (HPCG-large: 0-2).

**Summary**

| Measure | Small inputs | Large inputs |
|---|---|---|
| Cases scored | 22 of 25 | 25 of 25 |
| Geomean C/F | **0.559x** | **1.407x** |
| Geomean C/Eauto | 0.339x | 1.232x |
| Geomean C/best fixed | 0.895x | 1.758x |
| F vs C: pass / lose >5% / inconclusive | 4 / 17 / 1 | 18 / 5 / 2 |
| F within 5% of best fixed | 7 | 18 |
| Regret median / p90 | 57.4% / 289.7% | 3.35% / 115.3% |
| Worst program | fannkuch-redux (6.95x slower than C) | fannkuch-redux |

- **Population B** (8 frozen large programs, indicator 1.5x): F **1.160x**, best fixed oracle 1.929x, bare
  `-ftree-parallelize-loops` (Eauto) 1.579x, F without CG 1.232x. Per program C/F: CG 0.758, MG 0.976, EP 0.994,
  IS 1.003, HPCG 6.89, tramp3d 0.663, bullet 0.972, MilkyWay 0.998.
- **All 47 cases:** within 5% of best fixed on 25; regret median 9.52%, p90 279.2%, worst 1356.3% (NPB-CG-large,
  where F never forks).
- **HPCG-large, rounds 1-3 (sensitivity only; round 3 exactness not separately stated, scoring used rounds 1-2):** C 712.1349, F 103.5580, best fixed 117.8622 (E240), regret -12.1%.

**Exactness notes**
1. HPCG-small has an invalid reference: every arm, including the original program, fails verification. This was
   already recorded at Milestone A (`docs/research/autopar-ablation.md`).
2. PB-jacobi-2d-small and spectral-norm-small differed in F round 0 while F ran fully serial. Cause: with the region
   report on, the compiler kept a reporting-only serial copy of the loop that rounded differently from the optimized
   serial loop. Fixed by S16-68's rounding fix, which came after the gate compiler (S16-68 merged 2026-12-01
   23:05 EST); after the fix, all F variants are exact on both
   programs. Neither has gate timings yet; they wait for the rerun.
3. All 1,512 timed launches were exact. x86 identity was not run at `9ae82a06f52`; the x86 batch at `knc`
   `efab01f7637` is identical.

## 5. 60-program development corpus

**Important:** there is **no execution-time profile** of this corpus yet. The table is a build and correctness table.
"Loop sites" are compile-time counts of distinct source locations where GCC reported parallelizing a loop with
`-ftree-parallelize-loops=60`. They are not weighted by execution time. Card runs compare serial and par60 output for
correctness only, with shortened workloads. Per-arm wall time was **not measured**. `tools/devcorpus/compare.sh` sets
`OMP_NUM_THREADS=1`, but this does not serialize the par60 arm: `-ftree-parallelize-loops=60` puts an explicit
60-worker `num_threads` clause on each parallelized loop, which overrides the environment variable.

Strata: N naive and untuned code, S scientific code, H tuned HPC and libraries, C abstraction-heavy C++, G generated code,
B branch-heavy code (`docs/research/dev-corpus-candidates-2026-12-01.md` section 2). Both arms build at
`-O2 -march=knc -fopt-info-loop-optimized`, compiler `gcc-knc-16.2.0-5`.

**Summary**
- S16-126: 46 of 60 programs built in both arms (38 unedited); 3,211 par60 loop sites added, none lost
  (N +787, S +951, H +328, C +121, G +978, B +46). Source: `docs/research/devcorpus-build-report.md` line 80.
- S16-129 and S16-131 built 10 more pairs: 56 of 60 now build in both arms, adding 294 sites (3,505 total; these two
  sums are a recount, not recorded in a repo document).
- Not built: H6 dav1d, H10 llama.cpp, H11 Box2D, G5 Halide.
- Card correctness: 41 programs, 44 workload pairs. 40 identical, 1 differs (S3, classified IEEE-valid), 0 open
  failures. Strata H and G have no card runs yet (S16-130 queued).

Key: Pair = serial/par60 build (Y built, N failed). [R] = replacement build in S16-129 or S16-131. "Job s" is the card
job length for both arms plus the comparison; it is **not** a timing or a speedup. The loop-sites column is a
derived recount from the build logs (not in a repo document); the stratum totals above are the recorded ones. The recount differs from the recorded totals by 1 in N and by 11 in B (mostly B8, unverified).

| ID | Name | Stratum | Language | Pair (unedited) | Par60 loop sites (derived recount from build logs, not in a repo document) | Card result | Job s |
|---|---|---|---|---|---|---|---|
| N1 | moldy | N | C89 | Y/Y (yes) | 16 | identical | 63.2 |
| N2 | summerschool (CSC heat) | N | C++ and Fortran 90 | Y/Y (yes) | 47 | identical (C++ and Fortran) | 106.4 / 74.0 |
| N3 | mopac7 | N | Fortran 77 | Y/Y (no) | 125 | identical | 2.1 |
| N4 | modflow2005 | N | Fortran 77/90 + C | Y/Y (yes) | 314 | identical | 2.1 |
| N5 | thealgorithms-cpp (Floyd-Warshall) | N | C++17 | Y/Y (yes); workload patched | 1 | first run: double free in the program (aborts on x86-64 too); patched rerun identical | 2.1 / 2.1 |
| N6 | netpbm | N | C89 | Y/Y (yes) | 144 | identical | 139.0 |
| N7 | fastgaussianblur | N | C++17 | Y/Y (yes) | 44 | identical | 46.7 |
| N8 | c-ray | N | C99 | Y/Y (no) | 64 | identical | 9.2 |
| N9 | seq-align | N | C99 | N/N, then Y/Y [R] | 0 [R] | identical | 63.2 |
| N10 | genann | N | C99 | Y/Y (yes) | 0 | identical | 9.2 |
| N11 | llama2c | N | C99 | Y/Y (yes) | 1 | identical | 14.2 |
| N12 | sox | N | C89 | Y/Y (yes) | 27 | identical | 2.1 |
| N13 | minimp3 | N | C89/C99 | Y/Y (yes) | 3 | identical | 2.1 |
| S1 | openlb | S | C++20 | Y/Y (yes) | 12 | identical (13 files) | 68.2 |
| S2 | bgk2d | S | Fortran 2008 | Y/Y (no) | 28 | identical | 3.1 |
| S3 | phantom | S | Fortran 90/2003 | Y/Y (yes) | 380 | **differs**: IEEE-valid, 1 ULP (note below) | 79.0 |
| S4 | rebound | S | C99 | Y/Y (no) | 56 | identical | 19.2 |
| S5 | ecrad | S | Fortran 2003 | N/N, then Y/Y [R] | 9 [R] | identical | 5.2 |
| S6 | mfem | S | C++17 | Y/Y (yes) | 351 | identical (ex1, ex2) | 9.2 / 5.2 |
| S7 | sundials | S | C99 | Y/Y (yes) | 54 | identical (CVODE, ARKODE) | 2.1 / 3.1 |
| S8 | richdem | S | C++11/14 | N/N, then Y/Y [R] | 0 [R] | identical | 3.1 |
| S9 | minimap2 | S | C99 | N/N, then Y/Y [R] | 22 [R] | identical | 2.1 |
| S10 | ramses | S | Fortran 90 | Y/Y (yes) | 70 | identical | 9.2 |
| H1 | blis | H | C99 | Y/Y (yes) | 44 | not run | - |
| H2 | amgcl | H | C++11 | Y/Y (yes) | 7 | not run | - |
| H3 | sfmt | H | C99 | Y/Y (yes) | 0 | not run | - |
| H4 | random123 | H | C/C++ | Y/Y (yes) | 0 | not run | - |
| H5 | pffft | H | C99 | Y/Y (yes) | 4 | not run | - |
| H6 | dav1d | H | C99 | N/N (Meson/Ninja unavailable) | - | not run | - |
| H7 | libjpeg-turbo | H | C | Y/Y (yes) | 21 | not run | - |
| H8 | opus | H | C99 | Y/Y (yes) | 106 | not run | - |
| H9 | liquid-dsp | H | C99 | Y/Y (no) | 146 | not run | - |
| H10 | llama-cpp | H | C11/C++17 | N/N (target headers lack `PR_SET_PTRACER`) | - | not run | - |
| H11 | box2d | H | C17 | N/N (SSE include in `platform.h`) | - | not run | - |
| C1 | ceres | C | C++17 | N/N, then Y/Y [R] | 25 [R] | identical | 2.1 |
| C2 | spectra | C | C++11 | N/N, then Y/Y [R] | 7 [R] | identical | 5.2 |
| C3 | pbrt3 | C | C++11 | N/N, then Y/Y [R] | 99 [R] | identical | 9.2 |
| C4 | nwgraph | C | C++20 | N/N, then Y/Y [R] | 3 [R] | identical on rerun (input corrected) | 2.1 |
| C5 | dlib | C | C++17 | Y/Y (yes) | 67 | identical | 2.1 |
| C6 | lightgbm | C | C++17 | Y/Y (yes) | 54 | identical | 3.2 |
| C7 | quantlib | C | C++17 | N/N, then Y/Y [R] | 129 [R] | identical | 40.9 |
| C8 | nlohmann-json | C | C++11/17 | Y/Y (yes) | 0 | identical | 3.2 |
| G1 | clapack | G | C89 (f2c) | Y/Y (yes) | 574 | not run | - |
| G2 | kpp | G | C (generated) | Y/Y (yes) | 4 | not run | - |
| G3 | libxc | G | C99 | Y/Y (yes) | 3 | not run | - |
| G4 | acados | G | C99 | Y/Y (yes) | 311 | not run | - |
| G5 | halide | G | C++ | N/N (no host LLVM) | - | not run | - |
| G6 | flatcc | G | C11 | Y/Y (yes) | 0 | not run | - |
| G7 | harfbuzz | G | C++11 | Y/Y (yes) | 86 | not run | - |
| G8 | libconfig | G | C | Y/Y (yes) | 0 | not run | - |
| B1 | lz4 | B | C | Y/Y (yes) | 5 | identical | 2.2 |
| B2 | blake3 | B | C | Y/Y (no) | 0 | identical | 2.2 |
| B3 | libsodium | B | C | N/N, then Y/Y [R] | 0 [R] | identical on rerun (first serial arm timed out) | 2.1 |
| B4 | pcre2 | B | C99 | Y/Y (yes) | 4 | identical | 2.2 |
| B5 | simdjson | B | C++17 | Y/Y (no) | 0 | identical | 2.2 |
| B6 | quickjs | B | C11 | Y/Y (no) | 19 | identical | 2.1 |
| B7 | leveldb | B | C++11 | Y/Y (yes) | 4 | identical | 2.1 |
| B8 | coreutils | B | C99 | Y/Y (yes) | unverified (parallel build log ends in a make error) | identical | 2.1 |
| B9 | tcpdump | B | C99 | Y/Y (yes) | 3 | identical | 2.1 |
| B10 | picohttpparser | B | C | Y/Y (yes) | 0 | identical | 2.1 |

**S3 Phantom** (`docs/research/s16-138-corpus-failures.md`): par60 outlined a normalization loop in `setup_sedov`.
Storing the reciprocal `1/toten` to binary64 before the fork adds one rounding. 40 of 10,560 particles differ by 1 ULP
in initial internal energy; energy and density columns are identical. Classified IEEE-valid under the project's
numerics rules (ADR-0003 point 6); no compiler fix needed.

**Sources:** `tools/devcorpus/programs.tsv`, `tools/devcorpus/reach.py`, `tools/devcorpus/compare.sh`,
`docs/research/devcorpus-build-report.md`, `docs/research/dev-corpus-candidates-2026-12-01.md`,
`docs/research/s16-138-corpus-failures.md`, tickets `work/tickets/S16-126.md`, `S16-129.md`, `S16-130.md`,
`S16-131.md`, `S16-138.md`.

## 6. What is measured and what is not

### Not measured yet

- **Execution-time coverage per mechanism on the 60-program corpus.** No document says what share of original run
  time each merged mechanism covers on this corpus. Two S17B tickets will produce it:
  - **S16-148, loop ledger** (in progress; red test approved 2026-12-01 23:26 EST): every source loop with why it was
    or was not vectorized or parallelized, per arm. Its parallel-arm and runtime-fate columns run only on the frozen
    "S17B entry" compiler, which is installed after S16-140, S16-141, S16-143, S16-144 and S16-132 merge (S16-68 is
    already merged).
  - **S16-149, time attribution, batch 1** (queued, not started): per-loop and per-region seconds on the 46 built
    programs. Card budget estimate: 2-3 packed hours plus 3.5-5 exclusive hours (`work/tickets/S16-149.md` line 29).
- **ETA:** no calendar date is set. The Milestone C work has card priority: pre-gate 2.5-3.5 h, gate rerun 11-12 h,
  then the integrated score S16-145 4-5 h. Two conditional items can add to it: the big-loop arm in the gate rerun
  (+3-4 h, only if needed) and at most one second gate round (pre-gate and gate again, 14-16 h) (estimates,
  `docs/sprints/SPRINT-17B.md`, card plan). S16-149 does not wait for all of it: it runs in card hours that the
  Milestone C gate and S16-145 do not use (`work/tickets/S16-149.md` line 29). The first ranked census (S16-153) follows S16-148, S16-149 batch 1 and
  the off-the-shelf reach scan S16-175 (S17B checkpoint 1).
- **Corpus wall time** for serial against par60: not measured.
- **H and G strata on the card:** no runs yet (S16-130).
- **Gate timings with S16-68's post-gate fixes (rounding, ICV team) and the unmerged fixes (S16-140, S16-141,
  S16-143, S16-144):** not measured; they wait for the gate rerun. S16-68's admission guard itself was in the gate
  compiler.
- **Application speedup from S16-112** (integer reductions): none measured.

### What the consultant can rely on

- **Execution-time shares on the frozen census pool** (`docs/research/autopar-census-2.md`, base `7fabe5e308c`,
  which already contains S15-93 and S15-96):
  - Accepted / accelerated share: 3.87% / 3.65% of 1,352.45 pooled serial seconds.
  - Averaged by program: 19.17% / 15.13% (25 programs, 49 cases).
  - HPCG-large alone is 711.065 s, 52.6% of the pool.
  - Later mechanisms in the same pool: S16-73 SpMV 210.595 s (15.571%); S16-72 15.381 s (1.137%); HPCG SYMGS
    483.157 s (35.72%, lead's arithmetic). SpMV plus SYMGS together are 51.30%, almost all of it one program (HPCG).
- **Milestone A** (accepted 2026-11-29, `docs/research/autopar-ablation.md`): population B was 1.280-1.361x end to
  end, all of it from NPB-CG.
- **The Milestone B gate table in section 4** (scored, paired within one card session).
- **The per-mechanism results in section 3**, each from its own ticket or research note.
- **Correctness:** all gate launches exact; 40 of 41 corpus programs identical serial vs par60, the 41st IEEE-valid.

### Caution

- Most measured autopar gain is concentrated in a few programs: HPCG, NPB-CG, NPB-MG and PolyBench kernels. Two
  mechanisms (S16-72, S16-108) fire on one program each.
- Corpus loop-site counts show compile-time reach, not run-time benefit.
- The adaptive mode is experimental and not in `-mphinix`.
