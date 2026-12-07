# Pricing an eligible autopar loop

## Model

One invocation on the production 7120 full profile is the accounting unit. Times below are wall milliseconds. The pre-calibration compiler was at `caf2f8a96c8`. The November 30 inputs come from S16-68's work-guard design, the S15-88 adaptive-workers note and `knc-machine.yaml`. Use ±25% for transferred costs. Spectral-norm's 40 matrix sweeps take 6.77 of 10.30 ms at N=100 and about 568 of 572 ms at N=1,000 in the serial capture. Initialization and teardown limit whole-program speedup even if every large sweep improves.

| Term | Estimate for one invocation | Evidence and scope |
| --- | --- | --- |
| Serial compute | 2,097,152 iterations × 18 estimated bundles × 1,616 ps = 61.0 ms | Red fixture optimized dump. The GIMPLE weight is a proxy for bundles. Machine keys `thread_issue_interval` and `nominal_core_clock` (R01 pp. 19, 23–24, verified architectural specification, stepping unspecified. R15 Table I p. 1619, verified production clock). |
| Useful compute | Before fitting, 61.0 / (C × min(d,2)) gives 1.017 ms at 60×1 and 0.508 ms at 60×2 | Use the larger of the shared issue term and the longest worker's dependency term, ceil(trips / workers) × the per-iteration dependent-chain time. Charge deterministic slice imbalance once. |
| Ready dispatch | 0.03794 / 0.06859 / 0.09194 / 0.11802 at 60 cores | S16-67 `autopar_runtime_costs.fork_parked` medians, d=1 through 4. The fork includes its join. Use each placement's own row. |
| Sleeping dispatch | 2.672 / 3.116 / 3.418 / 4.227 at 60 cores | Corresponding `fork_cold` medians for an existing team. |
| First creation increment K(P) | 28.1 / 30.8 / 36.8 / 51.7 / 90.7 for P=15 / 30 / 60 / 120 / 240 | S15-88 matched small STREAM first minus warm. Fit missing entries from paired first and ready calls with identical bodies. |
| Memory | 4,194,304 doubles × 24 B / 186.14 GB/s = 0.541 ms per streaming add | Conditional bound only if data reaches memory at the S11-06 empirical roof. Residency, page backing, physical traffic and loaded gather latency are unknown. |
| Streaming prediction | 100,663,296 useful bytes × 149 ps / 20 B + 0.0686 ms = 0.819 ms at 60×2 ready | S16-65 STREAM-large average across kernels. Round five supplies the measured three-context coefficient below. |
| Spectral-norm | 0.169 / 14.2 ms serial per small / large sweep. At 60×2 with ten comparable uses, predicted large cost is 5.17 + 0.069 + 14.2/120 = 5.36 ms | S16-68's size-pair model. Small loses to creation alone. Candidate large regional speedup about 2.65× at that placement and whole-program speedup about 2.62× with other phases held fixed. |

For issue demand, arithmetic assignments use GCC's instruction-count weights. Dependency paths retain its time weights, including the divide latency. At N=100 this distinction matters because a divide's latency exceeds the number of issued instructions.

For a ready compute call shrinking from 180 workers, the issue-only prediction at 60×2 is 0.577 ms versus 1.055 ms at 60×1. A full-card 60×3 estimate of 0.600 ms is inside 5% of the two-context estimate. The two-context preference is falsifiable with exact paired timings. The unknown-work fixture has an input-dependent inner bound with one to four iterations. Its mandatory outer work gives the serial price a floor. Its inner count is unavailable at selection. Neither fixture has a known application wall share.

S16-68's measured large STREAM-add at 30×1 took about 34.8 ms on first use. Its conditional bound/measurement was 0.062, useful/measurement 0.117, creation/measurement about 0.88 and prediction/measurement about 1.00. The fixed-placement measurements below separate useful time, dispatch and worker imbalance. This decision spans a whole team. A one-core trace cannot measure the pool transition or identify the best density.

## Selector and placement

