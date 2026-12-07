# S16-251 latency feasibility on KNC

The three prototypes price the handoff for independent calls, cross-file optimization in c-ray, and straight-line packing in OpenLB. The comparison points and gates come from experiments 2, 5 and 6 in the [Fable review](consult-astra-2026-12-04-two-core-review-fable.md). The sources, build recipe and batch driver are in `.work/_shared/S16-251/`.

## Card protocol

- **Handoff and pair.** Use one pinned parent and one worker on either a sibling context or another physical core. The runner grants two exclusive cores. The persistent-worker paths use spin, DELAY 32, DELAY 128 or private futexes. The libgomp path uses warmed `parallel sections num_threads(2)` and verifies thread placement. The round trip includes publication, an empty worker call and completion. Each ladder row records the median and p99 of 1,025 samples at control-line offsets 0 and 3 where applicable. The futex ladder allows an idle gap before the timer and counts actual parks. The paired tests alternate serial and parallel order at each of 12 nominal grains from 0.25 to 256 µs per side, verify both outputs, and record the achieved serial time and pair latency. The five payloads are dependent integer adds, x87 adds, x87 multiply/divide, IMCI adds, and a dependent walk over a shuffled 2 MiB ring per side. The alternating order reduces the effect of the second run reusing warmed nodes. DELAY is documented in R27 pp. 628–629, verified architectural description from an early manual without production timing data.
- **c-ray.** Render the S16-149 N8 scene with the corpus release flags and a single pinned context. Use the same C sources and `-mpc64` in both arms. Add `-flto=4` at compile and link for the candidate. The first batch ran baseline, LTO, LTO, baseline. The rerun used `-fexcess-precision=standard` in both builds and ran each once. Compare each BMP byte for byte against its batch's first render. Report whole-program process CPU time and launch-to-exit wall time.
- **OpenLB.** Use the D2Q9 `ConstRhoBGK` generated collision body profiled in S1, with the original order of the scalar expressions. Compare the x87 body, the one-cell arm that packs the three weighted sums and eight moving-direction updates, and the eight-cell arm using one cell per lane with scalar division. The rest direction uses its own final expression. All arms read the same 128-cell synthetic input from separate population streams and write nine populations and two cell statistics. The timed input and current output occupy 20 KiB. All packing, extraction and stores are timed, with seven interleaved repetitions on one context. Compare the 1,408 output fields with the x87 arm under `-mpc64` and report the unequal-bit count and maximum absolute error. The IMCI arms are class E because binary64 replaces x87 arithmetic.

## Model

The model assumes the full 7120 profile and a 1.238 GHz core for conversion. That clock is from the `characterization_core_clock` reported measurement in [knc-machine.yaml](knc-machine.yaml), on a production project card. The ladder measures its own TSC rate before use. The toolchain is installed GCC-KNC `975d3a900ea69f86d6c6487a86a7841215d642e4`, with `crtprec64.o` from the `ce1f78844d1` release to support `-mpc64`. The microbenchmarks time the whole region, so their region share is 100% of each measured invocation. The application-wide shares below are historical profile evidence.

| Region and term | Inputs and source | Bound or prediction fixed before measurement |
| --- | --- | --- |
| Empty round trip | S16-106 medians of 86 ns sibling and 1.29–1.56 µs other core. Characterization C11 reported 190.6–195.0 ns for particular remote owner loads on the production card. Architectural context in R01 pp. 22–24, verified early guide. The parked 15-thread team was 9.7–10 µs in S16-67 and S16-243. | Predict roughly 0.09 µs sibling and 1.3–1.6 µs other core for spin. DELAY can trade fewer polls for a longer acknowledgement interval. The team result gives a scale for libgomp only. Futex and sections costs depend on scheduling and have no modeled floor. |
| Pair span | Equal serial work of `T` per side. Independent work spans at least `T` at the calibrated payload rate. Prediction adds the observed dispatch-plus-completion overhead to `T` and allows overlap within the payload. | At 5 µs per side, separate-core spin gives 6.3–6.6 µs or 1.52–1.59×. At 1 µs per side, sibling spin gives a 1.84× optimistic estimate for integer and IMCI before shared-resource losses. |
| Shared sibling divide | `x87_dependency` multiply + divide is 42.27 TSC ticks per iteration. `x87_core_reciprocal_throughput` gives 37.94 ticks per divide over a loaded core, reported on the production card. See `knc-characterization.md` S6-03 and R01 pp. 19, 23–24 for shared-core context. | The conditional divider term is 75.88 ticks for two divides per paired iteration. That limits the compute-only gain to about 1.11× for the multiply/divide chain, before handoff. `memory_load_latency_idle` gives 356.53 ticks per dependent cold load as a scale for the walk. Loaded and warmed-walk costs are unknown. |
| c-ray application span | Four small callees account for roughly 45% of the N8 profile in the Fable review and S16-149 `regions.tsv`. Historical application CPU time is 32.67 s. | If gains are confined to that share, the remainder is a conditional 17.97 s floor. Speeding the share up 1.5–2.3× predicts 24.4–27.8 CPU s. A 1.25× application gain needs about 1.8× on the share. |
| OpenLB application share | The S1 `ConstRhoBGK` collision had 21.87 of 29.50 CPU s in S16-149. | At 1.25× for the collision, Amdahl predicts at most 1.17× for S1 under the measured share. At 2× the collision gain predicts 1.59× for S1. No whole-S1 run is part of this batch. |

