# S16-68 · Pricing the serial copy in parloops

## Model before the red test

The decision covers one invocation of a legal loop on the production 7120 full profile. The unit below is wall
microseconds per invocation. S15-88 measured 0.558× small and 1.451× large whole-program wall speedup. STREAM
spends 53% / 73% of serial wall in its small / large kernel phase. A 7.5× / 26.1× phase speedup would give
1.85× / 3.38× wall if other phases cost the same. Small STREAM actually lost on wall. Use launch-to-exit time
to judge admission.

| Term per call | STREAM-add small | STREAM-add large | Evidence and assumption |
| --- | ---: | ---: | --- |
| Elements / complete eight-double iterations | 65,536 / 8,192 | 16,777,216 / 2,097,152 | S15-88 transformed loop, 192 useful bytes and 10 estimated instructions per vector |
| Predicted serial / measured serial | 318.7 / 317.3 | 81,598 / 76,837 | S15-88 serial cost row / first-call medians at `1b5342c077e` |
| Useful work at 15 / 30 workers | 25.2 / 16.0 | 6,442 / 4,087 | Vector count × 3,072 / 1,949 ps, transferred from S16-65 STREAM-large |
| Ready / sleeping fork including join, 15 workers | 10.005 / 691.631 | same | S16-67, 15 cores × 1, range-check cost 0.0138 µs per check |
| Ready / sleeping fork including join, 30 workers | 16.258 / 1,303.201 | same | S16-67, 30 cores × 1 |
| Measured first call at 15 / 30 | 28,191 / 30,901 | 34,914 / 34,813 | Fixed teams, includes useful work. Large 30 measured range 34,689–34,877 |
| Conditional memory bound | unknown, cache residency uncertain | 2,163 | 402,653,184 useful bytes / 186.14 GB/s, machine file `stream_sweep2_bandwidth`, reported empirical peak |

Reuse S15-88's first-create microbenchmark. Subtract same-team warm from create on the small fixed STREAM
probe to estimate incremental creation. At 15 / 30 / 60 / 120 / 240 this gives roughly 28.1 / 30.8 / 36.8 /
51.7 / 90.7 ms. Add the matching ready fork. For a single cold add this predicts serial small (0.319 ms) and
parallel large (roughly 34.5 / 34.9 ms at 15 / 30). The two large predictions are inside the model
uncertainty. At large E30 the conditional bound/measurement is 0.062, useful/measurement is 0.117,
creation/measurement about 0.88 and prediction/measurement about 1.00. Small serial prediction/measurement is
1.005. Selection overhead, page backing, cache-line traffic, imbalance beyond the measured streaming slope and
actual readiness are unknown. No separate barrier is charged for the join. Use ±25% on transferred dispatch
and creation. On this whole-team decision a one-core instruction trace cannot price a fork.

On the full profile, E15 requires about 280 ready or 19,300 sleeping complete vectors before its predicted
saving pays for dispatch. With isolated first creation the crossover rises to about 784,000 vectors. E30's
corresponding crossovers are 440, 35,260 and about 834,000. A proven sequence of R comparable uses can spread
the one-time transition across R calls. Each call still pays for its own ready dispatch. Recurrence alone does
not establish that the next call has the same inputs or that workers will still be awake.

Jacobi gives an independent paired-size check. S16-65 used 20 sweeps of 62² interior points or 200 sweeps of
510². In S15-88's exact capture (repaired large reference), serial took 23.00 / 2,770 µs per sweep, or 5.98 /
10.65 ns per interior point. E60-small took 23.02 µs/sweep without an observed team. E30-large took 135.84
µs/sweep: assuming warm workers, 16.26 µs dispatch plus 119.58 µs useful (0.460 ns/point). At the large slopes
the E30 crossover is about 1,600 points ready, 128,000 sleeping or 3.0 million for one first launch. Large's
100 calls per site could repay creation. Small's ten could not. These are phase-average estimates with unknown
wait states. Large serial / E30 / adaptive wall were 693 / 210 / 208 ms, small serial / E60 / adaptive were
11.2 / 13.3 / 48.5 ms. E60 is the best measured fixed small configuration. E30-large's five-way rank on the
repaired reference is unknown.

Sources are `docs/research/s15-88-adaptive-workers.md`, `knc-machine.yaml:autopar_runtime_costs`, S16-65's
`ablation-arms.tsv` and Jacobi build flags, and S15-88's `merged-{region,arm,program}-results.tsv` under
`.work/_shared/`. The KNC scalar issue estimate uses the existing 1,616 ps/bundle coefficient (R01 pp. 19,
23–24, verified architectural specification, stepping unspecified; R15 Table I p. 1619, verified production
clock). No candidate has been timed.

## Implementation proposed for review

