# S16-250 numeric feasibility prototypes

All three hand-written prototypes passed the fixed gates in one exclusive production-card session on 2026-12-05. The run used the full 60-core profile and installed GCC-KNC 16.2.0-5 (`975d3a900ea69f86d6c6487a86a7841215d642e4`). The card job and all 13 arms exited 0. The measured gains apply to these prototypes and placements. Sources, the staged batch, and the raw stdout are under `.work/_shared/S16-250/`. The raw log is `logs/s16-250-card.txt` in that directory.

| Experiment | Baselines fixed in the review | Pass / kill gates | Native result and verdict | Compiler work justified |
| --- | --- | --- | --- | --- |
| 1. EP Class A batch map and ordered commit | Stock serial 93.2 s, I75 20.24 s | Pass ≤6.2 s with exact counts and `-mpc64` sum bits. Kill ≥12 s. | **PASS.** The grid took 2.150 s on 60×2 (43.3× vs stock x87). The 16-byte tape took 3.410 s on 60×1 (27.3×). Both preserved the required bits. | Reopen S16-14 for a source-ordered binary64 commit under `-mphinix`, then S16-181 for the outer-batch form with S16-111 and S16-113 as prerequisites. Keep the grid as a feasibility result until its guards and fallback have a proof. |
| 3. Table-free IMCI double log, eight lanes | libm 168.4 ns/element, current vector 204 ns/element | Pass ≤34 ns/element, ≤1 ULP over 10⁸ inputs, and correct special values and flags. Kill >84 ns/element. | **PASS.** 13.136 ns/element median, 13.130–13.291 across five timed rounds. Maximum rechecked error 0.993044 ULP across the 100,000,048-input qualification screen. Zero special-value, status, mask, or flag failures. | A `libknc_vmath` ticket for the IMCI double log kernel and its approved `-mphinix` binding. The review lists sin and cos as subsequent kernel candidates. |
| 4. EP Class A vector transform, one context | Stock 93.2 s, S15-123 102.84 s | Pass ≤62 s with exact counts and `-mpc64` sum bits. Kill >80 s. | **PASS.** 31.151 s launch to exit (2.99× vs stock x87), with 17.421 s in map and 13.718 s in ordered replay. Counts and sum words matched the binary64 control. | Guarded math loops from S15-123 proposal 1, with S16-172 for loop distribution, after the log kernel. |

The gates and follow-up order come from the [Fable review](consult-astra-2026-12-04-two-core-review-fable.md). The prior one-core comparison is in [S15-123](s15-123-math-loop-refusals.md).

## EP phases and exactness

The Class A workload is 4,096 batches of 65,536 pairs. Each worker jumps directly to its batch seed and uses private scratch. The asynchronous tape publishes 16-byte records for the source-ordered consumer. The grid commits rounded terms on the running sum's binary64 ulp grid. A predicted grid is used only when the actual starting sums match it and the endpoint stays in the binade. Ties and grid failures replay the batch in order. At 60 cores the consumer has its own context on a worker core. At two and 15 cores it has a separate core.

| Fold | Map cores × workers/core | Longest worker map, s | Consumer fold, s | Consumer wait, s | Fallback remap, s | Launch to exit, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Tape | 2×1 | 46.332 | 1.982 | 44.385 | 0 | 46.410 |
| Tape | 15×1 | 6.195 | 1.963 | 4.229 | 0 | 6.243 |
| Tape | 60×1 | 1.966 | 2.928 | 0.003 | 0 | 3.410 |
| Tape | 60×2 | 1.028 | 2.872 | 0.003 | 0 | 3.603 |
| Grid | 2×1 | 53.622 | 0.021 | 52.970 | 0.711 | 53.746 |
| Grid | 15×1 | 7.966 | 0.018 | 7.355 | 0.722 | 8.180 |
| Grid | 60×1 | 1.985 | 0.025 | 1.434 | 0.908 | 2.439 |
| Grid | 60×2 | 1.626 | 0.031 | 0.976 | 1.055 | 2.150 |

Map measures the longest worker's time producing batches. Fold, wait, and remap measure the consumer, which runs concurrently with the workers. Each grid arm replayed 32 batches (0.78%), including 18 ties. Both two-core arms crossed the kill line at that placement and spent most of their run waiting for map output. The 15-core arms landed between the pass and kill lines. The 60-core tape arms spent about 2.9 s in the serial consumer and saw almost no wait for map output. Grid reduced the consumer's fold to about 0.03 s, with roughly a second of remap. On the one-context vector arm, ordered replay took 44% of wall time.

