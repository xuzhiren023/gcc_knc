# S16-69 Milestone B gate, round 2

**Lead decision, December 4, 2026 — C2 PASS at `ce1f78844d1`.** The measured panel met the small-input rule with the owner’s 16 waivers, the aggregate regret targets, and the 1.5× population B indicator. The lead accepted the individual regret explanations. Under the owner’s November 28 decision, S16-238 enables adaptive autopar in `-mphinix`. This decision covers the measured panel and its exceptions. The waiver binaries differed from the requested build in seven cases, as detailed below. [Ticket and decision log](../../work/tickets/S16-69.md)

## Run and exactness

C was autopar off, F was adaptive, E was fixed at 15, 30, 60, 120 or 240 workers, and Eauto was bare autopar. The lead used the same C2 compiler and runtime for those arms. The NPB-CG-small canary included F69 from `9ae82a06f52` with its own runtime and passed 4/4 exact. C2 covered 25 directive-free programs at both sizes, including all eight large population B programs. It used a reference and a separate exactness round before three timed launches per arm, forward/reverse/reverse. Clox contributes the sum of nine scripts within each arm and round. HPCG-large ran last. The owner skipped the remaining C1 rerun after S16-226’s final-head C1 check. [Final-head C1 evidence](../../.work/_shared/S16-226/card/five-large.log) · [Canary](../../.work/_shared/S16-69/card/canary.txt) · [C2 captures](../../.work/_shared/S16-69/card/c2/)

The frozen program recipes used `-O3 -march=knc -fno-openmp` and workload-specific flags. F added bare `-ftree-parallelize-loops`, `-mknc-adaptive-autopar` and `-mknc-phinix-region-report`. The C2 binaries exercised the adaptive mechanism under these flags. Validation of the complete `-mphinix` expansion belongs to S16-238. [C2 staging and lint log](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_stage_ce1f788-20261204-013915.log)

**2,097 of 2,130 launches were exact.** All 33 unverified rows belong to HPCG-small, whose reference was invalid in every arm, including original. The qualified timing population contains 49 cases. All parsed launches had exit 0 and no application timeout. NPB-EP-large, the last case in the STREAM-large job, and HPCG-large were interrupted by the 10 s SSH read timeout tracked in S16-236. Both completed after a retry at 60 s. The score uses NPB-EP-large’s exact rows from its separate retry and keeps the other completed STREAM-large rows. The two partial `*.ssh-failed-*.log` captures are excluded from scoring. [HPCG-small](../../.work/_shared/S16-69/card/c2/HPCG-small.txt) · [NPB-EP-large retry](../../.work/_shared/S16-69/card/c2/NPB-EP-large.txt) · [HPCG-large retry](../../.work/_shared/S16-69/card/c2/HPCG-large.txt)

HPCG-large has three timed rounds in the capture. Using the two rounds in the original scorecard override gives 7.058× over C and 14.10% lower wall time than E240, consistent with 7.059× and 14.14% from all three. Held-out work was outside this capture. X86 was not run for this ticket and remains covered by the lead’s batch. [Timing plan](s17-scorecard-plan.md) · [HPCG-large capture](../../.work/_shared/S16-69/card/c2/HPCG-large.txt)

## A. General performance

Ratios use the median of each arm’s launch-to-exit time. The paired ranges below use each round’s ratio. They describe spread across three launches and do not estimate a confidence interval.

| Qualified set | Cases | Median C/F | Geomean C/F |
| --- | ---: | ---: | ---: |
| All | 49 | 0.999× | 1.325× |
| Small | 24 | 0.997× | 1.028× |
| Large | 25 | 1.005× | 1.690× |
| Population B large | 8 | 1.002× | 1.763× |

Population B large C/F was HPCG 7.059×, NPB-CG 6.291×, NPB-MG 2.140×, bullet 1.005×, MilkyWay-Nbody 1.000×, NPB-IS 0.999×, NPB-EP 0.998× and tramp3d-v4 0.981×. Same-session C wall ranges were 26.01–30.46 s for NPB-CG-large and 12.64–14.68 s for PB-ludcmp-large. [Population definition](autopar-target-population.md) · [Score reconciliation](../../.work/_shared/S16-69/lead-c2-rescore.jsonl)

## B. Small inputs and the serial waivers

All eight certified unwaived small cases met the 1.05 limit. The highest was tramp3d-v4-small at 1.043. Three of 24 certified small medians exceeded 1.05: spectral-norm, Q2 and fannkuch-redux, all on the waiver list. Nbody and fannkuch-redux had paired ranges spanning 1.05. The table includes every measured median regression above 2% against C, across both sizes. The other 18 qualified small medians lie between 0.371 and 1.019. HPCG-small remains uncertified. [Raw C2 captures](../../.work/_shared/S16-69/card/c2/) · [Record calculations](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_data-20261204-105302.log)

