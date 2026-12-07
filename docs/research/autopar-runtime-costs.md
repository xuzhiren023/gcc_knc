# Autopar runtime costs

## Method

One exclusive full-profile job on the production 7120P uses GCC-KNC `7fabe5e308c` and the `libgomp.a`
from `gcc-knc-16.2.0-s16base`, built at `-O2 -march=knc -fopenmp`. Each fresh process pins 1–4 workers
per core to distinct CPUs on the first 15, 30 or 60 granted cores in CPU order. The 60 × 4 placement
supplies the 240-thread case. [Probe source](../../tools/s16_67_runtime_costs.c)

Before timing, the probe checks exact static coverage, barrier visibility, inactive nesting, affinity,
sleeping-team reuse and the guard truth table. Each row gives the median and min–max of 21 samples.
Parked fork/join and the static split average 32 calls per sample. A cold sample times one fork/join
on the same team after an untimed 350 ms idle gap under the default spin policy. Each barrier or
nested sample uses the longest worker time over 256 operations, divided by 256. Every worker issues
nested calls. Max active levels 1 serializes a requested two-thread inner region. At limit 2 the
inner region requests one thread. The overlap row times a passing S15-93 range pair in both operand
orders, including the serial probe loop and its count of passing checks.

The machine file fits `fixed_ns + per_thread_ns × threads` to the three core-count medians per
density with nonnegative coefficients. The serial guard uses a constant fit per density. S15-96
resolves indirect-read legality in `tree-parloops.cc:lambda_transform_legal_p` during compilation.
Its per-element cost is zero. A needed runtime range check uses the S15-93 once-per-region guard.

## Model

Times are wall-clock per call, check or completed barrier. Whole-program share is unknown.
Use ±25% for historical comparisons to allow for differences in placement and timing scope.

| Term | Pre-run model | Evidence |
| --- | --- | --- |
| Docked fork/join | 12 µs + 0.50 µs × (threads − 1), about 132 µs at 240. Release dominates at large teams. | S15-17 timed setup and join, S15-23 historical 146 µs at 240 |
| Sleeping-team fork/join | Roughly 2.8–4.0 ms on 60 cores. Wake-up dominates. | S15-17 post-spin rows, 2.75/3.18/3.95 ms at 60/120/240 threads |
| In-team barrier | About 12–15 µs on 60 cores. | S15-17 barrier rows |
| Static split | Adds team queries, division and the longest empty chunk to docked fork/join. At least `floor(ceil(N / threads) / 2) × 2` core cycles for the longest chunk's paired-iteration backedges, about 15 ns at N=4096 and 240 workers. | Counted `static_loop._omp_fn.1` assembly and machine keys `thread_issue_interval` and `nominal_core_clock` |
| Inactive nested call | Dispatch and state restoration on the calling worker. Allocator contention may add time. | Frozen libgomp `parallel.c:gomp_resolve_num_threads` and `team.c:gomp_new_team` |
| Overlap guard | End-address addition and comparison require at least two dependent bundles, about 3.2 ns at nominal clock. The longer path and the probe loop add issue work. | Counted `guard_batch` assembly and machine key `thread_issue_interval` |

The instruction bounds use the nominal clock and the issue interval in R01 pp. 19, 23–24
(verified architectural evidence, stepping unspecified). Protocol lower bounds are unknown.

## Card results

Job `claude-33893828a6a3476a856798c2e2d7778c` passed all 12 exactness checks on 2026-11-28. Medians
in µs are shown below. The machine file retains all 108 rows with their min–max ranges.

| Operation | 15 cores × 1 | 60 cores × 4 |
| --- | ---: | ---: |
| Fork/join, parked / sleeping | 10.0 / 692 | 118 / 4,227 |
| Static split, N = 1 / 240 / 4096 | 15.9 / 16.2 / 15.4 | 124.7 / 124.2 / 124.3 |
| Barrier | 3.15 | 14.31 |
| Inactive nested, max levels 1 / 2 | 4.73 / 4.74 | 14.40 / 14.40 |
| Overlap guard | 0.0138 | 0.0151 |

At 15 threads the 69× cold penalty includes kernel wake-up. Team creation and the idle gap are
outside the timer. At 60 threads, cold medians are 1.16/1.58/2.67 ms on 15/30/60 cores.
Inactive calls still allocate and free a one-thread team, restore state and update a shared
counter. The 4.7 µs median applies to 15 concurrent callers. S16-12 should use matching density
and call counts. Max-levels 1 ran first and had tails up to a 543 µs batch average at 240.
At 240, prediction divided by measurement is 1.11 parked and 0.93 sleeping. Guard and static
instruction bounds account for 21% and 0.012% of measured costs. The parked fork and barrier
fits miss medians by up to 33% and 41%. Prefer measured medians at sampled placements.

## Minimum profitable work

For serial work `W` and effective work speedup `s > 1`, parallel execution pays when
`W > (T_guard + T_dispatch + n × T_sync + imbalance) / (1 − 1/s)`. Choose dispatch for the
team's wait state and count only additional barriers in `n`. At 15 threads with effective
`s = 4` and no added barrier or imbalance, the break-even serial work is about 13.4 µs parked
or 0.92 ms sleeping.

The current 240-thread fork is 19% lower and barrier 19% higher than S15-23's 146 and 12 µs.
S15-20's 0.50 ms timed a 60-to-240 resize. S13-02's larger replay costs combined size changes
with an older runtime. S15-94's 0.86 ms timed process start-up.
