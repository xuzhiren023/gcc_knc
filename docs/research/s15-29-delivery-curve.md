# S15-29: the read delivery curve (bandwidth proposal P1)

2026-11-19. Written before any card run. The prediction, the decision rule and the kill rule below are
fixed now; the card result is compared with them and they are not edited afterwards. Source proposal:
[knc-bandwidth-moonshot.md](knc-bandwidth-moonshot.md) P1 and its "First card session" window 8-23.
Labels: V verified source, R reported project measurement, E estimate.

## What P1 measures

Completed read bandwidth when the number of producing cores and siblings changes, at fixed total
work, together with the latency of one low-rate dependent chase on a reserved core while 0, 30 and 59
other cores stream. The curve distinguishes three explanations of the 185 GB/s read plateau:

- **core-side starvation**: each core keeps too few useful lines in flight; bandwidth scales nearly
  linearly with cores and a random request sees little extra latency under load;
- **shared-path congestion**: requests queue in controllers, tag directories or the ring; bandwidth
  saturates well before 60 cores and the chase latency rises with background load;
- **plateau without visible queueing**: early saturation with flat chase latency, pointing at clocks,
  issue or a stream-specific controller effect rather than queueing.

Direct gain is 0%. The result reorders P2-P6 and P11-P12.

**GBOX channel counters: unavailable.** No verified GBOX interface, event encoding or transfer unit
exists in this project ([knc-memory-bandwidth.md](knc-memory-bandwidth.md), Counters; digest
Later-3). The session lists the registered PMUs read-only and enables nothing. Core cache misses are
not converted into memory bytes. So outcome B below cannot tell an occupied controller from ring or
directory queueing; that stays an explicit ambiguity, for P3/P11.

## Cases (13, phase `p1` of `tests/bench/membw/sweep.sh`)

All read cases use the current read reference configuration: 2048 MiB array, 32 passes, five
validated samples, small pages, prefetch 8/64 shared, unroll 4, block schedule, 4096-line chunks
(`membw` defaults otherwise). Logical work is 68.72 GB per sample in every case.

| # | Case | Timed CPUs |
|---|---|---|
| 1-8 | read at 60/45/30/15 cores x 2/1 siblings, in that order | `--cores N --siblings S` |
| 9 | chase alone (chase core 59) | one CPU |
| 10 | chase + read background 30 cores x 2 | cores 0,2,...,58 + chase |
| 11 | read 59 cores x 2, no chase (control for 12) | cores 0-58 |
| 12 | chase + read background 59 cores x 2 | cores 0-58 + chase |
| 13 | read 60 x 2 again (closing drift check against case 1) | as case 1 |

Design choices:

- **Core sets** are chosen from the granted topology by even spacing over the sorted core IDs:
  core `floor(i*M/N)` for `i < N`, with `M` granted cores. On the 60-core grant this gives 15 = every
  fourth core, 30 = even cores, 45 = three of every four, 59 = cores 0-58. The sets are nested and
  none contains core 59, so the chase core is reserved in every case. No ring position is assumed
  for a core ID; even spacing only avoids putting all producers in one ID range.
- **The full-load chase background is 59 cores, not 60**, because the benchmark grant is cores 0-59
  and the chase needs its own core (the doc asks to reserve it within the allocation). Case 11 is
  its no-chase control; case 4 (30 x 2) is the control for case 10.
- **Initialization and validation run on every granted CPU** (`--init-team all`, the chase CPU
  excluded) and only the timed team changes between cases. Page first touch and cache state are then
  the same kind in every case, the 15-core cases stay well inside the process alarm, and P2 gets
  "same ownership for every schedule" for free. The read sum of each timed worker is checked
  against a closed form, and helpers check every array element, so validation is as complete as before.
- **The chase** walks one random cycle through every line of a 64 MiB buffer, huge pages when the
  hugetlbfs mount works (the actual page size is reported), 1024 dependent loads per timestamped
  batch. It injects about 64 B / 300 ns = 0.2 GB/s. Only batches inside each sample's steady window
  (latest worker start to earliest worker finish) count. Its request class is a random line, not a
  stream line: it is a discriminator, not the residence time of every stream request.
- **Recorded per sample**: completed envelope, start skew, finish spread (last minus first worker
  finish), per-worker time min/median/max, minor/major faults and context switches of the timed
  threads, and TSC rate against CLOCK_MONOTONIC. Around every case the phase reads the card's
  micras core frequency set point, GDDR rate and temperatures (read-only sysfs). Revision after
  card attempt 2 (2026-11-19, before any result): case 1 outlived its 64 s alarm until the 18-minute
  deadline with no output. The p1 cases no longer use `--cycles` (`perf_event_open` is unverified on
  this kernel and the prime suspect for an unkillable thread); membw now restores SIGALRM's default
  action and prints line-buffered progress records.