| Case | F/C | Paired F/C | Observed path and attribution |
| --- | ---: | ---: | --- |
| spectral-norm-small | 1.123 | 1.111–1.125 | Waived, one worker. PHINIX records 40 worker declines and one cost decline in the adaptive image. |
| Q2-small | 1.089 | 1.083–1.094 | Waived, one worker. The adaptive image records 230 cost declines. |
| fannkuch-redux-small | 1.064 | 1.028–1.085 | Waived, one worker. The adaptive image records 5,041 cost declines. |
| tramp3d-v4-small | 1.043 | 1.035–1.048 | One worker with 116,314 cost declines. The capture does not isolate their wall cost from code generation. |
| nbody-small | 1.042 | 1.032–1.064 | Waived, one worker. Its sole reported site was unvisited. The serial image difference or launch overhead is unresolved. |
| Q4-small | 1.032 | 1.031–1.036 | Waived, one worker. The adaptive image records 67 worker declines and 157 cost declines. |
| Q6-large | 1.0203 | 0.980–1.021 | Zero reported regions and one worker. The range spans parity. The source of the spread is unresolved. |

All 16 waived F arms ran with one worker. Nine were byte-identical to C: NPB-IS, NPB-MG, PB-atax, PB-cholesky, PB-gemm, PB-jacobi-2d, PB-ludcmp, STREAM and zlib, all small. For the other seven, the staging code selected the shared small/large recipe’s adaptive image and then requested one worker. Q2, Q4, fannkuch-redux, nbody and spectral-norm retained adaptive sites. Q1 and Q6 differed in bytes and reported no adaptive sites. This is a deviation from the owner’s instruction to build the waived cases without adaptive autopar. The measured timings and exactness stand for the images that ran. The scratch stager now selects the C binary explicitly for waived F, with the shared recipe case checked on the host. The native artifacts were kept as measured. [Binary and worker audit](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_data-20261204-105302.log) · [Host staging check](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_check-20261204-105439.log)

## C. Selection regret and captured saving

Invocation regret is `F / min(C, E15, E30, E60, E120, E240) − 1` over qualified arms. It includes dispatch and selection. The exact-only scorer gives **1.24% median, 12.48% p90 and 38/49 within 5%**, against targets of under 5% and under 15%. The lead’s 50-case sensitivity calculation includes uncertified HPCG-small and gives **1.23%, 12.31% and 39/50**, respectively. On measured fixed arms alone, 39/47 are within 5%. Q1-large and Q6-large used the zero-region rule and only C qualifies for the serial-inclusive comparison. Eauto is outside the regret oracle. [Lead scoring and reconciliation](../../.work/_shared/S16-69/lead-c2-rescore.jsonl)

The three waived medians above 5% in section B also missed the serial-inclusive regret threshold, with C as the best arm. The lead attributed the remaining eight misses to selection and moved them to S17B pricing. Round-zero reports show the choices below. They also identify two limits on attribution. PB-heat-3d-large matched the winning fixed team on its reported parallel visits, and spectral-norm-large’s paired regret crosses zero. [Raw PHINIX and timing records](../../.work/_shared/S16-69/card/c2/) · [Scoring reconciliation](../../.work/_shared/S16-69/lead-c2-rescore.jsonl)

| Case | Regret | Paired regret | Best arm | Round-zero evidence |
| --- | ---: | ---: | --- | --- |
| NPB-CG-small | 45.74% | 45.17–45.81% | E30 | Main matvec site mostly selected 60. |
| NPB-MG-large | 43.55% | 21.12–77.22% | E30 | `resid` and `psinv` used 120 and 240 workers on parallel visits. F ranged 7.84–11.58 s, a 1.48× spread. |
| NPB-CG-large | 22.24% | 15.87–28.90% | E240 | Main matvec site mostly selected 60, despite a sampled process peak of 240. |
| PB-cholesky-large | 18.61% | 15.38–19.56% | E60 | F reached 90 workers. The best-fixed comparison is reproducible across the three pairs. |
| PB-jacobi-2d-large | 12.48% | 11.36–13.68% | E30 | F reached 60 workers. |
| PB-heat-3d-small | 8.61% | 8.47–8.82% | E15 | F reached 30 workers. |
| spectral-norm-large | 6.93% | −3.22–13.84% | E15 | F reached 30 workers. The range includes a win. |
| PB-heat-3d-large | 6.53% | 4.23–10.06% | E30 | F reported 30 on every fork, matching E30. The remaining serial-path or dispatch cost is unresolved. |

