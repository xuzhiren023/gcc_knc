# Sprint 17 scorecard and validation plan

S15-88, S16-68, S16-69 and the Milestone C tickets use the S16-65 frozen inputs and numerical contracts. The owner set **1.5×** as the population B indicator for B and C together on November 29. Checkpoints are ordered decisions. The 90% and 80% captured-saving thresholds remain diagnostic pending the owner's decision at checkpoint 1. [Frozen inputs](autopar-target-population.md) · [Milestone A results](autopar-ablation.md) · [ADR-0020](../adr/0020-automatic-whole-card-acceleration.md) · [Sprint charter](../sprints/SPRINT-17.md)

**Round 2 result, December 4, 2026.** The lead recorded a C2 pass at `ce1f78844d1`. The gate record gives the qualified panel, per-case exceptions, and scoring evidence. [S16-69 Milestone B gate](s16-69-milestone-b-gate.md)

## Shared configurations and timing

Use the shared settings with S16-65's build, placement, comparison and capture helpers. Read `forward` and reverse that list for the reverse rounds. Derive fixed worker counts from `cores × contexts_per_core`. Pass `0` to S16-65's placement helper for the full Eauto and F allocations and leave the requested team unset. Map `off` to the matched autopar-disabled serial recipe and `adaptive` to the head's experimental policy control. `Eauto` exercises bare `-ftree-parallelize-loops` with the pre-adaptive policy. If bare and adaptive use the same default on the measured head, use the available development control to distinguish them or record that the two policies cannot be isolated. Record observed worker counts and placement. [Shared settings](../../tools/s17-scorecard.json) · [Build and collector](../../tools/s16_65.py) · [Card driver](../../tools/s16_65_card.sh)

| Arm | Configuration | Role |
| --- | --- | --- |
| C | Autopar off, one pinned context | Serial baseline |
| E15, E30, E60 | Fixed 15, 30 or 60 cores, one context per core | Fixed oracle candidates |
| E120, E240 | Fixed 60 cores, two or four contexts per core | Fixed oracle candidates |
| Eauto | Bare autopar, full 60-core allocation, runtime chooses | Bare comparison. Also report the best including bare for S15-88's historical comparison |
| F | Adaptive, full 60-core allocation, policy chooses | Candidate including selection, guard and dispatch costs |

For the S16-69 release measurements, interleave all eight arms in one exclusive job per case with one compiler head and one KNC runtime build. Keep non-autopar flags and all source modes matched. Retain final `-fno-openmp` on source-sensitive serial recipes, including support files, and `HPCG_NO_OPENMP` where required. Verify effective flags and preprocessed source paths, with Fortran sentinel handling. Supply the same runtime directory for all arms and record loaded libraries. Record when C has no libgomp dependency. Leave user and wait overrides unset for the default comparison, then test user limits and explicit nesting separately. Record the effective CPU mask, actual team sizes, card profile, Turbo/ECC state, compiler/runtime revision, work and exactness for every comparison.

Round 0 checks numerical results against a valid frozen reference, including complete retained payloads where specified. Time four fresh launches in forward, reverse, reverse, forward order within the case. The shared settings give HPCG-large its own exclusive job with round 0 and two timed launches, forward then reverse, following the owner-accepted S16-65 repeat count. Report median, min–max and the per-round paired ratios. Retain exactness checks for the timed launches and keep a failing arm as a visible outcome. Select the fastest exact fixed median at the relevant scope. For whole-program comparisons choose by end-to-end time, then retain that arm in the phase column. A timed-out or invalid feasible arm leaves the claimed best restricted to the qualified subset. Mark that coverage and close the gap before claiming the full oracle.

Measure application initialization and useful region time, setup, verification, capture/harness and unassigned time. Report invocation time from launch to exit, CPU seconds, staging/transfer separately when measured, then inclusive time when available. Charge every interval once. Record fallback counts and reasons and every regression above 2% with its known cause or unresolved status. Show the population and denominators for each claim, exactness outcomes, and x86 identity where the ticket requires it. Confirm the source-mode and exactness checks in one canary before each large batch.

## Qualified populations