* The libgcc shim calls v2 when available. The v1 fallback receives zero costs for unknown or nested work. A v1 zero still dispatches through the task ICV. When neither symbol is present the shim returns the serial result. On an eligible region a v2 serial result takes the original loop. S16-68 owns the earlier admission checks.
* Supply outer trips, compulsory work, the work class and proven repeats. A symbolic inner count requires compulsory entry and nonwrapping widening. The S16-101 guard prices admission and the inspection team from its sample. After a successful scan, v2 prices the compute team from the separate 64-bit sum of all positive counts. A pure streaming map requires independent contiguous unit-stride references, straight-line lane-wise operations, no calls, indirect memory or recurrence. A positively identified map prefers one context per core. Calibrated single-context placements also compete when trips, affinity or the thread limit clip the preferred team. Identify irregular reads separately. Unknown requests two contexts per core when realizable and otherwise leaves the team to the ICV.
* Price serial W and (C,d) for 15, 30, 60 and available cores, at densities 1 through 4. Deduplicate equal placements. Clip by trips, affinity, available contexts, ICV and nesting. Compare in one saturating time function for S16-68. A parallel price must beat W and have a calibrated useful-time term. Within 5% choose one context for proven pure streaming and two for compute or unknown, then the cheapest core count at that density. Gather defaults to two. When the pool can retain workers, each matching decline of creation or growth adds one observed use, up to 64. A 32-entry process-wide table compares the return address, work, placement limits and current pool under a lock. Choosing growth, a changed pricing input or a site collision clears the observed discount.
* Parallel time is dispatch + incremental creation / R + useful + residual imbalance. With Q retained workers, incremental creation is max(0,K(P)−K(Q)), taking K(0)=0. Count reusable parked workers when retention is enabled. Blend ready and sleeping dispatch by the fraction of retained sleeping workers. Shrinking incurs dispatch alone. Use measured rows at the sampled core counts and interpolate within calibrated density coverage for intermediate capacities.
* Start R at one. Amortize creation over an enclosing loop only with a proven repeat count, comparable uses and invariant pricing inputs. Use the larger of the proven horizon and the observed matching-call count (capped at 64). The same call can belong to both. An inactive parent creates a fresh team each time, so both forms of amortization use R=1 there. Recompute the price at each call.
* A worker count can alias several placements. The cost table covers every measured cell. S16-102 selects among the placements ordinary spread realizes on the current partition. For example, 30×2 is selectable on a 30-core allocation but its price cannot select 60×1 on the full card. S16-103 owns support for the remaining cells by passing the chosen core count explicitly in the KNC fork flags, alongside the worker operand. The compiler holds both in local SSA values. An intervening inspector receives its own flags and a serial result consumes neither value. The marked fork temporarily narrows the spread partition around the primary place and restores it at join.

## Fixed calibration on the production 7120

S13-02 placed whole cores under spread binding. A byte-exact serial preflight and four rotated rounds at caf2f8a96c8 passed every output and placement check. Compute used 2,880 equal tiles. Its measured efficiency is serial time divided by useful parallel time times ideal issue slots, S / (U × C × min(d,2)). Gather used S15-96 rows of 16 indirect elements. Each within-process median contains eleven consecutive calls. S, C and G below are streaming add, compute and indirect rows. Times are medians of round medians in microseconds. The two immediate fork columns show first and second fork ranges in milliseconds.

| Placement | S | C | G | First fork | Second fork |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1×1 | 19302.7 | 10295.6 | 188709.6 | 0.076–0.079 | 0.004–0.004 |
| 15×1 | 1500.7 | 735.5 | 13391.8 | 2.758–3.056 | 0.023–0.025 |
| 15×2 | 1566.3 | 439.5 | 11633.6 | 13.303–63.996 | 0.037–39.987 |
| 15×3 | 1556.6 | 354.8 | 11847.9 | 20.716–61.529 | 0.047–40.028 |
| 15×4 | 1572.5 | 338.6 | 11423.7 | 60.620–78.822 | 16.070–39.975 |
| 30×1 | 974.9 | 324.4 | 6638.7 | 5.938–6.500 | 0.033–0.038 |
| 30×2 | 1002.5 | 223.5 | 5413.2 | 15.296–72.074 | 0.056–39.990 |
| 30×3 | 1016.5 | 196.9 | 6087.4 | 27.002–106.674 | 0.077–40.004 |
| 30×4 | 1044.6 | 196.2 | 5444.9 | 54.150–84.396 | 29.978–39.987 |
| 60×1 | 756.4 | 190.4 | 3017.7 | 13.322–14.003 | 0.062–0.088 |
| 60×2 | 806.0 | 149.6 | 2508.6 | 38.718–80.053 | 0.109–40.124 |
| 60×3 | 876.5 | 160.1 | 2968.2 | 68.847–101.770 | 0.154–49.990 |
| 60×4 | 942.7 | 176.2 | 2793.2 | 100.971–114.364 | 0.194–40.139 |