**One price per invocation.** Compute serial time W and, for each feasible pair of cores C and contexts d,
T = guard + dispatch + transition/R + useful + imbalance. The fork price already includes the final join.
Charge the selector, reporting and branch to adaptive wall on either outcome. Choose serial for a tie with
serial. Among profitable placements within 5% of the minimum, prefer d=2. Use the cheaper core count at that
density. Validate a departure from two contexts with same-build, same-region paired exact rounds showing
a gain over 5%. Enumerate serial and d=1,2,3,4 on 15, 30, 60 and the available cores, deduplicated and
clipped by affinity, topology, trip count and ICV limits. Record missing calibration as unknown and exclude
that cell from selection. Unknown work uses the two-context fallback (120 on the full 60-core allocation).

**Work supplied by GCC.** Count weighted GIMPLE instructions and bytes per actual scalar or vector iteration.
A pure streaming map needs independent contiguous unit-stride reads/stores, a straight-line lane-wise body
and no recurrence, gather, call or data-dependent memory access. Classify with the existing data references
and statement kinds. A low instruction/byte ratio alone cannot establish streaming. Only a proven streaming
map is eligible for d=1. Use the actual invariant inner trip count where available, with saturating products.
For opaque multiplicity use at least the weighted instructions that must execute per outer iteration (floor
one), plus inner work only for a justified count. For the recognized sparse row form, a safely available
first-row count gives an estimate of occupancy. It supplies no alias or legality proof. The ordinary unknown
admission test compares N × this per-iteration estimate at the serial slope against the fallback team's whole
price. A small estimate can decline a particular call; the classification itself never forces serial.

**Useful time and calibration.** For compute, start with W / (C × min(d,2)) for issue-limited work;
keep a per-thread dependency floor and apply the measured efficiency for that density. Two contexts can fill
the alternate issue cycles (machine keys `thread_issue_interval` and `nominal_core_clock`, sources above).
Three or four can hide memory latency. Use separate measured time per byte for maps and per indirect element
for gather at each density. For static division charge the excess of the longest slice over the mean once.
Use a measured residual for unequal per-worker work after subtracting that deterministic imbalance.
Before changing defaults, extend the S15-88 STREAM/compute regional comparison with the S16-73 gather
fixture. Use fixed placements at the feasible core counts and densities, recording actual binding, exact
output, ready, sleeping and first calls in paired rotated rounds. Reuse the S16-65 streaming slopes as
priors. Fit the missing three-context slope from warm parallel time less empty dispatch per useful byte.
At 60×3 collect each worker's start and finish in a separate diagnostic run, alongside an uninstrumented
matched timing. Report the max-minus-mean completion, start skew and round distribution, retaining both
modes if the S6-01 bimodality recurs. A spread crossing the 5% gate leaves the alternative unqualified.

**Pool and recurrence.** For each (C,d) use its `autopar_runtime_costs.fork_parked` and `fork_cold` rows.
Cold is a previously created sleeping team. Estimate the one-time increment K(P) from first minus matched
warm time for P workers (table above); interpolate missing creation increments by worker count pending paired
calibration. With no pool, price ready dispatch + K(P)/R. For growth Q→P, charge the positive difference
K(P)−K(Q) for the new workers, divided by R, plus dispatch. Charge ready dispatch for a ready pool; for a
sleeping pool weight the cold-minus-ready increment by the retained fraction min(Q,P)/P. Shrinking adds no
creation and uses ready or sleeping dispatch for the retained team. The wider team's first-use cost enters
this same expression. Before inspection, project Q from the inspector policy and check this prediction against
the observed team on the card. A parallel inspection leaves its team ready at join:
60→120 adds about 14.9 ms before amortization; 120→120 reuses and 240→120 shrinks. A serial inspection
keeps the prior pool; account for elapsed inspection time in the readiness estimate.

R counts comparable invocations over which the same transition can be repaid. Use the known enclosing trip
count from S15-88 when bounds and site execution are invariant and the transition occurs only once. For an
unproven recurrence, begin at R=1. A bounded thread-local table keyed by site counts matching visits with a
saturating counter; use this count as an estimate of recurrence on later calls. Reset on collision or change
of trip count, work, guard cost, limits, topology or pool size/readiness. Keep alternating resize costs at R=1
unless the required workers are demonstrably retained. Reuse a decision only if its entire key, including R,
matches. Equal lengths alone never reuse legality. No timings are taken in the loop.