The whole-program small-input and best-fixed gates cover the 25 directive-free workloads at both frozen sizes, counting clox's nine scripts as one program. The other 25 programs per size remain visible in population A with their historical source-team status. At the Milestone A starting point, HPCG-small has an invalid whole-program reference and large Jacobi needs a clean reference replay. Both remain visible cases. The S16-69 small-input gate is F against autopar-off C, using launch-to-exit wall time and a limit of `F/C ≤ 1.05`. D is a diagnostic control. An exact measured serial fallback contributes its actual ratio. The separate best-fixed gate compares F with the qualified Ebest.

| Measure | Qualified list and denominator |
| --- | --- |
| Per-region regret | Start with S15-88's STREAM-shaped and compute-shaped probes at 65,536 and 16,777,216 iterations. Each has first team creation, warm/parked, cold/sleeping, after 15 workers and nested states. Include matched application regions when a named site, identical work and state, exact serial and feasible fixed arms, and a positive dispatch-inclusive interval are available. C is a candidate. In a nested state that permits only serial, record that single legal oracle and show those rows separately. Publish a region/state membership table, including unavailable states. |
| Milestone B captured saving | Within each new same-job, same-runtime C/E/F case, compute `(C − F) / (C − Ebest)` for matched exact arms when `C − Ebest` is positive and distinguishable from the repeat spread. Apply this to the directive-free gate cases, with separate wall/phase eligibility. The screening list below prioritizes cases with evidence of an exact fixed saving. A full S17 comparison is still required for qualification. |
| Milestone C captured saving | Compute `(off − on) / (off − prototype)` on the same regions, work, placement, timing boundary and runtime, with an exact mechanism-disabled comparator. The prototype saving must be positive and distinguishable from the repeat spread. First references are S16-73's HPCG SpMV disjoint rows and S16-72's NPB-MG `resid` and `psinv` with privatized scratch. S16-79's HPCG forward and backward SYMGS sweeps are eligible reference regions if the lead schedules a compiler follow-on. Record captured region saving and standalone application time separately. |

For regret use `F / min(C, legal fixed) − 1`. Preserve the region's entry state across arms. In the after-15 probes, report the requested and observed team so readers can tell when a resize occurred. Time equivalent region sequences as well when a previous decision changes the following team's state. Report median, nearest-rank p90, worst reproducible regret, sample count and serial selections by state. Keep the bare comparison separate from the fixed oracle. Use the charter's 5% median and 15% p90 targets subject to the checkpoint 1 noise review. Give coverage as counts and time, both program-mean and seconds-weighted, for accepted, accelerated, neutral, regressing, rejected and fallback sites.

The Milestone A capture screen below takes the fastest available exact fixed arm per scope and lists cases whose fastest serial launch still exceeded that arm's slowest launch. It identifies likely denominators, subject to same-job qualification with F and the end-to-end arm selection rule for program results. MG's wall saving is near 1%. HPCG had only two fixed arms and CG has an unstable denominator.

| Scope | Small | Large |
| --- | --- | --- |
| Invocation | PB-heat-3d, NPB-CG | PB-atax, PB-cholesky, PB-heat-3d, STREAM, NPB-CG, NPB-MG, HPCG, zlib, Q2, spectral-norm |
| Computation | PB-jacobi-2d, PB-heat-3d, STREAM, NPB-CG, NPB-IS | PB-gemm, PB-cholesky, PB-heat-3d, STREAM, NPB-CG, NPB-IS, HPCG, zlib, SQLite, Q2, Q4, spectral-norm |

An exact, faster manual source comparison in Milestone A is a different denominator. Of the eight large B programs, CG's hand matvec and IS's manual version supplied exact faster wall references. MilkyWay also returned exact output, but its wall saving was 0.019 s and its repeat ranges overlap. MG, EP and HPCG manual results differed, tramp3d's image is quarantined, and Bullet has no manual arm. These references neither supply a same-job B adaptive denominator nor replace a C prototype. For all measures print the specific exclusion and retain negative captured savings and values above 100% when the denominator qualifies. [Ablation numerics and timings](autopar-ablation.md)

## Measurement noise and repeat limits

