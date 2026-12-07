# S16-72 · Class A MG row scratch

## Phase 1 result, 2026-11-29

The repaired hand prototype ran class A **3.09× faster end to end** on the full KNC card. Both runs passed NPB verification. With one serial worker and 60 candidate workers, the final L2 norm bits were `3EC4699CB9D973EE` and the maximum norm bits were `3F527DEDB08CF048` in both arms. Both printed `0.2433365309069E-05` for “L2 Norm is” and `0.1977157775067E-12` for “Error is”.

| Timing scope | Serial (s) | Repaired prototype (s) | Speedup |
| --- | ---: | ---: | ---: |
| Residual kernel (`resid`) | 8.059 | 0.582 | 13.85× |
| Smoother kernel (`psinv`) | 3.506 | 0.094 | 37.30× |
| Both kernel sections | 11.565 | 0.676 | 17.11× |
| NPB benchmark timer | 14.091 | 3.192 | 4.41× |
| Full process, including initialization | 21.112286 | 6.838246 | 3.09× |

These are single-run measurements of the hand-written opportunity under ADR-0022 point 7. Each arm ran once after the diagnostic processes exited. The card log recorded successful exits and no overlapping jobs. The guarded model predicted 7.99 s wall, 1.17 times the measurement. The observed wall time was 0.17 s below the fast end of its 7.01–9.46 s sensitivity range. There is no separately timed output row for assessing the one-core twin prediction. The native comparison and timings are in `../_shared/S16-72/card-exact.out`, lines 44–166. The Phase 2 compiler results are recorded below.

## Selection evidence, 2026-11-28

| ADR-0020 amendment 2, point 8 | Phase 1 evidence |
| --- | --- |
| Phase and serial share | In S16-64, class A spent 10.882 s in the outer `resid` nest and 4.461 s in `psinv`, about 72.2% of 21.242 s process wall time. Across both sizes these sites account for 15.381 s of 1,352.454 s pooled (1.137%). These are exclusive PC-sample estimates. |
| Legality obstacle | The reduction check rejects writes through the same row scratch on successive outer iterations. Each row writes both arrays on 1 through n1, then reads indices in that interval. No scratch pointer escapes, and the next row overwrites every element it reads. Both arrays die at function return. |
| Demonstrated manual acceleration | The exact class-A prototype accelerated the two kernel sections by 17.11× and the full process by 3.09×. |
| Memory and synchronization | Two arrays of 259 doubles cost 4,144 B per worker before padding, or 248,640 B for 60 workers. Reuse the stack frame across a worker's planes and rows. Join before the boundary exchange. No communication between rows. |
| Applicability | The census source review below identifies two further MG nests, a conditional Bullet example and counterexamples in other programs. Only the two selected MG regions enter the speed model. |
| Smallest exact prototype | Generate serial and candidate sources from the S16-64 NPB 3.4.2 input. Enable a static parallel DO on i3 only in the two candidate routines, with private induction variables and the two private arrays. Omit the upstream collapse clause. Keep every other OpenMP sentinel inactive, including conditional Fortran lines. Use the same compilation and FP settings for both arms. |
| Compiler changes required later | In GIMPLE/parloops, prove a bounded nonescaping temporary, coverage of every read by a same-iteration definition on every path, no observable live-out, legal remaining dependences and call effects. Put the temporary in the outlined worker and retain a serial path when a necessary range or alias guard fails. |
| Vectorization | The repaired linked worker bodies retain full-width stencil updates at `0x401558` (resid) and `0x401fe0` (psinv). The scratch producers retain the serial x87 accumulation order and precision. |

The class-A driver allocates separate u, v and r fields. At intermediate levels, `mg.f90:489` passes the **same** r slice as both v and r. Each update reads v at precisely the output cell before overwriting it. All neighbor reads come from the separate u field. In `psinv`, only the worker owning a cell reads and updates u there. Periodic halo updates occur in `comm3` after completion. A compiler proof must distinguish exact same-cell overlap from shifted overlap. Preserve the original expression order and contraction behavior. An implementation also needs to account for an observable FP environment before treating a general region as ADR-0022 category A.

## Model