## Model (standard tier)

Region: completed resident read stream, fixed work `W = 2^31 * 32 = 68.72 GB` per sample.
Hardware 7120P, 60 granted cores, 1-2 threads/core, compiler gcc-knc-16.2.0-4, kernel unchanged from
S11-05 (`membw.c` kernels are not edited). Time unit seconds; rates decimal GB/s.

| Term | Formula | Inputs | Source | Value |
|---|---|---|---|---|
| Pin transfer | `W/352e9` | 352 GB/s | moonshot doc, R01 p.27 [V] | 0.195 s |
| ECC/refresh payload | `W/(298-338e9)` | E sensitivity | moonshot doc [E] | 0.203-0.231 s |
| Empirical read roof, 60 cores | `W/B` | 183.5-186.3 GB/s at 120 threads; 175.3 at 60 x 1 | membw-gemv.out cases 1,2,5,52; third sweep 2,54 [R] | 0.369-0.392 s |
| Little's-law core supply | `N_cores * n * 64 / L` | `n` unknown, `L` idle 290-297 ns | machine `memory_load_latency_idle` [R]; `production_usable_outstanding_lines` null | unknown |

T_lb at 60 cores: 0.195 s (pin), conditional 0.203-0.231 s with the ECC/refresh sensitivity.
T_meas (historical, R): 0.369 s at 60 x 2; bound utilization 0.53-0.63. The missing term is exactly
what P1 measures, so no twin run applies (knc-twin takes bandwidth as an input and does not model
the controllers; moonshot doc, Twin review).

## Prediction (E, before the run)

Supporting evidence: 60 x 1 already reaches 94% of 60 x 2 (175.3 vs 185.6, R, gemv sweep). The old
first-sweep scaling (256 MiB x 8, superseded timing, R) gave triad 4.3 GB/s per core at 16 threads
against 2.3 at 60 and read 49.0 GB/s at 16, which points to sublinear scaling; its timing method
overstates small cases' loss, so it only sets a direction.

| Case | Predicted median GB/s | Per core |
|---|---:|---:|
| 60 x 2 | 183-188 | 3.05-3.13 |
| 60 x 1 | 172-180 | 2.9-3.0 |
| 45 x 2 | 160-183 | 3.6-4.1 |
| 30 x 2 | 110-150 | 3.7-5.0 |
| 15 x 2 | 55-85 | 3.7-5.7 |
| 15 x 1 | 45-80 | 3.0-5.3 |
| 59 x 2 control | 181-187 | |

Chase: alone 230-300 ns per load (huge chase pages remove most page walks, so possibly below the
290-297 ns small-page idle figure); with 30-core background 1.05-1.6x alone; with 59-core background
1.3-2.5x alone. Central expectation: **intermediate leaning to B** (half-card share S near 0.65-0.75,
latency ratio near 1.5). That would justify P2 before P4.

## Decision rule (fixed before the run)

Use medians of the five samples. Definitions: `B(N,S)` read rate; `S_half = B(30,2)/B(60,2)`;
`G(N) = B(N,2)/B(N,1)`; `L0, L30, L59` chase medians (alone, 30-core, 59-core background);
`Lambda = L59/L0`; effective occupancy `n_eff = B(59,2 with chase) * L59 / (59 * 64 B)` lines per core,
reported with the qualification that the chase is a different request class.

**Validity first (the kill rule).** The interpretation is killed, and the next step is to reduce
sampling or fix the setup before spending more card time, if any of these holds:

1. the chase changes stream throughput by over 3%: `|B(30,2)+chase - B(30,2)| / B(30,2) > 0.03` or
   `|B(59,2)+chase - B(59,2)| / B(59,2) > 0.03`;
2. clocks differ: micras core frequency set point spread over 2% across the readings around all
   cases, or per-case TSC-GHz spread over 1% (cycles-GHz, if ever collected, over 2%);
3. work differs: any read case's `logical_bytes` differs, a record is invalid, or actual pages differ
   from small for the read team;
4. drift: case 13 differs from case 1 by over 3%.

**Outcome (only if valid).**

| Outcome | Condition | Next |
|---|---|---|
| A core-side starvation | `S_half <= 0.60` and `Lambda <= 1.3` | P4 (bounded useful prefetch) and per-core concurrency first; P2/P3 lower |
| B shared-path congestion | `S_half >= 0.70` and `Lambda >= 1.5` | P2 then P3 (address phase and mapping), P6/P5 as owner diagnostics; P4 deprioritized, since extra requests mostly add latency |
| C plateau, no visible queueing | `S_half >= 0.70` and `Lambda < 1.3` | P5 (clock sensitivity) and P13 (controller policy); check `G(N)` and clocks |
| Intermediate | anything else | no reordering; P2 and P4 run as planned |