The repeat spread is `100 × (max/min − 1)` from exact, eligible S16-65 rows with positive timings. Each row below pools workload/arm combinations and gives their median and worst observed spread. A listed program has at least one invocation-timing row above the threshold. Each clox script participates in the spread calculation and clox appears once in the case lists. HPCG-large has two timed launches. All other included rows have four. F was reserved in Milestone A. [Ablation timing TSV](../../.work/_shared/S16-65/ablation-arms.tsv) · [Arm-level noise calculation](../../.work/_shared/S16-84/run-state/logs/s16_84_timing_noise-20261129-152450.log)

| Input and arm class | Rows | Wall median / worst | Compute median / worst | Wall cases above 5% | Wall cases above 15% |
| --- | ---: | ---: | ---: | --- | --- |
| Small C | 32 | 1.79 / 15.64% | 0.98 / 15.84% | NPB-CG, PB-cholesky, PB-jacobi-2d, PB-ludcmp, Q6, clox, fannkuch-redux, zlib | Q6 |
| Small D | 32 | 1.58 / 12.86% | 1.02 / 12.64% | NPB-CG, PB-gemm, Q6, fannkuch-redux, nbody | None |
| Small fixed E | 160 | 1.85 / 15.59% | 1.22 / 60.42% | NPB-CG, NPB-IS, PB-atax, PB-jacobi-2d, Q2, Q4, Q6, STREAM, clox, fannkuch-redux, nbody, spectral-norm, tramp3d-v4, zlib | NPB-CG |
| Small bare | 32 | 4.66 / 39.70% | 4.08 / 353.27% | NPB-CG, NPB-IS, NPB-MG, PB-atax, PB-cholesky, PB-gemm, PB-jacobi-2d, PB-ludcmp, Q2, Q4, fannkuch-redux, spectral-norm, tramp3d-v4, zlib | NPB-IS, NPB-MG, PB-cholesky, PB-ludcmp, Q2, Q4, spectral-norm, zlib |
| Large C | 32 | 0.38 / 163.68% | 0.44 / 190.85% | NPB-CG, PB-cholesky, PB-ludcmp | NPB-CG, PB-ludcmp |
| Large D | 31 | 0.64 / 231.99% | 0.60 / 259.67% | NPB-CG, PB-cholesky, PB-ludcmp | NPB-CG, PB-ludcmp |
| Large fixed E | 157 | 0.70 / 22.11% | 0.89 / 59.64% | NPB-CG, PB-cholesky, PB-gemm, PB-ludcmp, Q4, STREAM, clox, spectral-norm, zlib | NPB-CG, PB-ludcmp, STREAM |
| Large bare | 30 | 0.90 / 95.37% | 0.72 / 931.07% | NPB-CG, PB-atax, PB-gemm, PB-heat-3d, PB-ludcmp, Q4, spectral-norm, zlib | PB-atax, PB-heat-3d, Q4, spectral-norm |

Four launches can decide the 5% program gates when the paired F/C or F/Ebest range lies wholly on one side of 1.05. Compute spread can exceed both regret thresholds and is only a warning about timing noise. Confirm regret using the matched region samples themselves. For each state, form the median and p90 of the per-region paired lower and upper observed regret values. Decide the 5% median and 15% p90 targets only when the resulting ranges lie wholly on the relevant sides of the thresholds. Treat small state populations and these ranges as descriptive evidence. They are not confidence intervals.

Stop a case after the scheduled block when exactness and the paired ranges decide it. Stop a numerically invalid case at the failed preflight and record the failure. For a decision-sensitive case whose range crosses a threshold, add one matched block of four fresh launches for the relevant arms or region state, up to eight timed launches. Retain both blocks and any difference between them. For HPCG-large use the two scheduled timed launches, and leave a crossing unresolved unless the lead budgets one additional forward/reverse pair for the decisive arms. If the results still cross a threshold, report the range and classify the decision as inconclusive. CG and LU decomposition use the separate telemetry protocol below to characterize instability.

## Card hours and checkpoint decisions

S16-65's final 50 exclusive jobs consumed 1,152.48 card-minutes (19.21 h). Its raw elapsed medians put the full gate at 14.85 h before canaries and staging if every arm gets one preflight and four timed launches. HPCG-large alone accounts for 7.93 h. Use its own exclusive job with one preflight and two timed launches per arm, reducing its estimate to 4.76 h and the full panel estimate to 11.68 h. Use C as the estimate for F and unmeasured HPCG fixed arms. Charge MG-large bare once at its 90 s historical timeout for planning and follow the active gate's timeout when running. Track actual exclusive card-minutes separately from packed screening. [S16-65 phase TSV](../../.work/_shared/S16-65/ablation-arms.tsv)