The fixed work is the full class-A process, including startup. The default grid has 256 interior planes × 256 rows × 256 columns, eight levels down to two interior cells per dimension, and four timed V-cycles. Counting `mg.f90:214–257,465–500` gives 42 residual and 40 smoothing calls including startup, of which 33 and 32 are inside the benchmark timer. The finest level accounts for 12 residual and five smoothing calls over process lifetime. Use process wall time for end-to-end and the existing `timer.flag` section timers for each kernel. Their counters reset after startup. The printed `mg-resid` subtotal overlaps `resid`.

| Term and unit | Inputs and assumptions | Value |
| --- | --- | --- |
| Finest-level output loop, one worker | S16-64 linked serial class A, s16base 7fabe5e308c. For eight outputs, resid executes 10 unpack loads, three adds (two memory operands), three fused operations, two pack stores and three scalar control instructions. Psinv executes 14 unpack loads, four adds (one memory operand), three fused operations, two pack stores and three control instructions including a memory compare. | 21 and 26 instructions per eight cells respectively. The producer pass and tails are separate. |
| Conditional one-core bound, core cycles per 256-cell output row | knc-twin 0.4.0, `card-7120-measured`, one context, 32 trips through the actual linked loops. Both bind on `per_context_issue_spacing`. | Resid 1,023 (core issue 512, L1 port 448). Psinv 1,343 (core issue 672, L1 port 576). |
| One-core prediction, same row | Fixed L1 hits, all branches predicted, aligned scenario grid bases, disjoint modeled streams, hot code. No inter-thread latency hiding. The adapter preserves instruction bytes and dependencies. | Resid 1,665 cycles (673 dynamic instructions), psinv 2,081 (833). Both statuses `ok`, unsupported lists empty, bounds `conditional_bound`, simulations `unvalidated_scenario_estimate`. |
| Row and plane traffic | The finest scratch producer reads eight doubles and writes two per column. Scratch writes per row are 4,128 B. The consumer uses five scratch values per residual cell or four per smoothing cell. Its stores cover 2,048 B per row. | These are logical accesses. A 258-double row has a 2,064 B stride and shifts by 16 B modulo 64. Shared stencil streams, split accesses, false sharing at plane boundaries, write allocation and eviction determine cache/DRAM traffic. Page backing and achieved bandwidth are unknown. |
| Capacity | `knc-machine.yaml` keys `cache_line_bytes`, `l1_data_capacity`, `l2_physical_capacity`. Verified architectural geometry, R01 pp. 22–23, applied to the production project card. | 64 B lines, 32 KiB L1D and 512 KiB L2 per core. Worker scratch competes with the stencil streams. Verify actual frame size and alignment in the outlined code. |
| Parallel span | Full production 7120 profile, 60 cores × one pinned worker, serial arm one worker. Static distribution of finest planes gives at most five planes per worker and 1,280 rows on the longest path. Coarser levels have fewer planes than workers. | Assuming the same full-width output trace and 1.238 GHz, the finest updates alone give conditional lower terms of 1.005 s serial and 0.0196 s parallel across all calls. Uses `runner_compute_cores` and `characterization_core_clock` (reported S6-03). No card clock or profile emulation assumed for other models. |
| Team cost | S16-67 / `knc-machine.yaml` `autopar_runtime_costs`, 60 cores × one thread. Median warm static split with 4,096 iterations 43.9 µs, cold fork 2.67 ms, barrier 15.9 µs. Static split includes fork/join. | About 3.6 ms over 82 calls if all resemble warm splits. Cold starts and arrival skew can increase this. No separate barrier charge on top of a measured fork/join. |

Twin artifacts and complete parameter/assumption tables are in `.scratch/{resid,psinv}-{bounds,simulate}/`. Calibration status is `imported_microbenchmarks_with_compiled_heldout_check`. These stencil loops have no validated shape. Simulation assumes zero for unspecified data, resident instruction cache, fixed memory levels, the profile's prefix and branch rules, and no extra bypass or loop-alignment penalty. Limiting constraints in context cycles were spacing 608 and dependency 448 for resid, and spacing 768, dependency 480 and store interlock 64 for psinv. The 52-cycle cold-start dependency estimates are excluded from the floor.