**Predictions before timing.** Spectral-norm has 40 matrix sweeps, ten per site. The 100² / 1,000² work must
scale with the invariant inner bound as well as outer N. The observed serial kernel implies about 0.17 /
14.2 ms per sweep. At 60×2, K/R is 5.17 ms for ten uses, plus 0.069 ms ready dispatch and useful work.
Expect serial small and parallel large, immediately with proven recurrence or after repeated matching visits.
Preserving the observed 108 ms vs 572 ms large gain is a test of that prediction. CG-small has 400 and 16
visits to two 1,400-row regions (S16-64 sites 10/16). At 400 comparable visits, creation contributes about
0.129 ms/call at 120 workers; at 16 it contributes 3.23 ms. Predict the repeated matvec repays creation and
retains parallelism; an isolated short site may decline. Compare against the exact E30 time as well as serial.
For Jacobi-large, 100 comparable sweeps/site reduce K(120) to 0.517 ms/call against 2.77 ms serial. Predict
parallel large and serial small (23 µs/sweep). For HPCG 104³ use the live scan in the price. At 60 inspectors
the fine scan took 8.754 ms against 576 ms serial SpMV/call; predict admission of the fine level even with
growth to 120. The serial scans on the middle and coarse levels took 41.502 / 5.083 ms against 68.6 / 8.24 ms
serial work. Cold isolated creation can reject both. A warm 120-worker team can admit them if useful time
fits the remaining 27.1 / 3.16 ms. Transfer the measured scan slopes only at matching inspection placement.
Leave inspector sizing with S16-101, recheck the actual row guard on every admitted call and use S16-100
inspection-inclusive parallel and guard-serial ticks. The S16-100 canary reported 147,575,857 ticks for one
parallel outcome including 134,152,421 guard ticks. Keep that unit distinct from wall microseconds.

**Lowering.** Under KNC bare autopar plus the adaptive switch, replace both trip cutoffs. Keep the cold-code
veto, zero-trip, active-team, alias, FP and canonicalization checks. Fold a constant loser only when its
serial price cannot cover even the cheapest feasible ready dispatch. Use the runtime's saturating cost
function for this proof and for opt-info. Emit a missed record naming the function, count and work refusal,
or an optimized record naming a profitable ready placement. At a live-row site, S16-101 prices inspection
after the metadata checks. Only a successful scan passes its exact entry total to v2 for compute pricing.
Zero and one enter the original serial loop. A count above one reaches
the fork through one compare and supplies its worker operand. Keep v1's existing zero/ICV contract for old
callers. Resolve explicit settings under the legacy trip gate before returning a concrete worker count.
The libgcc shim supports older runtimes. PHINIX records a priced refusal as cost-serial and an unsafe row
as guard-serial. Both outcomes include inspection ticks on the reporting path.
PHINIX also records cost-serial when the inline admission gate sends a loop directly to its
serial version. This includes zero trips and cheap loops in a team or with a one-worker limit.
The gate runs before the nesting, worker and runtime guard checks.
The T1 pairs 256 and 4,194,304 identical stores and a 128-trip compute chain. On the baseline the short fill
has 8 bytes and 7 estimated instructions/iteration. At the S15-88 serial streaming slope the two fills
cost about 0.42 µs and 6.8 ms. Only the larger can repay ready dispatch. The costly chain has 128 mixes per
iteration; at four estimated instructions/mix its serial issue term is about 106 µs versus 68.6 µs ready
dispatch at 60×2 plus useful work. All fixture decisions are conditional on the model; card counters verify
the paths actually taken.

Use the 5% paired wall gate and report regret against min(serial, best tested legal fixed), with exact output
as a prerequisite for timing. Expect to remove cold small-input forks, including spectral-norm-small (57.12 vs
10.42 ms wall), while keeping profitable large regions. Reject the policy on a reproducible small loss or a
lost large gain. S16-64's `trip-counts.tsv` has 35 site/size rows with `passes > 0` and class
`accepted and slower` (12 small, 23 large), including Bullet 912/913/1115/1121/1124/1125 and tramp3d 117.
Measure these sites and retain every S16-65 program, zero-fork case, unverified reference and timeout.
Use paired fixed ratios or a controlled serial reference for bimodal CG. Amdahl shares for the unknown-work
sites and a whole-panel candidate gain are unknown.

## Predictions with the merged v2 calibration

S16-102's serial stream fit is 192.81 ps per useful byte. It prices the 256-store fill at 0.395 µs,
below the compiler's 0.667 µs lower bound for ready dispatch even on a clipped allocation. The large
fill prices at 6.47 ms serial. At 60 cores with one context, its useful work is about 0.235 ms and its
ready dispatch is 0.0415 ms. An isolated first creation adds 12.464 ms at that width. At 15 cores the
cold price is about 3.40 ms including creation, so the large fill should keep its guarded fork.
The 128-trip compute fixture should also keep a guarded fork for a ready team.
These are model predictions for the production card. The dispatch and fit measurements, including the
unexplained 22.2 ms shrink residual, are in [S16-102's calibration](s16-102-selector.md).

At GCC `8ba5e6b5dce` both T1 fixtures passed. The 256-store loop retained its store and had no fork.
The dump reported ready-team profitability at 15 workers for the large fill and at 30 for the 128-trip
chain. Both forks use the selector's result and require it to exceed one. The original vector and
scalar fixtures also passed with their legacy ICV cutoffs of 24 and 199 latch iterations.