The 44 warm calls at 60×3 ranged from 856.9 to 998.7 µs for streaming, 153.6 to 343.8 µs for compute, and 2935.6 to 3090.8 µs for gather. Compute round medians stayed between 158.7 and 167.1 µs despite individual outliers. The streaming ready prediction at 60×2 was 819 µs. Against the 806 µs measurement, prediction/measurement is 1.016, conditional bound/measurement 0.671 and ready dispatch/measurement 0.085. All gathering alternatives failed the four-round >5% departure gate from density two. All streaming alternatives failed that gate from density one. The compiler/runtime issue model uses the two-context efficiency for higher compute densities.

### Where the 40 ms went

The 60×3 worker records belong to a separate instrumented warm kernel call after the timed batch. Across rounds 1–4 the latest compute finishers were workers 1, 1, 1 and 2, consistent with the master’s three-worker spread place under the launcher’s ordering. Those records contain no CPU IDs. Their maximum-minus-mean finishes were 6.09, 8.13, 5.24 and 7.37 µs. The latest compute starters were 120, 125, 137 and 47. Streaming finished last on 121, 175, 68 and 15 (38–64 µs excess). Gather finished last on 122, 122, 21 and 177 (201–221 µs excess). No diagnostic kernel showed a 40 ms entry skew; the entire worker window was at most 2.81 ms. The empty second forks responsible for the two modes were never worker-timestamped in those rounds. A delay before all entries or after all finishes is also invisible to worker-relative skew.

Consecutive growth 60→120 took 37.75–41.70 ms, growth 120→180 took 50.04–69.98 ms, and shrink 180→120 took 14.08–39.84 ms. With S15-88’s creation increments the predicted times are 14.97, 19.59 and 0.069 ms respectively. These residuals include binding and any wake/rebind cost. These measurements predate S16-104 and cannot establish steady dispatch after its placement change.

The empty-fork diagnostic directly observed a collision. At 15×2 in round four, workers 24 and 25 shared logical CPU 49 on place 12. Worker 25 entered 38.951 ms after dispatch, just 0.009 ms before join. The master and worker 1 were on CPUs 1 and 2. At the third fork worker 25 moved to CPU 52. The fourth and fifth forks took 0.101 and 0.091 ms. Pinning each worker to one CPU gave 0.395–0.421 ms across all eight 60×2 second forks. Forcing sleep took 3.793–4.569 ms. S16-104 owns the placement repair. Round five repeated all nine dense placements after the binding repair.

The median paired first-minus-second creation increments in rounds 1–4 were 2.890, 6.190 and 13.827 ms at 15×1, 30×1 and 60×1. At 60×2 the same-round compute penalties were 953, 932, 970 and 932 per mille. The deployed issue penalty has a floor of 1,000, limiting aggregate issue credit to two contexts per core. The dense creation anchors below use only the repaired runtime.

### Round five after the binding repair

The full-card job at GCC `9f33cba6b8d` passed all 11 placement checks and all 33 kernel comparisons on December 1. Each parallel row uses the median of 11 batches of 32 settled empty forks for dispatch. Creation is the first binding fork less its immediate repeat. The largest immediate repeat was 195 us, within the predicted 400 us. At 60 cores, first forks at densities three and four took 48.18 and 66.42 ms.

| Cores x contexts | Settled dispatch (us) | Paired creation (ms) | Streaming (0.01 ps/byte) | Gather (ps/element) | Compute (per mille) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15×2 | 14.264 | 5.153 | 1554 | 2785 | 1287 |
| 15×3 | 19.739 | 7.848 | 1565 | 2890 | 1064 |
| 15×4 | 28.416 | 10.940 | 1585 | 2726 | 975 |
| 30×2 | 31.688 | 11.100 | 956 | 1292 | 1160 |
| 30×3 | 49.203 | 17.920 | 1012 | 1487 | 891 |
| 30×4 | 60.838 | 28.438 | 1010 | 1294 | 868 |
| 60×2 | 65.578 | 25.855 | 739 | 601 | 1039 |
| 60×3 | 90.828 | 48.027 | 793 | 687 | 936 |
| 60×4 | 125.494 | 66.229 | 822 | 631 | 694 |