For a premeasurement sensitivity, use 5× to 30× effective regional scaling, with 10× as the working prediction. The upper scenario is informed by S16-41's broader manual run. The lower scenario allows cache pressure, duplicate plane traffic and idle workers on coarse levels. These are assumptions about parallel efficiency. The census leaves 5.898 s outside the selected regions. Applying those factors to the 15.344 s class-A baseline gives **0.51–3.07 s** for the two regions on the census timing scope, and **6.41–8.97 s** end-to-end (2.37–3.31×). At 10× the prediction is 7.43 s, or 2.86×. The Amdahl ceiling is 3.60× if other phases retain their cost. The one-core row predictions exclude scratch production and cache misses and cannot predict full-card bandwidth.

The premeasurement acceptance gate required NPB verification, an exact match for both final norm bit patterns and the printed L2 norm and “Error is” fields. The first candidate failed this gate. The repaired measurements above meet it.

### Grid-level decision after lead review

The hand prototype takes the parallel path in `psinv` at 64 or more interior planes. In `resid` it also requires the finest level (`k == lt`). Every coarse-grid same-cell v/r call executes the original serial loop, without entering an OpenMP region. The only parallel residual callers use three separately allocated top-level fields. Small smoothers also branch directly to the serial nest.

The table estimates serial time **per call** by dividing each kernel's class-A census seconds by its total interior cell updates over the process (213,310,272 for resid, 95,869,800 for psinv), then multiplying by the level volume. It assumes constant cost per cell. Halo work, vector tails and cache residency make the smallest estimates uncertain. The matching S16-67 one-worker-per-core medians are 37.9 µs for a parked fork/join, 43.9 µs for a warm static split with 4,096 iterations, and 2.67 ms for a cold fork/join. The cold measurement includes dispatch after a 350 ms idle interval. It is a conservative threshold for choosing work, not a measured state of MG.

| Interior side | Cells/call | Process calls resid / psinv | Estimated serial µs resid / psinv | Prototype resid / psinv |
| ---: | ---: | ---: | ---: | --- |
| 2 | 8 | 0 / 5 | — / 0.37 | — / serial |
| 4 | 64 | 5 / 5 | 3.26 / 2.98 | serial / serial |
| 8 | 512 | 5 / 5 | 26.1 / 23.8 | serial / serial |
| 16 | 4,096 | 5 / 5 | 209 / 191 | serial / serial |
| 32 | 32,768 | 5 / 5 | 1,672 / 1,525 | serial / serial |
| 64 | 262,144 | 5 / 5 | 13,373 / 12,198 | serial / parallel |
| 128 | 2,097,152 | 5 / 5 | 106,989 / 97,594 | serial / parallel |
| 256 | 16,777,216 | 12 / 5 | 855,911 / 780,752 | parallel / parallel |

At 32 planes even the estimated serial smoother costs less than one cold fork. At 64 planes a static split gives the busiest worker two planes, with approximately 11.8 ms of serial work saved before dispatch cost. The selected paths make 27 parallel calls across the process, including startup. They represent an estimated 14.724 of the 15.344 census seconds, leaving 0.620 s of kernel work serial. With these guards, the 10× regional scaling assumption predicts **7.99 s process wall (2.66×)** and **2.09 s** in the two kernels over the process lifetime. The 5–30× sensitivity gives 7.01–9.46 s wall (2.24–3.03×). These kernel estimates include startup, which the NPB section timers exclude.

### Initial build and assembly

`tools/s16_72/stage.py` builds both arms with the installed GCC-KNC 16.2.0-5, revision 975d3a900ea6. Both use `-O3 -march=knc -g -fopenmp` for the MG translation unit and share serial support objects. Both print the binary64 bit patterns for final L2 and maximum norms after stopping the benchmark timer. The private build changes only the two selected nests. On the linked candidate, the worker prologues align the stack to 64 B and reserve 4,736 B for resid and 4,672 B for psinv, in addition to register saves and alignment padding.

The worker check found full-width packed double updates at `0x4019b8–0x401a48` in resid and `0x402788–0x40283b` in psinv. Both include packed adds, fused operations and packed stores. Both linked programs passed KNC lint. The logs under `../_shared/S16-72/run-state/logs/` are `s16_72_build_pair-20261128-212433.log`, `s16_72_green_mg_workers-20261128-212504.log`, `s16_72_lint_pair-20261128-212517.log` and `s16_72_stage_card-20261128-212615.log`.

### Native rejection and repair, 2026-11-29