Captured saving is `(C − F) / (C − Ebest)` where C’s fastest repeat still exceeds the wall-selected fixed arm’s slowest repeat. The kernel column applies the separation test separately to the instrumented kernel phase of that same fixed arm. Values above 1 mean F captured more time than the fixed comparison saved. [Wall calculation](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_data-20261204-105302.log) · [Kernel calculation](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_check-20261204-105439.log)

| Scope | Wall cases | Wall median | Wall seconds-weighted | Kernel cases | Kernel median | Kernel seconds-weighted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | 2 | 0.708 | 0.828 | 4 | 0.726 | 0.834 |
| Large | 12 | 0.959 | 1.018 | 12 | 0.874 | 1.013 |
| Combined | 14 | 0.944 | 1.018 | 16 | 0.838 | 1.012 |

Warm and cold dispatch, resize, nested entry and region sequences require exact fixed and adaptive timings at matched entry states. C2 provides invocation timing plus round-zero path counters, with no matched state-by-state oracle or ordering of team transitions. The warmed, cold, resized, nested and sequence regret rows therefore remain unavailable for this head. S15-88’s probes are prior state-specific evidence on a different head. [State probes](s15-88-adaptive-workers.md)

## D. Coverage and fallback

The count view gives one vote per qualified case. The time view weights by each case’s median C seconds. Acceleration and regression require all paired ratios to clear the corresponding 2% boundary. The remaining cases are neutral or uncertain. Site reporting and worker placement are separate measures, so those rows overlap the performance categories. [Coverage calculation](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_data-20261204-105302.log)

| Coverage | Small count / weight | Large count / weight | Combined count / weight |
| --- | ---: | ---: | ---: |
| Reported adaptive sites | 13/24 · 99.44% | 23/25 · 99.91% | 36/49 · 99.89% |
| Reported fork | 2/24 · 1.80% | 13/25 · 63.00% | 15/49 · 60.71% |
| One observed worker throughout | 22/24 · 98.20% | 12/25 · 37.00% | 34/49 · 39.29% |
| Accelerated | 2/24 · 1.80% | 11/25 · 62.02% | 13/49 · 59.77% |
| Neutral or uncertain | 16/24 · 97.75% | 14/25 · 37.98% | 30/49 · 40.22% |
| Regressed | 6/24 · 0.45% | 0/25 · 0.00% | 6/49 · 0.02% |

The 34 one-worker cases comprise all 16 small waivers, the six unwaived small cases MilkyWay-Nbody, NPB-EP, SQLite, bullet, clox and tramp3d-v4, and 12 large cases: MilkyWay-Nbody, NPB-EP, PB-gemm, Q1, Q4, Q6, SQLite, bullet, clox, fannkuch-redux, nbody and tramp3d-v4. Among these, MilkyWay-Nbody ran guard and cost fallbacks, and NPB-EP, SQLite, bullet, clox, tramp3d-v4, PB-gemm-large, Q4-large and fannkuch-redux-large ran cost fallbacks. Nbody-large’s reported site was unvisited. Q1-large and Q6-large had no reports. The waived cases’ paths appear in section B. [Per-case path counts](../../.work/_shared/S16-69/run-state/logs/s16_69_c2_record_data-20261204-105302.log)

Across the qualified round-zero F diagnostics there were 1,224 site rows, of which 883 were unvisited and 55 made at least one fork. Clox can report the same static site in more than one script. There were 7,747 parallel visits, 15,908,966 cost declines, 908 guard declines and 107 worker declines. The capture recorded zero nested or runtime-load declines and no dropped visits. Compile-time rejected site counts and matched serial times for individual sites are unavailable from this panel. The weighted coverage values above are whole-case shares of serial time. [Raw path evidence](../../.work/_shared/S16-69/card/c2/)

## Scoring paths

1. The lead used the round-one scorer replay `.work/S16-69/.scratch/score-c2.py` and its `scored.json` and `parsed.json` outputs. It scores exact timed rows and excludes HPCG-small from qualified timing statistics. [Round-one scorer](../../.work/_shared/S16-69/round1-scorer/scorerB/score.py)
2. The first independent raw `S68` rescore is the `score:1` result in `lead-c2-rescore.jsonl`. It computed whole-program arm medians by summing each program’s workload times per round. [First rescore and reconciliation](../../.work/_shared/S16-69/lead-c2-rescore.jsonl)
3. The second independent raw `S68` rescore is the `score:2` result in the same log. Both independent paths report the all-50 sensitivity and the exact-only 49-case results. The reconciliation ties the differences to the HPCG-small exclusion. [Second rescore and reconciliation](../../.work/_shared/S16-69/lead-c2-rescore.jsonl)
