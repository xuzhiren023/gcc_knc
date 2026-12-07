# HPCG SYMGS level scheduling

## Native verdict

At 104³, dependency-preserving level scheduling with 60 workers reduced SYMGS from **485.786 s to 63.407 s (7.66×)**, including inspection. The full run through the HPCG report fell from **715.142 s to 288.442 s (2.48×)**. The prototype matched the independent serial run on all three CG records and all five final-vector fingerprints, and both runs passed HPCG validity. These are single-run measurements of the hand-written prototype under ADR-0022 point 7. Compiler applicability and the Milestone C phase 2 generality gate remain open.

| Grid | Mode and pair calls | Serial SYMGS (s) | Executor work (s) | Inspection (s) | Executor total (s) | Speedup |
|---:|---|---:|---:|---:|---:|---:|
| 104 | 60 workers × 314 | 430.002 | 49.966 | 1.830 | 51.795 | 8.30× |
| 52 | 60 workers × 314 | 49.554 | 8.900 | 0.221 | 9.121 | 5.43× |
| 26 | 60 workers × 314 | 5.876 | 2.117 | 0.026 | 2.143 | 2.74× |
| 13 | Serial fallback × 157 | 0.354 | 0.347 | 0 | 0.347 | 1.02× |
| **All** | | **485.786** | **61.330** | **2.077** | **63.407** | **7.66×** |

Each scheduled grid reused its forward and backward schedules for 314 calls. Inspection took 3.3% of total executor SYMGS time. Measured SYMGS time was 2.72× the central prediction of 23.332 s and below the adverse prediction of 102.324 s. The central whole-program prediction was 252.688 s and the adverse prediction was 331.680 s. The central model prices all in-team barriers at 12.50 s using S16-67 medians. The executor timer includes both row execution and synchronization, so these data cannot attribute the 40.075 s difference to either one. On HPCG's own timed benchmark scope, Total fell from 232.403 to 84.6077 s and MG from 199.472 to 53.0629 s.

Serial and scheduled reference CG both took 50 iterations with final residual `0x1.e45710d8aa5d7p-14`. Calibration and benchmark CG each took 51 iterations with `0x1.a9ef99d26104bp-14`. All three initial residuals were `0x1.20b5d4d2627a8p+11`. Both runs reported a scaled residual mean of 4.39675e-08 and identical lengths and FNV-1a values for x, r, z, p and Ap. The native evidence is in `.work/_shared/S16-79/serial-104.launch.out` and `.work/_shared/S16-79/executor-104.launch.out`.

**At 16³, the 15-worker prototype met the agreed serial-equivalence criterion.** Reference, calibration and benchmark CG each took 50 iterations in both runs. In all three phases the initial residual was `0x1.70b4b23ee8264p+8` and the final residual was `0x1.1c0028c3e54e5p-130`. The lengths and FNV-1a fingerprints matched for each of x, r, z, p and Ap (32,768 bytes per vector). Both runs passed spectral convergence, symmetry and reproducibility, failed the iteration-count check, and reported **INVALID** with the same scaled residual mean of 2.21055e-42.

SYMGS took **1.456 s serial and 0.873 s scheduled (1.67×)** across all four grids, including inspection. The finest grid reused its two schedules over 310 calls, spending 0.720 s executing and 0.00618 s inspecting (19.9 µs of inspection per pair, amortized). The three coarser grids ran serially. Time through the report fell from **2.194 s to 1.636 s (1.34×)**. Measured SYMGS time was 1.86× the central prediction of 0.470 s and within the projected 0.468–1.651 s range. The successful executor child exited zero. Evidence is in `.work/_shared/S16-79/serial-16.launch.out` and `.work/_shared/S16-79/executor-16.launch.out`.

## Model before inspection

S16-64 attributes 236.086 s forward and 247.071 s backward to SYMGS on the 104³ input, out of 711.065 s for HPCG and 1,352.45 s pooled. A hypothetical 2× reduction in all sweep time gives 1.51× for HPCG-large and 1.22× for the pool at fixed work. The infinite-speed limits are 3.12× and 1.56× respectively. These sensitivities use the measured seconds and do not change the population B weights. [S16-64 census](autopar-census-2.md)

The frozen input files are `.work/_shared/S16-64/card/HPCG-{small,large}/hpcg.dat`. Each requests one CG set. The HPCG 3.1 sources under `.work/_shared/corpus-build/sources/hpcg-3.1/src/` supply the structure. In `main.cpp:139` there are four grids. `GenerateCoarseProblem.cpp:47-51,97-98` halves each dimension and constructs the coarse matrix and local indices. `GenerateProblem_ref.cpp:137,152-169` numbers x fastest and clips all three neighbor offsets at the grid boundary.