The first class-A pair passed NPB verification on one serial thread and 60 candidate workers. The printed L2 norm matched. The final L2 and maximum norm representations differed by 20 and 102 ULP respectively, and the printed relative error differed. This rejects the first hand prototype. The card reported the same boot ID and no overlapping jobs. Evidence is in `../_shared/S16-72/card.out`.

| Scope | Serial s | Rejected candidate s | Observed ratio |
| --- | ---: | ---: | ---: |
| Residual kernel | 8.048 | 0.365 | 22.05× |
| Smoother kernel | 3.506 | 0.068 | 51.56× |
| Both kernels, timed V-cycles and benchmark residual calls | 11.554 | 0.433 | 26.68× |
| NPB benchmark | 14.085 | 2.951 | 4.77× |
| Full process | 21.095 | 6.548 | 3.22× |

The premeasurement 7.99 s process prediction was 1.22 times the failed arm's wall time. Its extra vectorization changed the numerical work. The kernel section timers exclude startup, so they give no matched measurement for the full-lifetime kernel estimate or isolated row-cycle predictions.

**Assembly diagnosis.** At `mg-serial:0x4094d8` the residual producer uses two chains of three x87 additions with a binary64 store at the end of each chain. The serial smoother produces its scratch in the same fashion. Both failed worker producers instead used three packed binary64 additions per sum, rounding each intermediate result; the duplicated fallback producers did too. In the full-width **output** loops the serial and failed worker each have three fused operations per group (negative multiply-adds for resid, positive for psinv). Both contain masked remainder code. An additional x87 output path in the workers is reached by guard branches; the presence of that path does not establish that a particular cell executed it.

`tools/s16_72/stage.py` puts `!GCC$ novector` only on scratch production in the candidate worker and fallback. The rebuilt binary has two chains of three `faddl` instructions at those sites, including the specialized copies. Its packed stencil updates remain at `0x401558–0x4015ef` in resid and `0x401fe0–0x402094` in psinv. The repaired workers align their stacks to 64 B and reserve 4,608 B and 4,544 B respectively before register saves and alignment padding are counted. The original serial reference was used for the repaired comparison. The rebuilt worker check and KNC lint passed. Relevant logs in `../_shared/S16-72/run-state/logs/` are `s16_72_build_rounding_fix-20261129-124535.log`, `s16_72_workers_rounding_fix-20261129-124555.log` and `s16_72_lint_rounding_fix-20261129-124614.log`.

**First divergence.** The diagnostic compared the two pre-repair grids after each operation, including halos after boundary exchange. Checkpoints 1–13 matched, including all 17,173,512 cells after the first finest-level resid. At checkpoint 14, level-3 resid had 13 unequal cells out of 1,000. The first in scan order was halo cell (2, 2, 1), with serial bits `BED868000000002F` and candidate bits `BED868000000003A`. That level used the serial fallback. By the first finest-level psinv (checkpoint 30), 9,110,644 cells differed. The diagnostic identifies the first observed grid difference after halo exchange. The log is `../_shared/S16-72/card-exact.out`, lines 11–42.

**Numerical classification.** The original divergence falls under ADR-0003 points 2 and 6: vectorized scratch production rounded each addition to binary64, while serial x87 retained excess precision until the scratch store. This source-precision rounding is permitted under the general FP defaults but failed this ticket's exact comparison. The repair preserves serial x87 accumulation in both the fallback and outlined workers while retaining packed output updates. It meets the ADR-0022 category A exactness gate for this prototype without an ADR-0003 rounding exception.

## Census source review

Screened the 9,373 large-case candidate rows across the 25 S16-64 programs by reviewed nest class, then inspected source for the matches and selected similar scratch producers outside that class. The reviewed class returns MG resid, psinv and rprj3, plus Q2 at line 32. This label search cannot establish that every scratch array in the corpus has been identified.

