# S16-12 active-team dispatch

## Model

The fixed work is the original loop body in calls reached from an active user
OpenMP team. The removable cost is the runtime work to enter and leave an
inactive compiler-generated region. NPB-CG matrix construction has a confirmed
call path. Its share of whole-program time is unknown. S15-87 reported the
default mixed and user-OpenMP-only arms within 3%. The I60 screening used
5% as the gain threshold. Its direct serial arm peaked at 2.65% over the
inactive control and lost 7.17% in the 60-worker, 256-row case.

S16-67 measured the production 7120P at full profile on GCC-KNC
`7fabe5e308c` [R, project measurement, 2026-11-28,
job `claude-33893828a6a3476a856798c2e2d7778c`]. Each sample averaged 256
calls on the longest worker, with all workers making calls. At maximum active
levels 1 the probe requested two inner workers. At maximum active levels 2 it
requested one. These medians describe inactive calls at both settings.
Allocation contention and the actual spacing of calls affect the prediction.

| Term | Formula and inputs | Source | Prediction |
| --- | --- | --- | --- |
| Inactive dispatch | Per-worker dispatch count × median cost. Concurrent workers can overlap. | `knc-machine.yaml`, `autopar_runtime_costs.value.nested_max_1/2` [R] | 4.734–14.400 µs/call over measured placements. For 60 outer workers the matched rows span 6.768–11.124 µs/call. For 240 workers the two medians are 14.397 and 14.400 µs. |
| NPB-CG sparse setup | Scenario with two calls per worker on the critical path, one per passing setup site in the large pragma-free run. | S16-64 `trip-counts.tsv`, `sparse_` at 809 and 974. Placement costs from S16-67. | 13.54–22.25 µs at 60 workers, about 28.8 µs at 240. |
| Candidate direct execution | Remove the inactive call and keep the original loop work. The runtime check and branch add work. | Existing serial version in `gcc/tree-parloops.cc`; guard cost unknown for this check. | At most the modeled dispatch cost is removable if the serial body costs the same. |

The protocol lower bound and useful-loop lower bound are unknown. The applicable
measurements are the S16-67 per-call medians. The max-levels-1 samples reached
543 µs at 240 workers, as a batch average. The max-levels-2 range at that
placement was 14.175–14.553 µs. Matching-row prediction divided by measurement
is 1.0 by construction. No per-term utilization or bound-to-measurement ratio
can be established for the mixed workload. The whole-program reference is
historical and no direct-serial candidate has been measured here.

