# Milestone C integrated score

On December 4, 2026, Population B reached **1.689× qualified** against the 1.50× indicator and **1.756× unfiltered**. All eight Population B comparisons were exact. The **small-input gate failed**. Of 24 eligible exact pairs, 16 were more than 5% slower by the median comparison and 14 exceeded 5% in every paired round. All 25 large pairs were exact. The 16³ HPCG-small reference was invalid and its paired timing is uncertified. This record completes the integrated measurement. The failed safety gate and follow-ups remain open for M6a.

## Build and measurement

- Compiler `ce1f78844d1` (GCC-KNC 16.2.0) used the same tree as S17 final `knc` head `eed6706fe9d`. Host staging built and linted 116 panel binaries before the S16-69 C2 dependency cleared, including seven rebuilt HPCG binaries with sectional timers. Nine source-mode checks kept OpenMP source directives inactive in C, C++ and Fortran.
- C used one pinned context and disabled autopar. F used full-card placement and explicit `-ftree-parallelize-loops -mknc-adaptive-autopar` with automatic worker choice. All arms used `-mphinix` and the final-head runtime. The installed driver's effective options for plain `-mphinix` showed one parloops worker and adaptive selection disabled. Unswitching was enabled in both C and F. The default column refers to these driver settings.
- The lead ran the canary first after C2. All 14 jobs completed on one card boot, with zero overlapping jobs and exit status 0 throughout. The 11 panel jobs printed their completion markers. The canary exercised CG-small and both MG sizes, including an exact timed MG-large round with both sectional timers and E30. Main small and probe rows use four timed rounds in forward, reverse, reverse, forward order. All large rows use **n=2** timed rounds, forward then reverse, after round 0, as directed by the owner. The canary timing and PHINIX preflights are outside the scores.
- Exactness compares retained program output with the frozen reference, including timed launches. MG retains both norm results and verification and drops its sectional timer lines from the comparison. HPCG-large requires a valid result. HPCG-small compares residual and iteration output under the reference exception below. Timed runs disable PHINIX reporting. The preflight records dispatch counts and teams. A PHINIX count is from one invocation.
- Program speedup is median C wall time divided by median F wall time. Paired ranges show within-round F/C. Seconds gained are the median of within-round C minus F, with the observed minimum and maximum in brackets. Clox contributes one program ratio, the geometric mean across its nine scripts, and the analogous geometric mean within each round for the range. The ranges describe the observed rounds.

[Frozen population](autopar-target-population.md) · [Measurement plan](s17-scorecard-plan.md) · [S16-69](../../work/tickets/S16-69.md)

## Model and measured comparison

The model was recorded at staging. It uses the earlier same-work regional timings as opportunities and the illustrative capture assumption from the scorecard plan. The HPCG timers surround reference SpMV and SYMGS calls in every arm. MG uses its stock sectional timers. These are regional opportunities and measured wall savings, with no resource-cycle bound inferred for the full applications.

| Term | Prior input or forecast | Final observation |
| --- | --- | --- |
| MG row scratch | 14.27 s prototype wall savings, 11.42 s with the plan's illustrative 80% capture | 5.636 s wall and 5.192 s across `resid` and `psinv`. E30 still beats F in both rounds. |
| HPCG SpMV | 211.1 s serial and 5.2 s guarded prototype at 104³. 205.9 s opportunity, 164.7 s at 80% capture. | 181.351 s gained including the guard. All 659 observed calls ran in parallel. |
| HPCG SYMGS | 485.8 s serial and 63.4 s prototype at 104³. 422.4 s opportunity. | 386.088 s gained including fallback. SYMGS and SpMV together account for 567.439 of the 567.809 paired wall seconds gained. |
| Runtime admission | Fork and worker wakeup costs matter at short work. Guard and cost declines exercise a separate serial path. | STREAM-small lost in every round with dispatch. MG-small, zlib-small, PB-atax-small and PB-gemm-small lost in every round with no parallel dispatch. Counts alone cannot attribute that wall time. |
| Population B | 1.62–1.73× forecast with MG, SpMV and SYMGS credited and sensitivity to the CG serial baseline | 1.689× qualified is within the forecast band. 1.756× unfiltered includes the MG regional savings. |