| Candidate | Source-level finding |
| --- | --- |
| MG restriction, `mg.f90:695–720` | Each row fills x1 and y1 at stride-two indices. The consumer's i1−1 and i1+1 correspond to the current and next producer iteration. A proof over the strided write set suffices for the scratch, provided the coarse output and fine input slices are disjoint. The census attributes another 1.839 s on class A. |
| MG interpolation, `mg.f90:775–824` | In the ordinary-size branch each row fills z1, z2 and z3; the consumers read only that row's entries and update distinct doubled-index output cells. Coarse and fine level storage must be disjoint. |
| Bullet support points, `btPolyhedralConvexShape.cpp:65–98,150–171` | Census regions 954/955 and their inlined copies 958/959. For each direction, vtx (four scalar slots in `btVector3.h`) is reused to hold a vertex before computing its dot product. For a simplex, `btTetrahedronShape.cpp:177–180` assigns the complete vertex. The six-direction caller has separate input and output arrays, and each direction writes one output. This is a bounded scratch example in a second program, conditional on resolving the virtual calls, preserving the inner selection order and proving the buffers independent. No demonstrated time gain or additional coverage credited. |
| Fannkuch, `fannkuchredux.gcc:22–76` | Copies all of perm1 into perm before flipping. The next permutation depends on count and perm1. Privatizing perm alone leaves a carried dependence. |
| EP, `ep.f90:160–205` | A batch fills x before consuming pairs. Its sx and sy folds carry ordered FP state, and the producer is a call. Scratch privatization alone cannot parallelize the complete batch exactly. |
| Q2, `tools/genset/q2.cpp:29–34` | The three components are part of the externally checked reference output. Some test modes deliberately offset the input and output views. The unsupported-nest label alone would misidentify this region. |

Primary evidence under `../_shared/S16-64/` is in `candidate-hierarchy.tsv`, `reviewed-regions.tsv`, `card/out/NPB-MG-large.txt` and `build/knc-ser/NPB-MG-large/obj/{build.log,npbparams.h,workload}`. The matched NPB source is under `../_shared/S15-90/src/NPB3.4.2/NPB3.4-OMP/`. Historical timing is in `../_shared/S16-41/card/out/NPB-MG-large-head.txt` and `../_shared/S16-67/card.out`.

## Phase 2 compiler evidence

Slot 1 at `c3cd821722f` parallelizes the row loop in the fixed-width Fortran regression. On the card, one dispatch at two workers and one at four workers each matched serial at every one of the 33,024 binary64 outputs. With 129 rows, both runs already assign one extra row to one worker. The expanded card run also matched every output at three workers (43 rows each) and fifteen (eight or nine rows each). The distribution boundary is between complete rows. The 256-column consumer and its vector tail handling stay within one worker. The four observed team sizes and exit status are in `../_shared/S16-72/card-row-teams.out`.

For unchanged class A MG on the same compiler, both `resid` and `psinv` forward one preheader timer value through integer or logical PHIs. A PHI chooses a value from the predecessor that reached its block. Here every path through the row returns the same incoming SSA value. In `resid`, the producer's self-PHI is also the vectorizer's recorded reason for leaving the scratch sums scalar. The serial assembly has two chains of three x87 additions in that producer and packed operations in the consumer. `psinv` has the same producer rejection. Removing the PHIs changes the vectorizer's input even when the timer value is preserved. The serial evidence is in `.scratch/mg-ser.vec` and `.scratch/mg-ser.s`. The original parallel compilation is logged at `../_shared/S16-72/run-state/logs/s16_72_c3cd821_mg_par-20261129-231903.log`.

The proposed variable-width proof distributes rows within a plane. At 60 workers the existing outer-loop threshold requires at least 120 rows, so the 128 and 256 levels can qualify. If every width and alias check succeeds at these levels, the call counts above imply 5,632 dispatches over the process (10 × 128 and 17 × 256). At the measured S16-67 warm static-split cost of 43.9 µs, this models 0.247 s in dispatch alone. The hand prototype's 27-dispatch estimate applies to its plane schedule.

At `d8af562af2b`, the class A compilation with 60 workers reaches the output-stride check in both kernels. The data-reference dump gives unit column spacing. It expresses the start of each row as a 64-bit unsigned recurrence converted to signed. The existing stride check declines that form in `resid` and `psinv`, so neither kernel has an outlined row worker in this build. At that revision the two rejections were at lines 17107 and 17940 of the parloops dump. See `../_shared/S16-72/run-state/logs/s16_72_d8af562_mg_par-20261130-000024.log`.