| Checkpoint | Smallest decision set | Estimated card hours |
| --- | --- | --- |
| 1. Baseline and feasibility | Reuse the freeze and accepted prototypes. Use the pre-change CG and GEMM capture and the expanded restored-settings job with large LU decomposition. Review the qualified lists, forecast and noise before booking the gate. | First job used 0.070 h (4.23 card-minutes). Budget 0.17–0.35 h for the recheck, with a 30-minute cap |
| 2. Profitable execution | One canary, then both sizes of region probes and the spectral-norm, CG, STREAM and Jacobi sentinels. On an actionable failure, classify it and defer the remaining jobs. For a pass, complete S16-69's directive-free panel with the fixed oracle, bare and F. Put HPCG-large in a dedicated job with the two timed rounds. Use one sealed look after the development measurements decide the joint policy. | About 12–14 h for the complete exclusive gate, including under 0.5 h for initial probes and sentinels. Reserve another 1 h for the B sealed look |
| 3. Broader legality | Reuse exact phase-1 evidence for feasibility. Do host reach scans, use packed screening for deciding whether to proceed, then run mechanism-off, mechanism-on and exact prototype side by side on large HPCG and MG with four repeats and preflight. Add the small exactness/interaction controls. Use the same baseline block for both HPCG mechanisms if the SYMGS compiler follow-on is authorized and ready. | About 2.5–3.5 h for SpMV/MG (HPCG at up to five × two 717 s controls plus five × roughly 511 s for the prototype, MG about 0.1 h). Another 1–2 h if SYMGS on/off and combined states need timing |
| 4. Integrated acceptance | Run the final all-eight C/F match and all affected safety/oracle cases on the integrated build. Reuse a gate case only when its binary, runtime, reference, profile and measurement remain identical. Schedule the C sealed looks here or before the relevant mechanism's acceptance. | About 3.1 h for the B-large C/F subset alone (five launches per arm at serial cost, 1,119 s summed C medians). Up to 15–17 h if the integrated build changes the full oracle. Reserve 1 h per C sealed look and set actual timeouts from the lead-only manifests |

The S17 planning total is **about 21–38 card-hours** for the baseline, B gate, SpMV and MG, integrated acceptance and the three booked sealed looks. The range spans selective reuse through a full integrated rerun. If checkpoint 3 chooses SYMGS, add 2–3 hours for its interactions and sealed look, for **about 23–41 hours** total. Stop measuring each case as soon as its scheduled block decides it. The estimates reserve time for decision-sensitive repeats within the ranges above.

Use packed jobs after the S16-63 validation for screening only, within the validated memory caps. Exclusive measurements decide calibration, scaling, release acceptance and thresholds of 2% or smaller. Keep the exact output checks and memory regime fixed when shortening a run. Retain partial results with timeout and infrastructure labels. [ADR-0020 decision 11](../adr/0020-automatic-whole-card-acceleration.md)

## Sealed validation

Book **three looks**, one for the joint Milestone B policy at S16-69 acceptance, one for SpMV disjoint-row legality and one for MG scratch privatization. Book **one conditional fourth look** if checkpoint 3 selects SYMGS for compiler promotion. A feasibility-only SYMGS study uses no look. The relaxed-math experiment and parked candidates have no booked looks in this plan.

For each look the lead freezes the candidate, command, inputs, oracle and acceptance comparison before opening the six sealed units. For Milestone B, interleave C, F and the legal fixed arms needed to determine best-fixed on each sealed unit in the same predeclared batch. Score the exact F/C and F/Ebest results with the same timing and thresholds as the gate. For C, compare the promoted mechanism with the same compiler and runtime with that mechanism disabled. If mechanisms share a batch, use isolated toggles or separate binaries and charge one look per mechanism. Record C reach on at least three other programs or a stated share of corpus time on the development set before opening the sealed set. Report every sealed case, including unchanged behavior and failures, and do not tune to those results. [ADR-0020 decision 3 C](../adr/0020-automatic-whole-card-acceleration.md)