### Dependences and units

The accounting unit is one forward or one backward sweep of one grid. Row work is one indivisible update, including its diagonal read and final store. Each local off-diagonal column read forms an edge between the reader and the unique writer of that column. Orient the edge in serial sweep order. An earlier writer gives a RAW dependence and an earlier reader gives a WAR dependence. There are no inter-row WAW edges within a sweep because each row writes its own entry once. Completing the forward sweep before starting backward also orders the two writes to each entry. The reference row arithmetic is in `ComputeSYMGS_ref.cpp:67-80,86-99`.

For the generated single-rank cube, predict forward level `k=x+2y+4z`, starting at zero. Each earlier neighbor lowers this rank by at least one. At a point with x>0 its left neighbor lowers it by exactly one. With x=0 and y>0 the offset (+1,-1,0) does so, and at x=y=0 and z>0 the offset (+1,+1,-1) does so. Reflection in all three coordinates gives the backward levels. The inspector must derive levels from the actual local column indices, including asymmetric reads.

For side n, W=n³ row updates, span D=7(n−1)+1 row steps and D is also the number of levels. The exact predicted width at k is the coefficient of t^k in the product of the three polynomials Σ(t^(a·j)), with j from 0 to n−1 and a in {1,2,4}. This specifies the full distribution, including both tails. W/D is mean parallelism and mean useful rows per level. A simple persistent team needs D−1 internal barriers per sweep, one more at a forward/backward boundary, and completion before consumers. Mean rows per internal barrier is W/(D−1). A serial fallback incurs no team barriers.

### Work and span on the actual matrices

The host inspector traversed `mtxIndL` after HPCG generated all four matrices and set up local indices. Both sweeps give the same entries and agree with the stencil prediction. The four bounds in each row are max(ceil(W/P),D) at P=15,30,60,240, in unit-cost row steps. Boundary rows have fewer entries. Width medians use the lower middle order statistic. Each barrier time is an estimate from S16-67.

| Side | W | D | Mean width | Median width | Peak width | Work-span bounds | Internal barrier time, ms at 15 / 30 / 60 / 240 |
|---:|---:|---:|---:|---:|---:|---|---|
| 16 | 4,096 | 106 | 38.6 | 44 | 64 | 274 / 137 / 106 / 106 | 0.331 / 0.574 / 1.666 / 1.503 |
| 8 | 512 | 50 | 10.2 | 12 | 16 | 50 / 50 / 50 / 50 | 0.154 / 0.268 / 0.778 / 0.701 |
| 4 | 64 | 22 | 2.9 | 3 | 4 | 22 / 22 / 22 / 22 | 0.066 / 0.115 / 0.333 / 0.301 |
| 2 | 8 | 8 | 1.0 | 1 | 1 | 8 / 8 / 8 / 8 | 0.022 / 0.038 / 0.111 / 0.100 |
| 104 | 1,124,864 | 722 | 1,558.0 | 1,716 | 2,704 | 74,991 / 37,496 / 18,748 / 4,687 | 2.270 / 3.945 / 11.442 / 10.321 |
| 52 | 140,608 | 358 | 392.8 | 429 | 676 | 9,374 / 4,687 / 2,344 / 586 | 1.124 / 1.953 / 5.665 / 5.110 |
| 26 | 17,576 | 176 | 99.9 | 107 | 169 | 1,172 / 586 / 293 / 176 | 0.551 / 0.957 / 2.777 / 2.505 |
| 13 | 2,197 | 85 | 25.8 | 30 | 46 | 147 / 85 / 85 / 85 | 0.264 / 0.460 / 1.333 / 1.202 |

The measured distribution is in sweep order in the `widths=` field of each `GRAPH` record. All grids start and end at width one. The table gives the nearest-rank 90th percentile, internal synchronization count, and average useful rows per synchronization. Nonzeros count all matrix terms visited in a sweep, including the diagonals. Host elapsed times are single measurements and include allocation. At 104³, inspecting and packing both directions took 161.257 ms on the host.