| EP result | `sx` word | `sy` word | Launch to exit |
| --- | --- | --- | --- |
| Stock `-mpc64` | `41A40DC69675EAD9` | `41A40DA6F0AC7431` | 92.199 s |
| Stock default x87 | `41A40DC69675EB8F` | `41A40DA6F0AC73BF` | 93.177 s |
| All eight ordered-commit arms and one-context vector EP | `41A40DC69675EAD9` | `41A40DA6F0AC7431` | As above |

Both stocks verified successfully. All runs agreed on 210,832,767 accepted pairs and all ten bins (`98257395, 93827014, 17611549, 1110028, 26536, 245, 0, 0, 0, 0`). The prototype sums differed from default x87 by −182 and +114 binary64 ulps respectively. The owner accepts that class E difference for the source-ordered binary64 fold under `-mphinix` only.

## Log qualification

The timed one-context run rotated scalar libm, the installed vector entry, and the prototype. Their medians were 186.212, 199.087, and 13.136 ns per element respectively. The prototype uses getmant, getexp and FMA on positive normals, with scalar libm for exceptional inputs. R27 pp. 313–321 and 218–220 were verified in the early ISA specification.

The separate S10 screen used 240 workers. It reported 0.993164 ULP worst error, zero status, special-value or mask errors, and zero errors across ten targeted flag cases. The host Decimal recheck of the emitted records found 0.993044 ULP at input `3ff7afc7a0093260`, with output `3fd91bcf999b1084`. The S10 estimate for unprinted cases was 0.980121 ULP using the largest observed screen discrepancy. Build and lint log is `run-state/logs/s16_250_stage-20261205-020925.log` and the host comparison log is `run-state/logs/s16_250_review-20261205-022613.log`, both under `.work/_shared/S16-250/`.

## Model and measured limits

The pre-run model used fixed L1 service and hot code on one context, with cycle conversions at 1.238 GHz from `characterization_core_clock` (S6-03 reported, production 7120). The issue interval came from `thread_issue_interval` (R01 pp. 19, 23–24 and R17 slides 10–14, verified architecture sources). The fold's x87 dependence term used S6-03's measured add latency and TSC rate. S15-123 attributed 54% of samples to loop PCs and 37.2% outside the executable. The share removed by any one change was unavailable. The ratios below use the measured phase containing the modeled code.

| Scope | Pre-run conditional bound and key terms | Pre-run prediction | Native | Modeled term / native |
| --- | --- | --- | --- | --- |
| Tape hot fold, Class A | 1.38 s issue term (897 cycles per 111 records). The two independent accumulation chains give a 0.52 s dependence term. The twin's cold-start trace dependence value is outside the bound used here. | 2.89 s (1,886 cycles per 111 records) | 2.928 s consumer fold, 60×1 | Issue 47%, dependence 18%, prediction 99% |
| IMCI normal log, eight lanes | 91 cycles, or 9.2 ns/element, from issue spacing | 106 cycles (10.7 ns/element) for the linked core. 12–30 ns/element with classification, calls and loop. | 13.136 ns/element median for the timed entry | Core issue 70%, core prediction 81% |
| Vector EP compute, eight attempted pairs | 185 cycles from issue spacing, equivalent to 5.0 s of Class A vector math | 283 cycles per group (7.7 s transform-only). Whole-run scenario 30–45 s. | 17.421 s for map including generation and memory bridges, 31.151 s whole run | Vector issue 29% of map, vector prediction 44% of map |

The pre-run tape scenarios were 47–55, 6.5–11, 3–6, and 3–6 s in placement order. The grid scenarios were 50–62, 7–12, 2–5, and 1.5–4 s. The tape's 2- and 15-core results came in just below the estimates, and the 60-core runs fell inside them. The grid runs and whole one-context vector run also fell inside their predicted ranges. The production-card data support a serial commit limit for the 60-core tape once map output is ready, and show the cost of keeping the scalar replay in vector EP.

The knc-twin runs returned `ok` with no unsupported instructions. Their timing class is `unvalidated_scenario_estimate`. Log and vector EP are limited by issue spacing and dependencies. Tape timing includes x87 memory-operand serialization and address interlocks. Fixed L1 service leaves ring and cache-residency costs outside the model. The twin substitutes rounded reciprocal and reciprocal-square-root estimates for the native instruction bit patterns. Native comparison establishes the EP result independently of that approximation.