S16-64's available launch counts use `-O3 -march=knc
-ftree-parallelize-loops=60` without user OpenMP. `passes` counts outlined
dispatches. A source visit or a guard check can end in the serial version.
The table charges every recorded dispatch on a single critical path as if
it were nested, a sensitivity calculation for those counts. Mixed builds
can change both the accepted sites and their counts. A question mark means
no dispatch count is available in this snapshot. A dash means the input is
absent. A plus after a count indicates that some dispatch counts are missing.

| Program | Small dispatches | Small charge (ms) | Large dispatches | Large charge (ms) |
| --- | ---: | ---: | ---: | ---: |
| bullet | 44 | 0.208–0.634 | 408 | 1.932–5.875 |
| fannkuch-redux | 0 | 0 | 0 | 0 |
| MilkyWay-Nbody | 0 | 0 | — | — |
| nbody | ? | ? | 0 | 0 |
| NPB-CG | 416 | 1.970–5.990 | 437 | 2.069–6.293 |
| NPB-EP | 1 | 0.005–0.014 | 1 | 0.005–0.014 |
| NPB-IS | 1 | 0.005–0.014 | 1 | 0.005–0.014 |
| NPB-MG | 0 | 0 | 2198 | 10.406–31.652 |
| PB-atax | ? | ? | 1 | 0.005–0.014 |
| PB-cholesky | ? | ? | 513 | 2.429–7.387 |
| PB-gemm | ? | ? | 3 | 0.014–0.043 |
| PB-heat-3d | ? | ? | ? | ? |
| PB-jacobi-2d | ? | ? | 201 | 0.952–2.894 |
| PB-ludcmp | ? | ? | 513 | 2.429–7.387 |
| Q1 | ? | ? | ? | ? |
| Q2 | 10 | 0.047–0.144 | 24 | 0.114–0.346 |
| Q4 | 0 | 0 | 9 | 0.043–0.130 |
| Q6 | ? | ? | ? | ? |
| spectral-norm | 0 | 0 | 40 | 0.189–0.576 |
| SQLite | 0 | 0 | 0 | 0 |
| STREAM | 82 | 0.388–1.181 | 82 | 0.388–1.181 |
| tramp3d-v4 | 4 | 0.019–0.058 | 4 | 0.019–0.058 |
| zlib | 2 | 0.009–0.029 | 510 | 2.415–7.344 |

`detail-a1.json` supplies the counts and the corresponding `times.par`
values. For NPB-MG, the 2,198 large-input dispatches would cost 10.4–31.7 ms
in the counterfactual, or 0.049–0.149% of 21.181 s. The source places the
relevant `zran3` and `mg3P` calls outside user regions, and `zero3` has its
own user worksharing loop. S15-87 found no generated loops in its mixed
NPB-MG, NPB-EP, NPB-IS or STREAM builds. The tramp3d-v4 mixed build had
accepted sites in files containing directives. A nested call path for those
sites is unconfirmed. Charging its four observed pragma-free dispatches gives
at most 57.6 µs in the median-cost scenario, or 0.026% of the small-input
0.222 s run. These are scope checks on the existing evidence. Dispatch counts
tagged with active level are missing for the remaining breadth and panel arms.

For NPB-CG, every outer worker calls `makea` from the user region
(`cg.f90:168,176`), divides the row domain (`:725–738`), and calls
`sparse` once (`:758`). The census's 416 small-input dispatches are all
from `conj_grad`. The 437 large-input dispatches contain 432 from
`conj_grad`, three from `MAIN__` and two from `sparse`. The thousands of
`sparse` guard checks at 865 and 966 had zero passes on both sizes. At 840
and 951 the branch is unvisited in the pragma-free run and can be reached
in the mixed build. The local work at 809, 840 and 951 and the user
worksharing at 974 divide the rows. With 1,400/14,000 rows and 60 outer
workers the largest chunks are 24/234 rows, below the 6,000-trip guard for
the fixed-60 inner-loop arms (100 trips per requested worker in
`tree-parloops.cc` and `params.opt`). At 240 workers those chunks are
smaller still. The two-call scenario above therefore allows for passing
setup calls that the row split may prevent. The mixed dispatch count is
unmeasured.

Using the historical 0.765 s at 60 workers and 0.746 s at 240 workers
(S15-90 `head-results.md`, `phinix_par60` / `fixed240`), the large CG
scenario's removable share is 0.0029% / 0.0039%, respectively. The
corresponding ideal whole-program speedups are below 1.00004×. A 5% wall
time reduction at 240 workers would require about 2,600 inactive calls
on the critical worker at the measured median. These historical timings
serve as scales. Their full-output comparison rows were marked different.
Near-zero predicted savings are below the observed variation. These counts
support reusing the existing serial fallback. Following lead answer 3,
the existing versioning condition combines `omp_in_parallel() == 0` with
the trip-count and alias checks. A call from an active team takes the
existing serial loop even if the trip count is known at compile time.
The active-team query runs before the versioning branch, including when
the trip-count or alias check would already select serial execution. The
cost of the query and its whole-program effect are unmeasured. Explicit
user regions keep their own launch settings.

Source inputs are `.work/_shared/S16-64/{detail-a1.json,trip-counts.tsv}`,
`.work/_shared/S15-87/{README.txt,host.json,report.json}`,
`.work/_shared/S15-90/head-results.md`, `docs/research/autopar-runtime-costs.md`,
and the I60 row in `docs/research/codex-ideas-screening-2026-11-24.md`.

## Compiler verification

The first implementation at `3bd4d9a04ff` added a second incoming edge to
the serial preheader. It hit `gimple_duplicate_sese_tail` at
`tree-cfg.cc:6887` with both strict and default checking. The default run
hit `sqlite3.c:43367`, `btConvexHull.cpp:862`, and `tramp3d-v4.cpp:38553`.
Its wrapper log is
`../_shared/S16-12/run-state/logs/S16_12_previous_default_checking-20261128-082122.log`.

The rework at `f79779d2c57` inserts the query while building the existing
versioning predicate. `loop_version` creates the usual two successors and
updates the loop and dominator information. The serial preheader keeps its
single incoming edge, preserving the single-entry shape needed by the
exit-first transformation. Both variants of the trip-count test, folded
constant and runtime, use that same versioning path for OpenMP autopar.

The focused T1 test passed on the stamped slot 2 compiler. Strict checking
passed on all 15 configurations outside the five known S16-75 cases,
including SQLite and all five NPB variants. The lead reproduced
`btCylinderShape.cpp:220` and `tramp3d-v4.cpp:38556` at `recog.cc:1918`
on slot 4 commit `07e5ebfa633`, without S16-12, and added both to S16-75.

All 20 configurations compiled under default checking. The first count
missed C++ outlines whose names were truncated before `._loopfn`. Counting
their autopar data argument accounts for all 106 guards in tramp3d-v4. The
corrected bullet run accounts for all 293 guards over 121 translation units.

### Object text size

The candidate `f79779d2c57` and the approved slot 4 baseline `07e5ebfa633`
compiled the same 353 translation units for the 18 S15-83 par60 programs
and outlined the same number of regions in every program. Slot 4 is
`b411cad524a` plus S16-49 with indexed prefetch off by default. None of the
baseline object symbol tables contained `.indexed_scalar`.

The measurement sums `.text` and `.text.*` sections before linking. The
baseline retries for bullet, MilkyWay-Nbody, STREAM, and zlib used
`-I ../_shared/gcc-build-2/gcc/include` to select readable GCC headers
after the first runs stopped at `limits.h:34`. Slot 4 supplied the compiler
and the other baseline headers throughout. The total increased by
39,300 bytes (0.66%).

| Program | Baseline bytes | Candidate bytes | Change in bytes |
| --- | ---: | ---: | ---: |
| bullet | 1,614,669 | 1,624,967 | +10,298 |
| clox | 41,095 | 41,095 | 0 |
| fannkuch-redux | 4,563 | 4,627 | +64 |
| HPCG | 173,475 | 174,116 | +641 |
| MilkyWay-Nbody | 817,160 | 818,506 | +1,346 |
| nbody | 4,169 | 4,233 | +64 |
| NPB-CG | 58,002 | 58,577 | +575 |
| NPB-EP | 8,725 | 8,789 | +64 |
| NPB-MG | 98,913 | 98,593 | -320 |
| PB-atax | 6,073 | 7,459 | +1,386 |
| PB-gemm | 5,482 | 7,860 | +2,378 |
| Q2 | 10,201 | 11,225 | +1,024 |
| Q4 | 51,531 | 54,832 | +3,301 |
| spectral-norm | 66,095 | 74,715 | +8,620 |
| SQLite | 1,394,598 | 1,397,223 | +2,625 |
| STREAM | 12,669 | 13,245 | +576 |
| tramp3d-v4 | 1,504,341 | 1,510,167 | +5,826 |
| zlib | 78,357 | 79,189 | +832 |
| **Total** | **5,950,118** | **5,989,418** | **+39,300** |

Logs are under `../_shared/S16-12/run-state/logs/`.

- T1 and strict probe build with lint are in
  `S16_12_versioning_green-20261128-083408.log` and
  `S16_12_versioning_stage-20261128-083822.log`.
- Strict corpus and NPB rerun are in
  `S16_12_versioning_strict-20261128-083408.log` and
  `S16_12_versioning_strict_npb-20261128-084138.log`.
- Default corpus counts and sizes are in
  `S16_12_versioning_default_text-20261128-083734.log`,
  `S16_12_versioning_default_bullet-20261128-084301.log`, and
  `S16_12_versioning_tramp3d_text-20261128-084301.log`.
- The 14 original baseline measurements and four recovered measurements
  are in `S16_12_knc_text_baseline-20261128-103828.log`,
  `S16_12_knc_text_baseline_stream-20261128-104535.log`, and
  `S16_12_knc_text_baseline_remaining-20261128-104549.log`.

### Dispatch direction and native results

T1 follows both successors of the `omp_in_parallel()` zero test in `fill`.
The active-team path must bypass `GOMP_parallel`. The inactive path must
be able to reach it when the trip-count check passes. The check follows
branch targets and fallthroughs within the function.

Changing only the guard jump from `jne` to `je` in
`.scratch/autopar-nesting-inverted.s` made the focused T1 test fail the
direction check. The same test passed on assembly emitted by `f79779d2c57`.
Both runs used `tools/check t1 --compiler gcc16 --autopar-nesting` with
`KNC_GCC_SLOT=2` and the compiler include-path environment cleared. The
probe declares its four libgomp entry points directly. The earlier green
run had set `CPATH=../_shared/gcc-build-2/k1om-mpss-linux/libgomp`, which
masked the header dependency in the lead's run at
`../_state/logs/check_gcc16_t1-20261128-144614.log`.
The red and green logs are
`../_shared/S16-12/run-state/logs/check_gcc16_t1-20261128-144829.log`
and `../_shared/S16-12/run-state/logs/check_gcc16_t1-20261128-144838.log`.

The native probe passed at `OMP_MAX_ACTIVE_LEVELS=2` with exit status 0
and exact output. It confirmed active top-level autopar, serial execution
inside the active user team, and active nesting for the explicit OpenMP
region. Logs are `../_shared/S16-12/card/autopar-nesting.stdout` and
`../_shared/S16-12/card/autopar-nesting.stderr`.

The x86 comparison of `b411cad524a` against `f79779d2c57` reported 1,962
identical results, 41 failures shared by both compilers, zero differences,
and zero comparison errors at each of `-O2` and `-O2 -mavx512f`. The log
is `../_state/logs/S16_12_x86-20261128-114133.log`.