The machine file records the serial and density-one controls. Interpolation uses a common creation curve across placements with the same worker count. Pooling the three original density-one controls with the ten repaired parallel placements gives K(P) in us of 0, 2890, 5671, 7848, 12464, 17920, 27147, 48027 and 66229 for 1, 15, 30, 45, 60, 90, 120, 180 and 240 workers. These medians were already monotone. Density three and four use the two-context compute penalty when selecting teams.

| Transition (workers) | Measured (ms) | Creation increment + ready dispatch (ms) | Measured minus predicted (ms) |
| --- | ---: | ---: | ---: |
| 60 to 120 | 15.082 | 14.749 | +0.334 |
| 120 to 180 | 27.695 | 20.971 | +6.723 |
| 180 to 120 | 22.266 | 0.066 | +22.200 |

The first growth matches S16-104's 14.6 to 15.1 ms forecast. Shrinking exceeded even the 3.116 ms sleeping-dispatch price. This one transition leaves 22.200 ms unexplained by the ready model. The selector retains the specified dispatch-only shrink rule.

At 60×3 the streaming, compute and gather warm medians were 889.3, 171.6 and 2970.4 us. Start skew measured 9.52, 9.42 and 10.47 us. Latest finish minus mean finish measured 43.82, 5.10 and 206.49 us. The earlier streaming fit predicted 876.1 us (0.985 of measured time), and the conditional 541 us memory bound was 0.608 of measured time. The 11 compute calls ranged from 167.8 to 283.3 us. This single post-repair round still contains a warm outlier.

The red run used 30 workers for compute and 60 for unknown work. The merged green sent both cold and small calls to serial, as predicted (0.477 ms serial versus 2.890 ms creation and 0.00745 ms serial versus 0.0100 ms ready dispatch, respectively). Compute and unknown used two workers on each of 60 cores. Both 64-trip controls used 30 workers, and the repeated site first forked on call four with 15. Strict spectral-norm output and both vectors matched at N=100 and N=1,000, with zero and 40 matrix forks. At N=1,000 the first green used 120 workers on all 40 forks. The review, merge and refit greens instead used 30 on all 40. After the repeat-accounting fix, N=1,000 still used 30 in all 40 forks. With one pool shared by the four sites, round-five prices give 41.50 ms at 30 workers and 39.44 ms at 120 for creation and the 40 sweeps, a predicted 4.95% reduction. The paired whole-run timing (eight alternating fresh-process pairs, `.work/_shared/S16-102/spectral-team-green.out`) measured 80.07 ms at 30 workers and 90.02 ms at 120: 30 is 12.4% faster, so the selector keeps 30.

At N=100, adding observed visits to ten proven sweeps admitted 28 forks at 15 workers. The serial model is 0.260 ms per sweep. At 15 workers the cold price is 0.318 ms over ten uses and 0.252 ms over thirteen. Only ten visits per matrix site are available. Other sites can reuse a team after it starts: at the measured 0.169 ms serial sweep time, 28 sweeps cost 4.74 ms, versus an estimated 3.52 ms for one creation and 28 warm parallel sweeps. Eight matched N=100 pairs measured 34.99 ms with the forks and 32.39 ms serial (+8.0%). Taking the larger repeat count keeps the small run serial. The cold 2,097,152-trip compute control grew from 15 to 30 to 60 workers and reached 120 on call 37 with observed credit alone.

For 29,791,000 gathered entries the round-five ready compute prices are 17.970 ms at 120 and 18.924 ms at 240, before any growth. The 120-worker inspection leaves 39.082 ms of incremental creation to reach 240. The final explicit HPCG canary measured guard plus compute of 13.686 ms at 120 and 11.789 ms at 240 (13.9% less). The preceding explicit run measured 11.901 and 11.964 ms respectively. Four exact alternating pairs measured 240-worker changes of +2.41%, +1.48%, -1.29% and +2.91% in elapsed time against 120. Keep 120 because the pairs show no gain above 5%.

The 104-cubed solver used 120 inspectors and matching compute teams on all 659 calls. Of the 0.525 s increase over S16-101, 0.058 s was in the guard and 0.467 s after subtracting it. The fine level accounts for 0.495 s of the total increase. The outlined compute instruction sequences have identical inner loops. In the matched repeat, S16-101 took 5.930 s and the candidate 5.879 s (-0.87%), both exact and VALID. Candidate inspection took 2.519 s. Guard completion to fork entry took 0.017 s in total. The archived 5.322 s run was faster than either build in the matched session.