Supporting reads, reported but not deciding: `G(15) >= 1.2` with `G(60) <= 1.06` means a second
sibling helps only while the path is unloaded (supports B). A median finish spread over 5% of the
envelope in any case makes worker imbalance a measured loss worth P2's scheduling work regardless
of outcome.

**Go/no-go for P1 itself.** Go means a valid run with one of the outcomes above; P1 has no method to
merge (direct gain 0%), so its phase 2 is the reordering of P2-P6, written as a note on those tickets.
No-go means the kill rule fired; then fix the named cause (for the chase, fewer batches) and repeat only the affected cases.

## Card budget

Phase `p1`: 13 cases, each capped by a 64 s process alarm (initialization and validation
included) and by the phase's 900 s budget, which skips remaining cases rather than overrun.
Expected about 5 minutes (about 20-25 s per case), cap 15 minutes. The harness is S15-30's
(`--schedule`, `--init-schedule` and the `p2` phases are unchanged), so `p1` and `p2` run from one
binary in one card session. Exact commands are in the staging README `.work/_shared/S15-29/README.md`.

## Result (card, 2026-11-19 19:34-19:39 EST, 4.35 card minutes)

Lead-run `sweep.sh p1` (third staging, commit 8c0c248f; binary from gcc-knc-16.2.0), boot 7947cfd6, all 13
cases valid with 5 samples each, raw output `.work/_state/s15-29-card/p1.out`, analysis `p1_analyze.py`.
Measured (R), median decimal GB/s; prediction from above in brackets:

| Cores | 2 siblings | 1 sibling | Per core at 2 siblings | Sibling gain |
|---:|---:|---:|---:|---:|
| 60 | 188.24 [183-188] | 180.36 [172-180] | 3.14 | 1.044 |
| 45 | 168.84 [160-183] | 160.83 | 3.75 | 1.050 |
| 30 | 130.36 [110-150] | 122.53 | 4.35 | 1.064 |
| 15 | 70.48 [55-85] | 66.46 [45-80] | 4.70 | 1.061 |
| 59 (control) | 187.11 [181-187] | | | |

Chase, median per load (p10-p90 of the 1024-load batches), 2 MiB chase pages: alone **292 ns** (287-306)
[230-300]; with 30x2 background **339 ns** (332-383), 1.16x [1.05-1.6]; with 59x2 background **477 ns**
(463-515), 1.63x [1.3-2.5]. Every value fell inside its predicted range except 60x2, 60x1 and the 59x2 control, which sat 0.1-0.2% above the upper end.

**Validity: all kill conditions clear.** The chase moved throughput by 0.07% (30x2: 130.27 vs 130.36) and 0.25%
(59x2: 187.57 vs 187.11). micras core frequency set point 1238095 kHz at every one of the 27 readings; TSC
1.2351 GHz in every case; identical logical bytes; small pages in every read case; case 13 vs case 1 drift 0.05%.
Largest median finish spread 3.33% of the envelope (under 5%). Minor faults 3-9 per case, no major faults.
Core temperature 60-69 C. Core cycles were not collected (dropped after attempt 2).

**Outcome: intermediate** (`S_half = 0.693`, just under the 0.70 B threshold; `Lambda = 1.63`, over 1.5).
By the fixed rule: no reordering, P2 and P4 run as planned. GBOX counters: unavailable.

What the curve shows, as reading rather than a reclassification: per-core rate falls from 4.70 to 3.14 GB/s
as cores grow from 15 to 60 (scaling efficiency against linear from 60x2: 1.50/1.39/1.20 at 15/30/45), while
the Little's-law occupancy implied by the chase latency stays about constant: 4.70 GB/s x 292 ns / 64 B = 21.4
lines per core unloaded, `n_eff` = 23.7 at 59 cores. That pattern is a fixed per-core request pool meeting
rising latency, so shorter loaded latency (P2/P3) and more useful lines per core (P4) are both live; neither
is ruled out. The second sibling adds only 4-6% at every core count, so the per-core pool is shared by
siblings, as the machine file assumes. The 1.63x latency rise under full load is the first loaded-latency
measurement here; it is a random-line request class, not the residence time of stream lines.

Proposed machine-file update (lead-owned, `memory_load_latency_loaded`): 477 ns median (463-515 p10-p90) for a
dependent random line under a 59-core x 2-sibling read stream at 187.6 GB/s, 7120P, 2 MiB pages, this run;
idle in the same session 292 ns.

Go/no-go: **go** (valid run with a rule outcome). Nothing to merge into the release (direct gain 0%); phase 2
is no reordering of P2-P6. The harness options (core sets, all-CPU init team, telemetry, chase, micras clock
reads) are reusable by P4/P8.