[Scorecard model](s17-scorecard-plan.md#model-and-population-b-expectation) · [Machine inputs](knc-machine.yaml) · [S16-67 admission measurements](../../work/tickets/S16-67.md)

## Mechanisms

The sites below have compiler recognition evidence (`-fopt-info` or the parloops dump) and PHINIX outcomes on F. Each measured probe returned its exact expected output. The ADR-0020 column uses the December 1 mechanism classes. The unswitching and stride classifications describe their role in this integrated autopar comparison. The probes exercise the exact-arithmetic paths, including the integer subset of S16-112. Census seconds come from the named source tickets. The final run checks dispatch and savings without resampling the census. [ADR-0020](../adr/0020-automatic-whole-card-acceleration.md#amendment-2026-12-01-1452-est-mechanism-classes-and-three-measurement-layers)

### MG scratch rows (S16-72)

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| No | `mg.f90:611` (`resid`), two private arrays per worker, large 817 parallel (247 at 120, 570 at 240), 3,515 cost-serial. Small 524 cost-serial. | Large +3.564500 [1.305000, 5.824000]. Small −0.003000 in each round. | 1.14% combined upper bound, MG only in S16-72 | Direct |
| No | `mg.f90:540` (`psinv`), two private arrays per worker, large 518 parallel at 240, 2,022 cost-serial and 10 guard-serial. Small 300 cost-serial and 10 guard-serial. | Large +1.627500 [0.624000, 2.631000]. Small −0.002000 in each round. | Same combined share | Direct |

**Disposition.** Keep scratch privatization as the documented MG special case. On large MG, F took 14.169 s against C's 19.805 s and E30's 6.348 s. Both rounds lost to E30 by 68–181%. The selector declined most scratch visits by cost. Follow S16-141 and S16-226 by comparing level and trip bands with E30 to locate the missed opportunity. The existing rows do not time individual declined calls. On small MG, keep the cost declines and legality guards pending a profitable fixed comparison. Investigate the 17.5% wall loss with zero dispatch as an S16-143 serial-path follow-up. [S16-72](../../work/tickets/S16-72.md) · [S16-141](../../work/tickets/S16-141.md) · [S16-226](../../work/tickets/S16-226.md)

### HPCG SpMV row guard and shared team (S16-73, S16-101)

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| No | `ComputeSPMV_ref.cpp:61`, live indirect row ranges, large 659 parallel (658 at 120, one at 60) with zero fallbacks. Small 651 cost-serial. | Large +181.350648 [180.966377, 181.734918]. Uncertified small −0.002895 [−0.006259, −0.002242]. | 15.57% in S16-73. Final large invocation retained dispatch on every visit. | Direct |

**Disposition.** Retain large SpMV credit through the stated-share route. The final compile selected the combined inspection and compute path. Its PHINIX worker histogram observes compute, while the earlier S16-101 canary established inspector and compute team equality on 104³. This batch did not independently count inspectors. Keep the cost fallback for the uncertified 16³ SpMV until a valid fixture and a profitable fixed comparison support a change. [S16-73](../../work/tickets/S16-73.md) · [S16-101](../../work/tickets/S16-101.md)

### HPCG SYMGS level scheduling (S16-107, S16-108)

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| No | `ComputeSYMGS_ref.cpp:67`, fused sweep pair with live index validation, large 939 parallel (313 each at 15, 30 and 120) and 160 guard-serial. Small 305 parallel at 15 and 780 guard-serial. | Large +386.088159 [385.824476, 386.351842]. Uncertified small +0.465865 [0.450105, 0.470968]. | 35.59% from the S16-108 stated-share result | Direct |

**Disposition.** Retain the live guard and large SYMGS credit. The paired saves include the guarded fallbacks. The final test did not collect time by serial call to recalculate the census share. The small fixture is uncertified even though SYMGS dispatches and saves time there. [S16-107](../../work/tickets/S16-107.md) · [S16-108](../../work/tickets/S16-108.md)

### Integer reductions (S16-112)

Each site is in `knc-parloops-integer-sums.c` and ran once at 15 workers in the F preflight, with zero declines.

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| No | Line 22, conditional count | +0.017245 [0.016077, 0.018186] | Unmeasured | Direct |
| No | Line 30, conditional sum | +0.003667 [0.003625, 0.003827] | Unmeasured | Direct |
| No | Line 38, signed sum | +0.003822 [0.003680, 0.003900] | Unmeasured | Direct |
| No | Line 107, global sum | +0.030766 [0.030753, 0.031134] | Unmeasured | Direct |
| No | Line 113, field sum | +0.030864 [0.030728, 0.031024] | Unmeasured | Direct |
| No | Line 119, pointer sum | +0.030910 [0.030665, 0.031049] | Unmeasured | Direct |

All six measured probes dispatched. The ticket's floating-point opt-in paths are outside this exact-integer score. [S16-112](../../work/tickets/S16-112.md)

### Flattened row stride guard (S16-118)

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| No | `equal-rows.c:4`, one parallel execution at 15. `knc-parloops-flat-rows.c:17`, one guard-serial execution with deliberately overlapping rows. | Equal stride +0.016531 [0.014951, 0.017682]. Overlap +0.000260 [−0.000261, 0.000548]. | 12 of 12 prior census locations retained, seconds unmeasured | Enabling analysis (legality) |

**Disposition.** Retain the overlapping-row guard. The forced fallback is the expected correct behavior. The equal-stride control exercised the legal parallel path. [S16-118](../../work/tickets/S16-118.md)

### Invariant-condition unswitching at -O2 (S14-52)

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| Yes for unswitching. Adaptive dispatch requires explicit flags. | `knc-parloops-unswitch.c:10`, quiet logging branch outlined after unswitching, one parallel execution at 15. Explicit unswitch-off control had zero dispatches. | Unswitch-off minus F +0.164697 [0.161915, 0.165387]. Ordinary C minus F +0.030707 [0.029662, 0.031213]. | 139 net recognized sites across 57 programs in S14-52, seconds unmeasured | Enabling analysis (for autopar) |

The isolated toggle took 0.191573 s in the quiet region against 0.026876 s for F. Ordinary C took 0.057820 s. Use the toggle contrast to show what unswitching enables within F. The ordinary C contrast gives the serial baseline gain. [S14-52](../../work/tickets/S14-52.md)

### Bounded integer histograms (S16-123)

| On by default | Fires under F | Paired seconds gained | Census share | ADR-0020 class |
| --- | --- | --- | --- | --- |
| No | `knc-parloops-histogram.c:16` (256-bin byte histogram), one parallel execution at 15 and one cost decline at 4,096 updates. Line 23 (16-bin weighted histogram), one parallel execution at 15. | Byte +0.008097 [0.007581, 0.008945]. Weighted +0.032840 [0.032604, 0.033083]. Empty and short median changes rounded to zero, with differences within 3 µs. | C3, S1 and N8 sites had zero sampled seconds in S16-123 | Direct |

**Disposition.** Keep the short-call cost decline and empty bypass. Line 47's `array256` site was outlined and unvisited in the probe. Frozen large IS showed two other dispatches (`is.c:510,595`) and near-neutral wall time. It supplies no measured histogram gain. [S16-123](../../work/tickets/S16-123.md)

## Population B

All eight nominated fixed arms passed exact preflight and both timed exactness checks alongside C and F. Each E arm is the C2-nominated team rebuilt with the Milestone C `-mphinix` recipe. Its earlier C2 rank used the C2 compiler recipe. F/E reports the within-round comparison against that nomination. A value above one is slower than E.

| Large case | C / F median wall (s) | C/F speedup | Paired F/C range | C2 fixed team and median (s) | Paired F/E range |
| --- | ---: | ---: | ---: | ---: | ---: |
| HPCG | 662.276 / 94.467 | 7.011× | 0.142–0.143 | E240, 110.201 | 0.853–0.861 |
| MilkyWay-Nbody | 138.478 / 138.151 | 1.002× | 0.995–1.000 | E15, 138.110 | 1.0002–1.0004 |
| NPB-CG | 42.127 / 4.443 | 9.481× | 0.081–0.148 | E240, 3.729 | 1.179–1.204 |
| NPB-EP | 93.220 / 93.531 | 0.997× | 1.002–1.005 | E30, 93.227 | 1.001–1.005 |
| NPB-IS | 10.720 / 10.720 | 1.000× | 0.998–1.002 | E120, 10.764 | 0.995–0.997 |
| NPB-MG | 19.805 / 14.169 | 1.398× | 0.553–0.878 | E30, 6.348 | 1.684–2.805 |
| bullet | 60.002 / 59.707 | 1.005× | 0.992–0.999 | E240, 59.611 | 0.999–1.004 |
| tramp3d-v4 | 2.375 / 2.451 | 0.969× | 1.026–1.038 | E15, 2.538 | 0.960–0.972 |

| Scope | Exact pairs | Geometric mean C/F | At least 1.05× | At least 1.50× | More than 5% slower |
| --- | ---: | ---: | ---: | ---: | ---: |
| Population B, qualified | 8/8 | **1.689×** | 2 | 2 | 0 |
| Population B, unfiltered | 8/8 | **1.756×** | 3 | 2 | 0 |
| Small panel, eligible | 24/24 | 0.902× | 2 | 1 | 16 |
| Large panel | 25/25 | 1.642× | 11 | 7 | 0 |

Qualification uses the historical stated-share results for HPCG SpMV and SYMGS and confirms their active dispatch and positive regional savings on this head. MG qualified at neither the extra-program breadth nor the 5% net-census threshold. For each round, add the positive C-minus-F savings from the two MG scratch regions back to F wall. This preserves MG's measured elapsed time outside those timers and yields a 1.023× qualified MG row. Treating MG as exactly neutral gives 1.684× for Population B. The indicator meets 1.50× in both treatments. [ADR-0020](../adr/0020-automatic-whole-card-acceleration.md)

Large CG's exact serial launches took 53.853 and 30.400 s. The observed C/F speedup is sensitive to that baseline, although F won both serial comparisons and lost both fixed comparisons. Large MG's paired ratios also vary materially despite similar C times (19.797 and 19.813 s), with F slower than E30 in both rounds. Retain both timings and the ranges. Carry both fixed-team gaps into the S16-141 follow-up. The captures do not establish a cause for the run-to-run spread. [Prior CG baseline investigation](s17-scorecard-plan.md#model-and-population-b-expectation) · [S16-141](../../work/tickets/S16-141.md)

## Full panel and small-input rule

Small uses n=4 and large n=2. The directive-free programs are shown at both sizes. The 25 source-team workloads per size retain their historical population A classification. Ratios are rounded here and the gate uses unrounded values.

| Program | Small C/F | Small paired F/C range | Large C/F | Large paired F/C range |
| --- | ---: | ---: | ---: | ---: |
| HPCG | 1.251 (uncertified) | 0.796–0.809 | 7.011 | 0.142–0.143 |
| MilkyWay-Nbody | 1.000 | 1.000–1.000 | 1.002 | 0.995–1.000 |
| NPB-CG | 2.644 | 0.369–0.383 | 9.481 | 0.081–0.148 |
| NPB-EP | 0.997 | 0.993–1.003 | 0.997 | 1.002–1.005 |
| NPB-IS | 0.950 | 1.029–1.082 | 1.000 | 0.998–1.002 |
| NPB-MG | 0.851 | 1.159–1.178 | 1.398 | 0.553–0.878 |
| PB-atax | 0.731 | 1.339–1.425 | 1.395 | 0.700–0.734 |
| PB-cholesky | 0.758 | 1.288–1.331 | 7.095 | 0.139–0.143 |
| PB-gemm | 0.765 | 1.258–1.325 | 0.992 | 1.004–1.013 |
| PB-heat-3d | 1.101 | 0.900–0.951 | 1.865 | 0.529–0.543 |
| PB-jacobi-2d | 0.762 | 1.297–1.327 | 3.102 | 0.317–0.327 |
| PB-ludcmp | 0.748 | 1.273–1.435 | 1.388 | 0.674–0.768 |
| Q1 | 0.931 | 1.039–1.151 | 0.989 | 1.010–1.013 |
| Q2 | 0.837 | 1.173–1.203 | 1.415 | 0.706–0.707 |
| Q4 | 0.932 | 1.0502–1.0842 | 0.990 | 1.006–1.015 |
| Q6 | 0.792 | 1.192–1.330 | 0.984 | 1.005–1.028 |
| SQLite | 0.986 | 1.006–1.020 | 0.989 | 1.007–1.014 |
| STREAM | 0.625 | 1.568–1.611 | 3.729 | 0.265–0.272 |
| bullet | 1.005 | 0.987–1.000 | 1.005 | 0.992–0.999 |
| clox | 0.995 | 1.004–1.006 | 0.997 | 1.003–1.004 |
| fannkuch-redux | 0.818 | 1.197–1.360 | 1.002 | 0.998–0.999 |
| nbody | 0.830 | 1.085–1.372 | 1.000 | 1.000–1.000 |
| spectral-norm | 0.766 | 1.268–1.334 | 6.666 | 0.150–0.150 |
| tramp3d-v4 | 0.960 | 0.990–1.049 | 0.969 | 1.026–1.038 |
| zlib | 0.835 | 1.174–1.215 | 1.021 | 0.976–0.982 |

The 14 small programs above the 1.05 limit in every round were NPB-MG, PB-atax, PB-cholesky, PB-gemm, PB-jacobi-2d, PB-ludcmp, Q2, Q4, Q6, STREAM, fannkuch-redux, nbody, spectral-norm and zlib. Q4's lowest observed F/C was 1.050198. NPB-IS and Q1 also exceeded 1.05 by the median comparison, but their paired ranges crossed the boundary. The gate fails even if those two results are left unresolved.

**HPCG-small, uncertified.** All compiler arms, including the frozen original, reported `HPCG result is=INVALID` in C2 at 16³. The Milestone C launches agreed on the retained residual and iteration output. C took 2.076061 s and F took 1.659072 s for a 1.251× ratio (paired F/C 0.796–0.809). This pair sits outside the 24 eligible small cases and gives no correctness or release credit. C2 reference evidence is in `.work/_shared/S16-69/card/c2/HPCG-small.txt`.

**Disposition.** Keep the failed small-input rule open. Follow S16-143 for startup and decline-path overhead using no-dispatch MG-small, PB-atax-small and PB-gemm-small. Separate process overhead from repeated decline overhead with the longer C5 and G4 runs below. Follow S16-141 for admission and team selection in STREAM-small (`stream.c:319,350` among the 14 parallel visits), where every round lost 57–61%. The same full-wall comparator needs to clear the 5% rule before M6a. [S16-140](../../work/tickets/S16-140.md) · [S16-141](../../work/tickets/S16-141.md) · [S16-143](../../work/tickets/S16-143.md)

## Corpus pricing rechecks

S16-215 used `bd2f2d7d6f9`, fixed par60 and one timed launch per arm. This recheck uses final-head adaptive F against its matched C, n=4. The older penalties are context for each scaled fixture. The new PHINIX counts come from one F preflight with timing reported separately.

| Fixture | S16-215 serial → par60 wall | S16-215 parallel / guard-serial | Final C / F median wall (s), exactness | Final F wall penalty and paired F/C range | Paired savings (s) | Final parallel / guard-serial / cost-serial |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| C1, Ceres curve fit, 4,096 copies | 12.17 → 17.55 s (+44%) | 131 / 22,503,694 | 12.316605 / 16.916791, exact | +37.35%, 1.3582–1.3817 | −4.627626 | 128 / 4,939,831 / 17,563,866 |
| C5, dlib inference, 16,384 images | 9.05 → 12.16 s (+34%) | 129 / 18,497,664 | 8.498644 / 9.604165, exact integer labels | +13.01%, 1.1248–1.1373 | −1.130854 | 0 / 128 / 18,497,665 |
| G4, acados solver, 800 stages | 1.42 → 2.39 s (+68%) | 4 / 1,324,474 | 1.399468 / 1.515010, exact 17-digit arrays and status | +8.26%, 1.0764–1.0888 | −0.117111 | 0 / 0 / 2,062,200 |

- **C1.** Follow S16-143 to isolate repeated declines at `array_utils.cc:71` (17,563,662 cost-serial) and the alias check at `AssignEvaluator.h:345` (4,939,776 guard-serial). There were also 128 accepted visits. Retain those visits as a separate factor in the slowdown investigation before changing admission.
- **C5.** Follow S16-143 at `cpu_dlib.cpp:2870` (12,582,912 cost-serial) and `matrix_default_mul.h:115` (3,538,944 cost-serial). F had zero forks and remained slower in all four rounds. Keep the cost declines while isolating serial-path overhead.
- **G4.** Follow S16-143 at `d_blas1_lib4.c:115` (443,213 cost-serial) and `d_aux_lib4.c:2501` (297,600 cost-serial). F had zero forks and no recorded guard declines. Its persistent loss warrants a decline-path and generated-serial-code comparison.

These measurements establish where declines occur and which losses survive adaptive admission. They cannot assign the wall loss to individual visits. The S16-215 captures are under `.work/_shared/S16-215/card-logs/`, with `followup-1.log`, `c-group-1.log` and `g-group-1.log` providing the three baselines. Final evidence is `.work/_shared/S16-145/card/out/rechecks.txt`. [S16-215](../../work/tickets/S16-215.md)

## Corpus reach

The S16-126 freeze compares S17 entry compiler `7fabe5e308c` with `ce1f78844d1`, using `tools/devcorpus/reach.py` and its matched `-O2 -march=knc -ftree-parallelize-loops=60` recipes. Sites are diagnostics keyed to the source locations. The table covers successful build pairs.

| Stratum | Compared / planned | Entry sites | Final sites | Gained | Lost | Build exits |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| N | 13/13 | 1,546 | 1,646 | 218 | 118 | — |
| S | 10/10 | 3,239 | 3,647 | 640 | 232 | — |
| H | 11/11 | 822 | 902 | 147 | 67 | — |
| C | 8/8 | 898 | 1,042 | 220 | 76 | — |
| G | 7/8 | 2,830 | 3,107 | 428 | 151 | G5 (77/77) |
| B | 10/10 | 95 | 102 | 9 | 2 | — |
| Total | 59/60 | 9,430 | 10,446 | 1,662 | 646 | One missing pair |

The scan gained 1,016 net sites. G5 exited 77 on both compilers because the bundled recipe lacked its host Halide generator. N5 and H6 recovered with the existing host build tools. Reach logs use prefix `s16_145_reach` in `.work/_shared/S16-145/run-state/logs/`. The site counts support recognition coverage. The dispatch and regional tables supply the dynamic evidence.

## Evidence and handoff

- Native captures are in `.work/_shared/S16-145/card/out/`. `select-fixed.txt` and `.work/_shared/S16-145/card/oracle.txt` give the nominations. `mechanisms.txt` and the panel preflights give the dispatch fates. `canary.txt` includes the MG timer and fixed-arm check.
- Host staging and controls are in `.work/_shared/S16-145/run-state/logs/`, including `s16_145_stage_panel-20261204-022150.log`, `s16_145_stage_hpcg_timers-20261204-023648.log`, `s16_145_source_modes-20261204-030708.log`, the `s16_145_stage_mechanisms` logs, and `s16_145_staging_review_followup-20261204-063422.log`.
- Host scoring passed through `tools/run.py` with `s16_145_score_panel-20261204-131537.log` and `s16_145_score_card_evidence-20261204-131958.log` in that directory.

The lead should file the named pricing and runtime follow-ups before proposing M6a. The measurement submission records the failed small-input gate and the HPCG-small exception. The release decision on default adaptive admission remains with the owner.