At `e4b8dcfabe0` the compiler privatizes two arrays per worker for each of the unchanged class A row loops at `mg.f90:608` (`resid`) and `mg.f90:537` (`psinv`). Both worker frames are aligned to 64 bytes and reserve 4,352 bytes after alignment. Each scratch sum uses three x87 additions before the binary64 store. The linked consumers use unmasked packed additions, fused operations and packed stores at `0x417160–0x4171f8` and `0x417b40–0x417bf4` respectively. Both binaries passed KNC lint. See `.scratch/mg-par.dump:17156`, `.scratch/mg-par.dump:18768`, `.scratch/mg-par.s:21157`, `.scratch/mg-par.s:21844` and the host logs `s16_72_mg_compiler_worker_names-20261130-002536.log` and `s16_72_e4b8dcf_mg_lint-20261130-002116.log` under `../_shared/S16-72/run-state/logs/`.

The serial and automatic binaries come from the same Fortran source, compiler revision and support objects at `-O3 -march=knc`. The automatic arm adds `-ftree-parallelize-loops=60` to the entire MG translation unit. Both carry a driver probe that forwards the final norm call and prints its two binary64 results after the benchmark timer stops. In the automatic arm each of the two parent routines also increments a counter after its row dispatch returns. From the class A call counts and the 120-row threshold, the predicted process totals if all eligible guards succeed are 3,712 residual and 1,920 smoother dispatches, including initialization. Process wall time also includes other loops parallelized by the same compiler flag.

**Compiler reach.** The 60-worker compilation of 369 translation-unit configurations for the other 24 non-held-out census programs produced zero row-scratch optimization reports. This includes the Bullet support-point code identified in the source review. Another 53 size-specific compilations produced two reports, both in class S MG at the same two source locations. Its 32 interior rows are below the 120-row dispatch threshold. The 369 configurations include successful retries for build-header access and retired census include paths. The retry used the installed preprocessor for the affected sources and the slot compiler for optimization. Evidence in the same log directory is `s16_72_e4b8dcf_census_reach-20261130-002251.log`, `s16_72_census_reach_headers-20261130-002551.log`, `s16_72_census_installed_headers-20261130-002715.log`, `s16_72_census_reach_remaining-20261130-002741.log` and `s16_72_census_size_specific-20261130-002838.log`. This gives zero additional census programs. The entire two MG regions account for 15.381 of 1,352.454 pooled serial seconds, at most 1.14% before eligibility and fallback. The current reach falls short of both the three-program and 5% gates.

The remaining three development sets were compiled at `e4b8dcfabe0` with `-march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized`. The counts below are translation-unit compilations within each set. The same MG source location counts once toward reach even when it appears in multiple sets.

| Set | Optimization | Programs | Translation units | Row-scratch reports |
| --- | --- | ---: | ---: | --- |
| M4 development | `-O2` | 14 | 110 | MG `resid` and `psinv` |
| S15-83 par60 | `-O3` | 25 | 376 | MG `resid` and `psinv` |
| Generality development (Q1, Q2, Q4, Q6) | `-O2` | 4 | 7 | 0 |

All 493 compilations completed. The earlier S15-09 NPB source directory was unreadable for 46 compilations. Those used the S15-90 extraction of the project’s NPB 3.4.2 archive and the original recipes’ class A parameters. Both optimization levels reported the same rows at `mg.f90:608` and `mg.f90:537`. The per-program results and successful NPB retries are in `../_shared/S16-72/run-state/logs/s16_72_e4b8dcf_defined_reach-20261130-003404.log` and `../_shared/S16-72/run-state/logs/s16_72_e4b8dcf_defined_npb-20261130-003659.log`.

**Classification.** Across all four defined development sets, the compiler privatized row scratch in zero programs beyond MG. The 1.14% upper bound is already below the 5% alternative. Under ADR-0020 decision 3 C and the owner’s rule recorded in lead answer 16, this version is an MG-only special case, outside Milestone C progress and the 1.5× indicator. The lead accepted retention after the first exact class A card comparison. The integration result below confirms exactness at 3, 15 and 60 workers.

### Native compiler result before S16-95 integration

On the full card, unchanged class A MG compiled at `e4b8dcfabe0` completed in **6.719 s with 60 workers**, versus **21.098 s serial**. Both processes passed NPB verification. Their final L2 and maximum norm binary64 patterns were `3EC4699CB9D973F5` and `3F527DEDB08CF0E8`. Both printed `0.2433365309069E-05` for the L2 norm and `0.1989340965583E-12` for “Error is”. The exactness reference is the serial binary from this same compiler revision.