| Side | Width p90 | Internal barriers | Rows per barrier | Nonzeros per sweep | Peak nonzeros in one level | Host inspector ms, forward / backward |
|---:|---:|---:|---:|---:|---:|---:|
| 16 | 64 | 105 | 39.01 | 97,336 | 1,587 | 0.291 / 0.269 |
| 8 | 16 | 49 | 10.45 | 10,648 | 363 | 0.0277 / 0.0272 |
| 4 | 4 | 21 | 3.05 | 1,000 | 75 | 0.0035 / 0.0034 |
| 2 | 1 | 7 | 1.14 | 64 | 8 | 0.0009 / 0.0008 |
| 104 | 2,704 | 721 | 1,560.14 | 29,791,000 | 72,075 | 80.058 / 81.198 |
| 52 | 676 | 357 | 393.86 | 3,652,264 | 17,787 | 10.631 / 10.752 |
| 26 | 169 | 175 | 100.43 | 438,976 | 4,332 | 1.413 / 1.142 |
| 13 | 45 | 84 | 26.15 | 50,653 | 1,056 | 0.1359 / 0.1309 |

The builder visits each sparse row twice in sweep order. It first reads the finalized levels of earlier writers and takes the maximum with constraints already received. It then propagates the current level plus one to later writers. This realizes the original edges directly from indices in O(W + nnz) time. It uses O(W + D) extra space including the packed row list. The frozen small-matrix test uses a directed 3-by-2 stencil. Horizontal and vertical edges come from opposite hazard types and swap roles on reversal.

Host evidence under `.work/_shared/S16-79/run-state/logs/`: `s16_79_stencil_build-20261128-163045.log` (red commit e20da553), `s16_79_stencil-20261128-163431.log` (green), and `s16_79_frozen_graphs-20261128-164003.log` (both frozen inputs, full widths, bounds and inspection times).

### Timing hypothesis

| Term | Formula and inputs | Scope and evidence |
|---|---|---|
| Internal synchronization | (D−1) times 3.149 / 5.471 / 15.869 / 14.314 µs per barrier at 15 / 30 / 60 / 240 workers | S16-67 observed medians, frozen compiler 7fabe5e308c and libgomp, production 7120P full profile. One pinned worker per core at 15/30/60 and four per core at 240. Reported in the machine file under `autopar_runtime_costs.value.barrier`. The 60-worker sample range was 14.521–17.603 µs. R22 sections II–III pp. 1–7 provide production-model context. |
| Level execution | With independent equal-speed workers, c·Σ ceil(width/P), where c is the serial time per row. At 104³ and P=60 there are 19,160 row steps. | S12-31 measured 1.47174 s for one legacy KNC forward/backward pair at 104³. As a scale estimate, equal sweep costs give c≈654 ns. The frozen build, changed traversal and cold/warm state can give a different c. |
| Memory | Matrix payload is 12·(3n−2)³ logical bytes per sweep with doubles and 32-bit local indices. At 104³ this is 357.5 MB before vector traffic, row pointers and scheduling data. | Effective physical bytes and sustained bandwidth for the scheduled traversal are unknown. A memory-limited compute phase with Q bytes of physical traffic and rate B takes Q/B. The reordered rows can amplify cache-line traffic and inter-core sharing. |
| Inspector and dispatch | Pay inspection once per matrix structure and direction. Amortized cost per sweep is inspection time divided by schedule uses. Add team launch/join once per team lifetime. | The schedule survives vector or matrix-value changes for the same access pattern. Rebuild after changes to structure, ordering, dimensions, index mapping or write ownership. |

At 104³ and P=60, the equal-speed scenario predicts 12.5 ms row time plus 11.4 ms internal barriers per sweep. A tenfold slowdown of the parallel row steps from poorer locality or shared resources gives about 137 ms, versus the 736 ms historical serial scale. These scenarios assume warm workers and exclude inspector amortization and team entry/exit. The native measurements below replace the historical per-row estimate for the feasibility decision. [S12-31 real-kernel measurements](s12-31-hpcg.md) · [S16-67 measurements](autopar-runtime-costs.md)

The 16³ frozen serial reference failed HPCG's iteration-count residual tolerance on both host and card in S16-64. It reported 50 iterations for reference and optimized CG, and the native scaled residual mean was 2.21055e−42. The lead resolved the prototype gate on 2026-11-28. Keep the input and all validation checks, report the actual validity result at each size, require bitwise equality with serial at both sizes, and require HPCG validity at 104³. [S16-64 small-input finding](autopar-census-2.md)

### Converting the card measurements to a decision