The empty OS/runtime paths and c-ray as a whole are outside knc-twin's one-core instruction model. The pair's shared-resource term is conditional on the prior reciprocal-throughput result. Validate the useful-work model against the measured grain before interpreting a threshold near 1.05× or 1.1×.

Knc-twin 0.4.0 ran the three linked OpenLB functions under `card-7120-measured` with one context, the first input cells from the prototype generator, fixed L1 access, predicted branches and an x87 control word of `0x027f`. Bounds and simulation both returned `ok`, with no unsupported forms. The host oracle checks the numerical output separately. The twin's issue-spacing term binds in all three traces. Treat its dependency critical path as a cold-start estimate. Allow a 25% error band for this unvalidated straight-line shape. The estimate covers the linked functions.

| OpenLB arm | Issue spacing | Core issue | x87 occupancy | L1 port | Twin prediction | Predicted speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Scalar x87 | 843 | 422 | 451 | 183 | 1,350 cycles/cell | 1.00× |
| Within-cell IMCI | 663 | 332 | 288 | 173 | 1,097 cycles/cell | 1.23× |
| Eight-cell IMCI | 236.1 | 118.1 | 78.0 | 197.3 | 710.1 cycles/cell | 1.90× |

Resource terms are conditional cycles per cell. Divide by 1.238 to convert to ns using the characterization clock. The predicted OpenLB times are 1,090, 886 and 574 ns/cell. Packing reduces the predicted x87 serialization in the one-cell arm. Scalar reciprocals and packing traffic still contribute to the eight-cell arm. The near-threshold 1.23× prediction leaves the one-cell decision to the card. Model log `.work/_shared/S16-251/run-state/logs/S16_251_model-20261205-020825.log`.

## Card verdicts