## CG serial baseline

For frozen NPB-CG class A the four exact C launches took 31.52, 29.40, 77.51 and 65.02 s wall. Their computation took 26.49, 24.50, 69.60 and 57.89 s, their setup 4.98, 4.86, 7.87 and 7.08 s, and CPU time was within 0.01 s of wall. Preflight pinned C to CPU 1. E120 on 60 cores at two contexts stayed within 4.01–4.10 s. The extra wall time mostly appears in computation and C accumulated CPU time throughout. That makes simple descheduling or blocked I/O an unlikely explanation. Same-core activity, changing frequency or memory behavior are still possible. There is no per-launch telemetry in the original capture that establishes a root cause. The 81.55 s donor preflight and 80.90 s D preflight use different arms and do not extend the four-launch C range. [S16-65 CG capture](../../.work/_shared/S16-65/card/out/NPB-CG-large.txt)

Run the same C and E120 images, frozen input, pinned allocations and bundled runtime in one bounded exclusive job, serial/parallel forward–reverse–reverse–forward. The preflight checks retained CG iteration output, successful verification and final-vector equality. The timed launches retain the numerical text and verification checks with vector dumping disabled. A serial max/min ratio at most 1.05 and no order-dependent split qualify a stable denominator for those conditions. Where the spread persists, report the paired ranges and median. The fastest launch serves as a sensitivity endpoint.

The November 29 job used the production project card with Turbo and ECC both off, as confirmed by the lead. It completed in 4.23 card-minutes with the same boot ID throughout, `f9225f4b-827c-4af3-b1e5-c0b4a3d318cf`. All preflight and timed CG comparisons were exact. Times are in seconds in launch-pair order.

| Round | C wall | C computation | E120 wall | C / E120 wall |
| --- | ---: | ---: | ---: | ---: |
| 1 | 43.448 | 37.690 | 4.059 | 10.70× |
| 2 | 31.408 | 26.397 | 4.054 | 7.75× |
| 3 | 33.971 | 28.799 | 4.045 | 8.40× |
| 4 | 28.206 | 23.394 | 4.069 | 6.93× |

C's max/min ratio was 1.54 and its median was 32.690 s. E120's wall spread was under 0.6%. Computation accounts for 14.30 s of the 15.24 s serial wall spread. The serial order did not explain it: the forward rounds contain both extremes. Both masters sampled CPU 1 throughout. Serial library mappings matched across all four timed rounds, while E120 used the staged libgomp. CPU 1's reported frequency was 1,238,094 kHz in every sample and the first temperature channel was 57–58 °C throughout C. The system snapshots show adjacent contexts 2–4 almost entirely idle during C. There were no reported overlapping jobs and no major faults. C had 1,025–1,777 minor faults, with the most faults in round 3 and the slowest launch in round 1. CPU time remained within 0.012 s of wall. The spread survived placement control and interleaving. The available telemetry did not establish its cause, and the sampled frequency and scheduler counters cannot exclude faster transients or memory-system interference. Use the **6.93–10.70× paired range** for this capture. Keep it separate from the S16-65 range. [November 29 native capture](../../.work/_shared/S16-84/card/baseline.txt)

After the December 1 settings change, interleave nine serial CG launches with E120 and nine serial PB-ludcmp-large launches with E240, with fresh processes, original-reference checks and the same core placements as above. Include round 0 in the observed serial range. The CG round-0 dump is a preflight-only activity, so also show the timed-only paired range and median separately and apply the stability rule to matched timed work. Apply the same range reporting and 1.05 spread rule to PB-ludcmp-large. Its Milestone A serial wall range was 7.06–13.42 s, including 3.20–9.31 s in computation. That makes it a second test of the serial-denominator problem outside CG.

Record per-launch deltas for page faults, huge-page allocation and compaction counters, buddy free-block orders and migratetype counts before and after each launch. Sample process mappings for huge-page backing alongside affinity, reported frequency and temperature. Report counters absent on the card kernel as unavailable. Compare backing and fragmentation by launch and both observed time ranges. Report the actual Turbo/ECC settings and keep the November 29 denominator separate. [Frozen LU decomposition capture](../../.work/_shared/S16-65/card/out/PB-ludcmp-large.txt)