The instrumented build uses the same source directory as the S16-64 serial build log, `.work/_shared/S15-09/src/hpcg-3.1/src/`, its staged `ComputeResidual.cpp`, and the frozen compiler at `-O3 -march=knc -g -DHPCG_NO_MPI -DHPCG_NO_OPENMP`. Three monotonic timestamps around the original row loops give the two elapsed times on each SYMGS call. Accumulating by matrix and direction gives both call counts and serial seconds. The native inspector runs after the through-report timer stops. Its timer covers level assignment, width counts, prefix offsets and packing ordered row IDs. It excludes matrix construction, statistics and printing.

The lead recorded that the initial 16³ and 104³ card requests stopped before program execution on 2026-11-28. Both requested file collection, which requires DMA transfer helpers unavailable on this card. The replacement launcher forwards the program output over SSH. After timing, the probe prints each final vector's byte count and 64-bit FNV-1a over its native double representations, in element order, for comparison with the prototype. HPCG validity and hexadecimal CG residuals remain separate observations.

Let S(g,d) be the measured mean seconds per serial sweep of grid g in direction d, C(g) its measured pairs of sweeps, and Q(g,d,P) the sum of ceil(width/P) over the actual levels. At the primary 60-core, one-worker-per-core profile use the following estimates.

| Quantity | Formula |
|---|---|
| Serial SYMGS across the full input | Σg C(g)·[S(g,f)+S(g,b)] |
| Parallel row time per sweep | a·S(g,d)·Q(g,d,P)/W(g), with locality and imbalance sensitivity a=1 through 10 |
| Barriers as a fraction of serial sweep work | (D(g,d)−1)·B(P)/S(g,d) |
| Scheduled pair | Add both predicted row times, [D(g,f)+D(g,b)−1]·B(P), and one team entry/join. This includes one forward/backward boundary. The final join supplies completion. |
| Predicted SYMGS across the full input | Σg C(g)·pair(g) + Σg I(g), using serial pair time for fallback grids and one inspection I(g) across both directions of each scheduled grid |
| Predicted whole program | Measured serial through-report time minus measured serial SYMGS plus predicted full-input SYMGS |

The S16-67 entry/join medians at 60 workers are 0.038 ms for a parked team and 2.672 ms after the measured sleep interval. The prediction uses both values, the observed barrier spread, and the measured call counts. A grid whose narrow levels deliver little useful work can remain serial. The 2³ chain always executes serially. A predicted margin below 15% is inconclusive. The row-time sensitivity includes possible transfer and cache-line ownership costs.

### Native serial measurements and feasibility verdict

**Pre-run verdict.** The model favored building the level-scheduled prototype. At 104³ the frozen serial workload spent 485.786 s in SYMGS during 715.142 s through the HPCG report. At 60 workers the formula above predicts 23.332 s including inspection, barriers, team entry and serial fallback, or 252.688 s through the report. Even the adverse scenario predicts 102.324 s in SYMGS and 331.680 s overall. This is enough headroom to test ordinary level barriers first. Both serial processes exited zero. HPCG reported INVALID at 16³ and VALID at 104³. Native evidence is in `.work/_shared/S16-79/serial-{16,104}.launch.out`.

The following values come from one complete native run per input. Serial sweep times are totals divided by observed calls. The percentage columns charge internal barriers at 60 workers to that direction's serial time. The inspector column gives the measured cost of both directions divided by pair calls, in milliseconds per pair.

| Grid | Pair calls | Serial ms forward / backward | Inspect ms forward / backward | Inspect ms per pair | Internal barrier % forward / backward |
|---:|---:|---:|---:|---:|---:|
| 16 | 310 | 2.082 / 2.135 | 2.957 / 3.027 | 0.0193 | 80 / 78 |
| 8 | 310 | 0.230 / 0.205 | 0.325 / 0.317 | 0.00207 | 338 / 378 |
| 4 | 310 | 0.0237 / 0.0168 | 0.0347 / 0.0342 | 0.000222 | 1,408 / 1,979 |
| 2 | 155 | 0.00593 / 0.00150 | 0.00621 / 0.00397 | 0.000066 | 1,872 / 7,389 |
| 104 | 314 | 666.889 / 702.544 | 909.293 / 932.377 | 5.865 | 1.72 / 1.63 |
| 52 | 314 | 77.921 / 79.893 | 108.819 / 113.038 | 0.707 | 7.27 / 7.09 |
| 26 | 314 | 9.282 / 9.430 | 12.876 / 13.443 | 0.0838 | 29.92 / 29.45 |
| 13 | 157 | 1.121 / 1.136 | 1.495 / 1.509 | 0.0191 | 118.93 / 117.32 |