Both jobs ran exclusively on the full profile. The first log is `.work/_shared/S16-251/card.out` (`claude-bc38a43836ad4b9c9068d11bc80ea19b`, exit 1 at the ladder's OpenMP check, with c-ray and OpenLB subsequently completed). The rerun log is `.work/_shared/S16-251/card-rerun.out` (`claude-bc56603befc1464f98d79422cf8c7ad8`, exit 0). Both ladder runs pinned CPUs 1, 2 and 5 on cores 0, 0 and 1. The observed TSC rate was 1.330 ticks/ns. The card reported 1.333 GHz before and after both batches.

| Experiment | Pass | Kill | Measured verdict and follow-up |
| --- | --- | --- | --- |
| Handoff and pair | Other core median round trip ≤2 µs and ≥1.5× at 5 µs per side. Sibling ≥1.4× at 1 µs for integer and IMCI. | Other core >5 µs or sibling <1.2×. | **Pass with spin.** Other-core round trip 1.029–1.117 µs and 1.66–1.68× at 5 µs for the arithmetic payloads. Sibling 1.89× integer and 1.78× IMCI at 1 µs. Supports S16-184 phase 2, with a pair entry point conditional on the hot-site join meeting the Fable review's reach criterion. |
| c-ray LTO | ≥1.25× whole-program CPU time with identical BMP output. | <1.1×. | **Pass under `-mpc64 -fexcess-precision=standard`.** CPU time 37.18 → 22.71 s (1.64×), wall time 37.25 → 22.77 s (1.64×), and `cmp` returned 0. Supports S19 story 19-E. |
| OpenLB within-cell IMCI | ≥1.25× per cell against the x87 baseline. | <1.05×. | **Between the gates.** Median time 739.411 → 633.380 ns/cell (1.17×). S16-105 stays closed. The eight-cell arm passed feasibility at 278.528 ns/cell (2.65×), supporting S20B's application SIMD route. Both IMCI arms matched all 1,408 fields bit for bit under `-mpc64` and remain class E against default x87. |

### Handoff latency and pair break-even

| Wait | Sibling median (µs) | Sibling p99 (µs) | Other-core median (µs) | Other-core p99 (µs) |
| --- | ---: | ---: | ---: | ---: |
| Spin | 0.0872 | 0.0880 | 1.029–1.117 | 1.030–2.274 |
| DELAY 32 | 0.1399 | 0.1481 | 1.024–1.108 | 2.368–2.416 |
| DELAY 128 | 0.2775 | 0.2902 | 1.098–1.138 | 1.139–2.371 |
| Futex | 60.3–66.3 | 237.8–274.1 | 304.8–328.4 | 593.2–608.9 |
| OpenMP sections, natural | 2.152 | 2.191 | 4.466 | 5.923 |
| OpenMP sections, two owners | 2.374 | 2.596 | 5.844 | 8.676 |

The ranges span two control-line offsets. All four futex rows recorded 1,025 parks in 1,025 samples. One median parked round trip is roughly 9% of the 0.7 ms warm floor that the lead cites for S16-254 on a sibling and 44–47% on another core. The other-core p99 is 85–87% of that floor. The first run stopped at its OpenMP placement check because the project libgomp assigns sections dynamically (`libgomp/sections.c`, `GFS_DYNAMIC`, chunk size one). The natural rerun used two owners in 1 of 1,025 sibling samples and 0 of 1,025 other-core samples. The measured rendezvous made all 1,025 runs use two owners on each placement and was included in the timings. At 5 µs per side, those other-core integer and IMCI pairs reached 0.95× and 0.93× with the rendezvous.

| Spin payload | Sibling at nominal 1 µs | Other core at nominal 0.5 µs | Other core at nominal 1 µs | Other core at nominal 5 µs | Other core at nominal 32 µs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Integer | 1.89× | 0.73× | 1.02× | 1.68× | 1.94× |
| x87 add | 1.58× | 0.73× | 1.05× | 1.66× | 1.94× |
| x87 multiply/divide | 1.16× | 0.75× | 1.03× | 1.66× | 1.94× |
| IMCI | 1.78× | 0.71× | 1.05× | 1.68× | 1.94× |
| L2-miss walk | 1.23× | 0.59× | 0.77× | 1.26× | 1.29× |

Other-core arithmetic crossed break-even at about 1 µs per side. At nominal 5 µs, the achieved arithmetic grain was 5.04–5.07 µs, and concurrent completion took 6.02–6.08 µs. The L2-miss walk achieved 3.26 µs per side at that nominal point. It also showed strong placement and cache-warmth sensitivity, including superlinear sibling ratios above the 1 µs point. Interpret those rows as timings of this repeated walk with shared cache state. The arithmetic gates use the calibrated arithmetic rows.

The separate-core arithmetic ran slightly faster than the 6.3–6.6 µs pre-run model. At the measured grain the payload span accounts for about 83–84% of elapsed pair time. The empty spin round trip accounts for 17–19% as a dispatch scale, with some overlap. Sibling integer and IMCI bracketed the model's 1.84× estimate. The sibling multiply/divide pair stayed near 1.16× through 256 µs, consistent with a shared divider cost. At nominal 5 µs its empirical divider term was about 94% of pair time, using 148 iterations, two divides per iteration, 37.94 TSC ticks per divide and the observed TSC rate.

### OpenLB model comparison

| OpenLB arm | Issue spacing / observed | Core issue / observed | x87 occupancy / observed | L1 port / observed | Prediction / observed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Scalar x87 | 0.86 | 0.43 | 0.46 | 0.19 | 1.37 |
| Within-cell IMCI | 0.79 | 0.39 | 0.34 | 0.20 | 1.30 |
| Eight-cell IMCI | 0.64 | 0.32 | 0.21 | 0.53 | 1.91 |

The model ratios use the reported 1.333 GHz for the cycle-to-time conversion. These are modeled resource terms divided by measured elapsed time. The twin overpredicted all three times beyond the 25% tolerance, especially the eight-cell arm. The measured speedups govern the S16-105 and S20B decisions.

## c-ray precision diagnosis

The first card builds already used `-mpc64`. The linked `.init_array` entries in both executables point to `set_precision`, which sets the x87 precision field to 53 significand bits. A `float` boundary still requires rounding to 24 bits. c-ray's `vecDot` returns `float`, and `intersect` uses that return in the sphere discriminant. The original baseline has separate `vecDot` and `intersect` symbols, while LTO removes both. The `gnu99` front end defaults to fast excess precision (`gcc/c-family/c-opts.cc`). An inlined `float` return or assignment can therefore keep the unrounded x87 value.

A host reduction of a three-term dot product reproduced the mechanism with x87 control word `027f`. Fast excess precision gave a residual of zero before LTO and `0x1p-24` with LTO. Standard excess precision gave zero in both builds. The complete renderer faulted on the Cygwin host, and the full comparison ran on the card. In the first batch the median CPU time was 34.905 → 17.745 s (1.97×), with median wall time 34.96 → 17.80 s. Both LTO images first differed at byte 26,846, and the repeated baseline image matched. The card rerun retained `-mpc64` and added `-fexcess-precision=standard` at compile and link for both builds. With the same source and scene the BMPs matched, supporting the excess-precision diagnosis. The reduced test and the OpenMP rendezvous check are in `.work/_shared/S16-251/run-state/logs/S16_251_rerun_host_checks-20261205-022328.log`.

Applying the pre-run model's 45% share and 1.5–2.3× regional speedup to the strict baseline predicts 27.7–31.6 CPU s. The observed 22.71 s exceeds that modeled gain. The conditional unchanged-share time, 20.45 s, is 90% of the observed time. The whole-program timings leave the per-callee savings unknown.