## Small-input startup cost

These are the S16-65 medians in ms. C is plain serial, C2 keeps serial with the flag bundle, and D uses the E60 image limited to one worker. The residual is invocation time outside separately accounted phases. It contains loader and runtime activity plus unassigned launcher and program overhead.

| Small input | C / D wall | C / D region | C / D residual | D wall increase |
| --- | ---: | ---: | ---: | ---: |
| GEMM | 11.391 / 13.519 | 0.673 / 0.672 | 6.699 / 8.388 | 18.7% |
| Jacobi-2D | 11.106 / 13.111 | 0.458 / 0.458 | 6.684 / 8.249 | 18.1% |
| LU decomposition and solve | 14.022 / 15.961 | 1.496 / 1.493 | 6.668 / 8.279 | 13.8% |

GEMM and Jacobi spend an extra 1.56–1.69 ms in the residual, with essentially unchanged region time. Output/capture time adds about 0.4 ms in both. C2 wall stays near C. These captures separate region work from the residual. The split between process startup and library load or initialization requires a control.

The pre-change November 29 card job interleaved small GEMM C, the **same C binary** preloading the staged libgomp without a team, and D, all pinned to one CPU. The original and all three arms passed the complete array comparison. The table gives timed medians and min–max in ms. The C binary directly needs libm and libc. The D binary additionally needs libpthread, and its ELF dynamic dependency list has no libgomp entry. The job reported one worker in all three arms and no intercepted team creation in D's preflight.

| Arm | Invocation | Region | Residual |
| --- | ---: | ---: | ---: |
| C | 11.887 (11.719–12.095) | 0.6723 (0.6715–0.6726) | 7.118 (6.939–7.384) |
| C with libgomp preloaded | 15.700 (15.676–15.749) | 0.6720 (0.6719–0.6757) | 10.277 (10.224–10.317) |
| D | 13.021 (12.836–13.114) | 0.6721 (0.6713–0.6728) | 8.073 (7.800–8.133) |

The same-binary preload increased invocation time by a paired median of **3.797 ms** (3.653–3.991), or 32.0% (30.2–34.1%). The residual increased by 3.155 ms (2.895–3.332) and minor faults rose from about 242 to 332, with zero major faults. This measures the cost of introducing the library and its loading and initialization effects together. Elapsed output/capture also rose by about 0.69 ms. D's paired wall increase was **1.134 ms** (0.741–1.395), or **9.5%** (6.1–11.9%). Its residual increase was 0.978 ms (0.416–1.148), with the same region time. The earlier 16–19% short-PolyBench figure used the S16-65 D measurements, where D had the E60 affinity mask and one worker. For GEMM the historical increase was 18.7%, about 2.13 ms, and the residual increase was about 1.69 ms. On November 29 both C and D used one pinned context and the residual and capture differences were smaller. The cross-job difference cannot distinguish placement from other launch conditions. [November 29 native capture](../../.work/_shared/S16-84/card/baseline.txt)

For the restored-settings job use C, Cpthread and D at the same one-context placement. Cpthread rebuilds the frozen serial code with a direct libpthread dependency, matching the ordered ELF dependencies of D. Its compiled numerical work stays serial. Compare Cpthread/C to isolate the effect of adding that dependency through the dynamic link, and D/Cpthread to estimate the remaining difference. Require exact arrays against the frozen reference on every measured launch. The restored-settings recheck is pending.

Apply the 5% gate to F/C on launch-to-exit time, including startup. Prefer a measured startup fix if the adaptive serial path can avoid unnecessary library loading and initialization. At 11 ms a 5% allowance is about 0.55 ms. If unavoidable overhead is established on the actual F fallback, propose an owner decision on a floor of **measured unavoidable overhead / 0.05**, with uncertainty and strictly scoped to that runtime. The historical 1.56–1.69 ms residual would imply about 31–34 ms as a sensitivity example. D and the synthetic preload do not establish an unavoidable overhead for F. Any floor remains an unapproved proposal. Publish every subfloor wall result and its exactness and show the region diagnostic alongside it. [ADR-0017](../adr/0017-whole-card-metric.md)