**Predicted milliseconds per pair if scheduled**, including both inspections amortized, the median parked fork/join, and 2D−1 barriers. Row-time multiplier a=1. The 240-worker column assumes four independent workers per core retain the single-worker row rate. It is particularly optimistic. The 2³ row illustrates the cost of scheduling a chain and is always excluded from execution.

| Grid | P=15 | P=30 | P=60 | P=240 |
|---:|---:|---:|---:|---:|
| 16 | 1.038 | 1.398 | 3.546 | 3.267 |
| 8 | 0.378 | 0.603 | 1.654 | 1.580 |
| 4 | 0.160 | 0.266 | 0.734 | 0.748 |
| 2 | 0.065 | 0.106 | 0.283 | 0.340 |
| 104 | 102.156 | 59.900 | 52.128 | 32.852 |
| 52 | 13.707 | 10.096 | 14.955 | 11.914 |
| 26 | 2.545 | 2.736 | 6.092 | 5.414 |
| 13 | 0.753 | 1.087 | 2.826 | 2.644 |

Select one team per scheduled SYMGS call and reuse its team for both directions. Use 15 workers on the small input and 60 on the large one, with serial fallback below 4,096 rows for these experiments. At the selected placements the small grid's 8³ case saves only 13% in the central model and the large grid's 13³ case loses time. Inspection is reusable across all calls to the same unchanged matrix structure, including HPCG's temporary changes to diagonal values during validation.

| Input | Serial SYMGS / whole (s) | Predicted SYMGS (s), P=15 / 30 / 60 / 240 | Predicted whole (s), same worker counts |
|---|---:|---|---|
| 16³ | 1.456 / 2.194 | 0.470 / 0.582 / 1.248 / 1.161 | 1.209 / 1.320 / 1.986 / 1.900 |
| 104³ | 485.786 / 715.142 | 37.534 / 23.192 / 23.332 / 16.111 | 266.891 / 252.549 / 252.688 / 245.467 |

At the selected placements the low-to-adverse scenarios span 0.468–1.651 s SYMGS at 16³ and 22.269–102.324 s at 104³. The low case uses a=1, minimum observed barrier time and parked fork. The adverse case uses a=10, maximum barrier time and sleeping fork. The small input could slow down and supplies an exactness test with modest row work. The large input carries the positive verdict. Any measured prototype gain is opportunity evidence under ADR-0022 point 7. A compiler proposal would still need phase 2 evidence of generality.

### Prototype and timing scope

After HPCG constructs and checks its hierarchy, the prototype attaches one packed schedule for each direction to each eligible matrix. Every sweep on that matrix uses the same pair of schedules, including calls from the reference phase. The independent serial runs above provide the reference for those calls and the final results. The in-tree serial code handles the fallback grids. Each parallel call starts one OpenMP team, partitions each level statically and synchronizes adjacent levels and the change of direction. The implicit team join completes the last backward level. Distinct rows in a level write distinct x entries, and the oriented RAW and WAR constraints put every conflicting read in a different level.

The staged executor uses the forward row body extracted from the frozen source for both sweep directions. It visits columns in their original order, including the diagonal, and applies the original diagonal correction and division. The remaining HPCG translation units retain their serial flags and checks. In the frozen KNC disassembly the serial and scheduled inner loops both use scalar x87 multiply and subtract (`fmull`, `fsubrp`), followed by the diagonal multiply, add, divide and double store. Neither path contracts the row operations into FMA. This experiment assumes HPCG's fixed matrix structure, disjoint vectors and ordinary arithmetic environment.

The prototype's `PAIR` records give call counts, scheduled team size, execution seconds and one-time inspection seconds for each matrix. For total SYMGS cost, sum execution and inspection across the four matrices. The through-report timer includes both costs and the original solver checks, and ends before printing the vector fingerprints. The five vector lengths and fingerprints, every CG phase's iteration count and hexadecimal residuals, and the native validity report are the comparison fields.

**Host comparison.** With Cygwin g++ and four workers, serial and scheduled runs agreed on all three CG records, all five vector lengths and fingerprints, and the full set of HPCG check results at each size. Both host arms reported VALID at both sizes. The separate frozen card serial run reported INVALID at 16³. Host SYMGS including inspection took 9.022 s scheduled versus 0.066 s serial at 16³ and 113.118 s versus 32.901 s at 104³. The host experiment establishes output agreement and shows a slowdown in this environment. The timing prediction above uses KNC barrier costs and the frozen KNC serial throughput. Evidence is in `.work/_shared/S16-79/run-state/logs/s16_79_executor_host_compare-20261128-202957.log`. The frozen executor passed KNC lint.