| Timing scope | Serial (s) | Automatic, 60 workers (s) | Speedup |
| --- | ---: | ---: | ---: |
| Residual kernel (`resid`) | 8.096 | 0.456 | 17.75× |
| Smoother kernel (`psinv`) | 3.527 | 0.246 | 14.34× |
| Both kernel sections | 11.623 | 0.702 | 16.56× |
| NPB benchmark timer | 14.129 | 3.219 | 4.39× |
| Process wall, including initialization | 21.097984 | 6.718520 | 3.14× |

The automatic run recorded 3,712 residual and 1,920 smoother dispatches, exactly the predicted totals. The serial run recorded zero. The 0.247 s dispatch-cost estimate uses a separate warm-fork measurement and covers initialization as well as the benchmark. The class A run measured kernel sections and wall time in one matched pair. The phase 1 hand prototype measured 3.09× on its own matched pair. The card output, team counts and timing summary are in `../_shared/S16-72/card-compiler-mg.out`, lines 2–4, 62–64 and 121–126.

### Native compiler result after S16-95 integration

Slot 1 at `f16033fec3b` keeps loops with private scratch or forwarded values in early parloops. The outlined row loop and its serial fallback retain scalar row chunks. Linked disassembly confirms x87 scratch production and full-width packed adds, fused operations and packed stores in the inner stencil loops of both kernels at all three tested team sizes. All six card test binaries passed KNC lint. The fixed-width Fortran compiler fixture found exactly one parallelized outer loop with `-ftree-parallelize-loops=2`.

Unchanged NPB-MG class A passed verification in all four runs on the full card. The serial and candidate builds used the same compiler at `-O3 -march=knc`. Each candidate added `-ftree-parallelize-loops=N` when compiling the MG translation unit. Both final binary64 norm patterns matched serial at 3, 15 and 60 workers. The L2 bits were `3EC4699CB9D973F5` and the maximum norm bits were `3F527DEDB08CF0E8`. The printed L2 norm and “Error is” also matched exactly at `0.2433365309069E-05` and `0.1989340965583E-12`. The probe observed the requested team size in both kernels for every candidate.

| Timing or dispatch count | Serial | 3 workers | 15 workers | 60 workers |
| --- | ---: | ---: | ---: | ---: |
| Residual kernel (s) | 8.023 | 2.888 | 0.696 | 0.443 |
| Smoother kernel (s) | 3.511 | 1.268 | 0.317 | 0.243 |
| Both kernel sections (s) | 11.534 | 4.156 | 1.013 | 0.686 |
| NPB benchmark (s) | 14.022 | 6.629 | 3.501 | 3.226 |
| Process wall, including initialization (s) | 20.905573 | 11.062358 | 6.913321 | 6.699791 |
| Combined kernel speedup | — | 2.78× | 11.39× | 16.81× |
| Process wall speedup | — | 1.89× | 3.02× | 3.12× |
| Residual row dispatches | 0 | 4,312 | 4,192 | 3,712 |
| Smoother row dispatches | 0 | 2,520 | 2,400 | 1,920 |

The 60-worker dispatch counts match the premeasurement estimate. The kernel section timers exclude initialization, while the dispatch counts and process wall include it. Each arm ran once in the same exclusive card job with no overlapping jobs recorded. Process wall includes the effects of other loops parallelized by the same flag.

All three native jobs exited zero. The S16-95 reduced fixture matched serial in all eight cases at 1, 2, 8, 15 and 60 workers. The fixed-width test observed one dispatch with the requested team size at 2, 3, 4 and 15 workers and matched all 33,024 binary64 outputs per team. Logs are `.work/_shared/S16-72/card-mg-merged-teams.out`, `.work/_shared/S16-72/card-fp-tail-merged.out` and `.work/_shared/S16-72/card-row-exact-merged.out`, relative to the project root. An earlier staging attempt corrupted the shell scripts. The successful rerun used corrected scripts and the same binaries.

Host logs under `.work/_shared/S16-72/run-state/logs/` are `s16_72_f16033_mg_assembly-20261130-062501.log`, `s16_72_f16033_lint-20261130-062501.log` and `s16_72_f16033_fixed_width-20261130-062342.log`. x86 output identity at `f16033fec3b` is queued for the lead after the S16-96 batch.