## Model and population B expectation

Compare one fixed application invocation, measured in seconds, over all eight equal-weight large B programs. The S16-65 compiler was `7fabe5e308c`. The production card placements used one serial context and the selected fixed/bare team per program. The two diagnostics hold work and placement fixed within each arm. Region shares from CG's original samples and HPCG's later full-process prototype include different phase boundaries, so the forecast below uses only comparable wall savings.

| Term | Formula and evidence | Value or range |
| --- | --- | --- |
| CG computation share | S16-65 C computation / wall across exact launches | 83–90%. The phase accounted for about 45.10 s of the 48.11 s spread between extremes |
| Small GEMM 5% budget | 0.05 × C wall; S16-65 C/D residual delta as comparison | 0.570 ms budget; 1.689 ms residual increase (2.96× budget). The unchanged region is about 5.9% of C wall |
| Runtime dispatch scale | `knc-machine.yaml` `autopar_runtime_costs.value.fork_parked` / `fork_cold`, 60 cores × 4 contexts, S16-67 reported production-card measurement | 0.118 ms parked / 4.227 ms asleep. Different team states and no process startup, so N/A to the no-team cost |
| MG scheduling savings | S16-72 exact prototype wall delta from 21.11 to 6.84 s | 14.27 s opportunity; 11.42 s with 80% capture assumed |
| HPCG SpMV savings | S16-73 exact prototype, 211.1 to 5.2 s in SpMV | About 206 s opportunity; 164.8 s with 80% capture assumed |
| HPCG SYMGS savings | S16-79 exact prototype, 485.8 to 63.4 s across sweeps | About 422 s opportunity, conditional on compiler integration and combined effects |

A resource lower bound for the CG modes and a startup-only lower bound are unknown. The CG discrimination experiment asks whether the same placement and observed card state give a repeatable baseline, or which telemetry covaries with the residual. The small-input model predicted a positive startup effect from libgomp. Introducing it to C added 3.155 ms of residual time, 1.87× the historical C/D residual gap. The D dependency check shows that the synthetic preload cannot be used to attribute that gap. The November 29 launch budget was 0.594 ms at C's median. The 3.797 ms preload wall cost and 1.134 ms D wall cost were about 6.4× and 1.9× that budget, respectively.

Use the accepted Milestone A convention in the scorecard and candidate inventory. On the primary basis CG C varies from its fastest launch, 29.40 s, to its frozen median, 48.27 s. E120 stays at 4.073 s. The other programs retain their measured best exact E/C unless the scenario credits a mechanism. Compute the equal-weight wall speedup as `exp(sum(log(C / candidate)) / 8)`. HPCG-large contributes to every row, with frozen C at 717.29 s and best observed E120 at 699.19 s.

| Scenario | Population B end-to-end speedup | Basis |
| --- | ---: | --- |
| Accepted Milestone A | **1.28–1.36×** | Frozen best exact E arms, with CG fastest-to-median C and restricted HPCG arm coverage |
| Checkpoint 1 credited forecast | **1.45–1.54×** | S16-73 SpMV and S16-72 MG at 80% of their exact prototype wall savings, subtracted from their frozen C times. The other six programs keep the primary measured factors |
| Conditional on checkpoint 3 selecting a SYMGS compiler follow-on | **1.62–1.73×** | The S16-83 headroom projection with MG, SpMV and SYMGS. Its incremental credits are about 10.7 s for MG and 165 + 320 s for HPCG, subtracted from the measured E times. Combined SpMV and SYMGS interaction is unmeasured |
| November 29 sensitivity | **1.27–1.34×** for the Milestone A baseline and **1.44–1.52×** for the credited forecast | Replace only CG's primary speedup factor with the pre-change paired 6.93–10.70× range (8.07× median, Turbo and ECC off). Keep the other seven factors fixed |

The credited forecast straddles the 1.5× indicator. The November 29 sensitivity combines evidence from different jobs and stays separate from the primary forecast. Restate the sensitivity after the restored-settings recheck. Report the computational phase geomean separately, along with unfiltered large and small distributions and explicit missing cases. The indicator requires an exact result for all eight. [S16-83 candidate inventory ticket](../../work/tickets/S16-83.md)
