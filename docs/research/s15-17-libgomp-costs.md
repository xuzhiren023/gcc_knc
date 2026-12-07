# S15-17: libgomp fork/join, guided and wake costs at 240 threads on KNC

Status 2026-11-19 (engineer, before any card run of this ticket). Evidence so far is knc-boinc S13-16
(read-only: `probes/s13_16_omp_overhead.c`, `docs/research/s13-16-card-model-output.txt`, card 2026-11-18,
installed GCC-KNC 16.2.0-4 libgomp) and S13-02 (`s13-02-phase2.md`). Source references are to the slot 4
tree `.work/_shared/gcc-4` at knc `6d112cddb75`; layouts were computed with the KNC compiler against that
tree's `libgomp.h` (KNC line padding, `GOMP_KNC_LINE`). Nothing below is a measurement of this ticket yet.

## Term behind each cost (source)

| Cost (S13-16, 240 threads) | Term in libgomp | Where |
| --- | --- | --- |
| Empty region 311 us, linear in threads (77 / 154 / 311 at 60 / 120 / 240) | The master starts the docked threads one after another: for each thread it reads `nthr->place` (affinity check, KNC builds core places by default) and writes 3 lines of that thread's `struct gomp_thread` (fn, data, ts at bytes 0-87; place at 192) and 4 lines of its implicit task (`gomp_init_task`: bytes 0-104, icv 160-199, kind 216; stride 256). Each line was last written or held by the worker's core, so each is a remote transfer the in-order master waits for: 7 per thread | `team.c` `gomp_team_start`, "Release existing idle threads" loop; `task.c:66` `gomp_init_task` |
| (same) the join | One counter barrier of all threads (`gomp_team_barrier_wait_final`, one RMW per thread on `awaited_final`), then `gomp_team_end` on the master; the dock wait of the workers (`gomp_simple_barrier_wait`) overlaps the master's next serial code | `team.c` `gomp_thread_start`, `gomp_team_end`; `config/linux/bar.h:112` |
| guided,4 over 40,000: 11,454 us against dynamic,4 775 | `gomp_iter_guided_next` is a compare-and-swap loop with two 64-bit divides (`idiv`, `div`, disassembly of the built library) between the read and the CAS. After each successful CAS every other contender's CAS fails once and refetches the line, so each chunk costs about one line transfer per contending core. dynamic uses `lock xadd` (`ws->mode`), which always succeeds | `iter.c:280-338`; `loop.c:151` |
| Region after a 300 ms gap 4,122 us (default) against 312 (active); passive empty region 7,876 | After `GOMP_KNC_SPIN_MSEC` (200 ms) of DELAY spinning the docked threads `futex_wait` on the dock's one generation word; the master's release is one `futex_wake (INT_MAX)`, and the kernel wakes the 239 sleepers one after another | `config/linux/bar.c:37-43`, `wait.h:48-71`, `knc/card.h` `GOMP_KNC_SPIN_MSEC` |
| critical in a region 825 us at 240 (34 passive) | `gomp_mutex_lock`: all waiters spin on the lock word and race a CAS at each unlock (same failure storm, damped by DELAY 128 between reads); passive is cheap only because waking is serial, so the threads arrive one at a time | `config/linux/mutex.h`, `mutex.c:36-63` |
| Shrinking team re-creates threads (S13-02 (b)) | Surplus threads leave the pool and exit; growth `pthread_create`s them again | `team.c` `gomp_team_start`, dock reinit, `gomp_thread_start` |
| Default-placed team 3-9% slower than explicit `OMP_PLACES` at the same count (S13-02 (a)) | Not found by reading. The two differ in who builds the place list (`knc/affinity.c` `gomp_knc_init_core_places` reads 244 sysfs files at start-up; `parse_places_var` otherwise) and in `nthreads_var` coming from the density rather than `OMP_NUM_THREADS`; the binding loop is the same code | `env.c:2488-2511`, `knc/affinity.c` |

## Model (standard tier)

```text
Model
Region / fixed work / profile share p / plausible s / Amdahl cap: one empty parallel region (fork+join) at
  240 threads; p for programs: NPB-MG 270 entries under 1 ms x 0.40 ms = 0.11 s of 0.97 s (11%, S13-02),
  MilkyWay 9 regions x ~0.3 ms of a 60 ms step (4.5%, S13-16 runtime 3.1 ms incl. dispatch) / s 3-5 on
  the fork term / MG cap 1/(1-0.11) = 1.12, MilkyWay 1.05
Hardware / effective profile / cores / threads per core / compiler commit: 7120, full, 60, 1-4, knc 6d112cddb75
Accounting unit / time unit / evidence date / uncertainty band: one region or one guided chunk / us /
  2026-11-18 (S13-16) / 25% (t_line from one microbenchmark, line counts from layout, not traced)
```

| Term | Formula | Inputs | Source | Value at 60 / 120 / 240 threads |
| --- | --- | --- | --- | --- |
| Master release loop | (T-1) x L x t_line | L = 7 lines per thread; t_line = 192 ns | layout above (counted); knc-twin `latency.remote_l2_line_ns` 192, S8-10 C11 [R] | 79 / 160 / 321 us |
| Join barrier | one T-arrival barrier | 11.6-13 us | S13-16 `barrier` [R] | 12 / 12 / 12 us |
| Guided chunk | C x t_line, C = contending cores | C = 60; 192 ns | as above | 11.5 us per chunk at every T on 60 cores |
| Guided chunks over 40,000, chunk 4 | T ln(N/(T c)) + T (geometric, then chunk-size tail) | N = 40000, c = 4 | `iter.c` formula | ~367 / ~651 / ~1135 |
| Wake after spin expiry | (T-1) x w | w = (4122-312)/239 = 16 us | S13-16 [R] | 3.8 ms at 240 |

```text
T_lb: none claimed (runtime protocol, not a bound on the work).
T_pred, empty region at 240: 321 + 12 = 333 us (measured 311: ratio 1.07). At 60 / 120: 91 / 172 (measured
  77 / 154: 1.18 / 1.12). The serial release loop is the dominant term (96%).
T_pred, guided,4 at 240: 311 + 1135 x 11.5 = 13.4 ms (measured 11.45: 1.17); at 60: 77 + 367 x 11.5 =
  4.3 ms (3.76: 1.14); at 120: 7.6 ms (6.27: 1.21). Per chunk independent of T, as measured.
T_meas: S13-16 (installed 16.2.0-4 libgomp); this ticket's own run is repro.sh below.
```

What the reproduction must show (prediction, falsifiable): `timeline_steady` at 240 has `fork_last` 250-330 us
and `slope_ns` 1000-1350 per team_id (thread i starts about i x 7 x t_line after the master), `join` under
30 us; at 60 and 120 the slope is the same per thread. If instead the entry offsets are flat (`slope_ns`
under 300) and the time is in `join`, the release loop is not the term and the fork candidate below is
dropped. Guided: `guided4_n40000_chunks` near the counts above and (guided - static) / chunks 8-14 us at all
three sizes; `for_guided4_n40000_in_region` shows the same per-chunk cost without fork. After the 300 ms gap,
`fork_last` 3.5-4.5 ms.

## Candidates (chosen by the dominant term; decided after the reproduction)

1. **Fork: prefetch the next threads' lines with intent to write** (`vprefetche0`, R27 pp.641-656) in the
   release loop, D threads ahead, through a hook macro that is empty unless a KNC config header defines it
   (ADR-0006: x86 output unchanged). The misses then overlap instead of serializing; with about 8 outstanding
   L1 misses per core (R08, historical, `r08_l1_misses`) the loop term falls to (T-1) x 7 x 192 ns / 8 =
   40 us. Predicted empty region at 240: 60-100 us (3-5x); NPB-MG at 240 -5 to -8%, MilkyWay step -2 to -4%.
   Rejected if the empty region at 240 falls by less than 1.5x.
2. **Guided by fetch-and-add**: compute q from a relaxed read of `next`, then `__sync_fetch_and_add (&next, q)`
   and clamp to `end`, as `gomp_iter_dynamic_next` does (overflow guard as `ws->mode`). Every attempt
   succeeds: per chunk 1-2 line transfers instead of ~60. In a KNC `config/linux/knc/iter.c` that wraps the
   generic file, so the shared source is unchanged. Predicted guided,4 at 240: 0.4-0.8 ms (15-25x).
   Chunk sizes stay within the OpenMP rule (proportional to the unassigned iterations over the threads, at
   least the chunk size, last chunk smaller); a stale read can only make a chunk larger by the iterations
   taken since. Rejected if guided,4 does not fall 2x.
3. **Wake after spin expiry**: a tree release of the dock in the KNC `simple-bar.h` (woken threads wake
   others), log2 T levels: about 8 x 16 us instead of 239 x 16 us. Affects only regions after more than 200 ms
   of serial work (at most 2% of that gap) and `OMP_WAIT_POLICY=passive`; lower priority.
4. critical and shrink-grow: recorded; a queue lock and parked surplus threads are separate deep tickets
   unless the lead wants them here.

## Card reproduction (staged; lead runs)

`.work/_shared/S15-17/repro.sh`, from `python3 tools/s15_17/stage.py repro`: probe `tools/s15_17/omp_cost.c`,
launcher `tools/s15_17/launch.c` (configurations, libgomp builds A/B in one job), reader
`tools/s15_17/analyze.py`. Every job loads `libgomp-A.so.1`, a copy of the slot 4 build tree's libgomp
(knc head, byte-identical, not installed). About 8 min of card time.

## Not proven

Everything on the card for this ticket. The line count is from the struct layout, not a trace; t_line is one
measured value (S8-10) for one access pattern. The placement finding (a) has no mechanism yet.

## Run and questions for the lead (ask, 2026-11-19)

Run `bash .work/_shared/S15-17/repro.sh` from the main checkout (4 card_run jobs, `--benchmark --threads 240`,
about 8 min); read with `python .work/_shared/S15-17/analyze.py .work/_shared/S15-17/capture/repro-*.out`.
Decision rule: `timeline_steady` at 240 with `slope_ns` 1000-1350 and `fork_last` 250-330 us confirms the
release loop and I implement candidates 1 and 2; flat offsets with the time in `join` drop candidate 1.

1. Candidate 1 needs a hook macro in shared `team.c`, empty unless a KNC header defines it (x86 output
   identical). Acceptable, or copy `team.c` into `config/linux/knc/` instead?
2. Tree wake of the dock (candidate 3) and a queue lock for `critical`: in this ticket or follow-ups?
3. Parking surplus threads (S13-02 (b)): proposed as its own deep ticket; this ticket only measures it.

## Reproduction result (lead run 2026-11-19, `.work/_state/logs/s15-17-repro.log`, captures `capture/repro-*.out`)

Our libgomp at knc 6d112cddb75 reproduces knc-boinc's numbers (medians of 3 processes, each a median of 7):

| Case | 60 | 120 | 240 (d0) | 240 active | 240 passive |
| --- | --- | --- | --- | --- | --- |
| parallel_empty, us | 70 | 150 | 324 | 319 | 8,076 |
| steady timeline: set-up before release (master_entry) / join | 53 / 9 | 132 / 8 | 300 / 9 | 299 / 7 | - |
| guided,4 over 40,000 in a region (no fork), us | 3,595 | 6,293 | 11,020 | 10,900 | 9,059 |
| guided chunks / us per chunk | 358 / 10.0 | 634 / 9.9 | 1106 / 10.0 | - | - |
| dynamic,4 in a region, us (10,000 chunks) | 1,859 | 942 | 487 | 484 | 855 |
| critical in a region, us | 123 | 363 | 863 | 871 | 33 |
| region after 300 ms gap, us | 2,741 | 3,191 | 4,082 | 315 | 8,953 |
| shrink to a quarter, then grow back: grow region, ms | 24.6 | 59.6 | 79.6 | 89.2 | 141.6 |

- **Fork.** All threads start within 8 us of each other, after the master's set-up: `fork_first` 298, `fork_last`
  306 us at 240. My predicted slope was wrong in form, because the release loop only *prepares* each thread; the
  dock then releases them all at once. The size is as modelled: 300 us / 239 threads = 1.25 us per thread =
  6.5 remote lines of 192 ns (model: 7 lines, 321 us; ratio 1.07). The join is a single 7-9 us barrier.
- **Guided.** About 10.0 us per chunk at every team size on 60 cores, without fork (model 11.5, ratio 1.15).
- **Gap.** After 300 ms the threads sleep; waking them takes 4.1 ms at 240 (passive 8-9 ms), one after another.
  This goes to a follow-up (lead, 2026-11-19).
- **Placement, S13-02 (a).** Not reproduced as a default-place penalty. At 120 threads, k2 (libgomp's places)
  against s2 (explicit `OMP_PLACES`): NPB-IS 0.18 s both, NPB-MG whole run 875 against 838 ms (+4%), probe first
  region 42.5 against 36.6 ms. At 240 threads, d0 against s4: first region 73.6 against 80.2 ms (the default is
  faster), NPB-IS and NPB-MG within 3%. No mechanism found; I leave it.
- **Shrink-grow, S13-02 (b).** Growing back from a quarter costs 80 ms at 240 threads (180 threads created,
  0.44 ms each). This is the baseline for the parking ticket.

## Candidates 1 and 2: implementation (GCC aa680313e5b) and prediction before the A/B

- `config/linux/knc/team.c` wraps `team.c` and defines its new hook. Before setting up thread i, it prefetches
  with `vprefetche1` (into the L2, with intent to write; R27 Appendix A) the 3 lines of `struct gomp_thread` and
  the 4 of the implicit task of thread i + D. The first iteration covers threads 1..D. `GOMP_KNC_FORK_PREFETCH`
  sets D, from 0 (off) to 64, default 8; the A/B decides the default. In shared `team.c` the hook is empty by
  default (approved).
- `config/linux/knc/iter.c` and `iter_ull.c` wrap the generic files. They replace the two guided `next`
  functions with `guided.h`'s claim: a relaxed read, then one `lock xadd`, clamped at END. The claim falls back
  to the CAS when every thread's overshoot could wrap the type. `libgomp.texi` documents both changes.

Prediction, B against A:
- **Empty region at 240:** 60-110 us, against 324 (3-5x). Mechanism: overlapping misses take the set-up from
  about 1.25 to 0.15-0.35 us per thread; the join stays near 9 us. At 60 / 120: 20-35 / 35-60 us.
- **Rejection:** B above 160 us at 240 (under 2x). That would mean the transfers do not overlap, for example
  because a prefetch to a line held modified by another core waits like a load.
- **Guided:** about 1106 chunks at 0.05-0.4 us, so guided,4 in a region falls to 0.1-0.5 ms, against 11.0 ms
  (20x or more). Rejected under 2x.
- **Programs:** NPB-MG at 240 has about 270 short entries a run. At 0.2-0.26 ms saved each, that is 55-70 ms of
  0.98 s: 5-7% faster. NPB-CG (few entries) within 1%. MilkyWay shortened case: unknown share, -1 to -4%. No
  program slower than its run-to-run spread.

The card A/B is staged in `.work/_shared/S15-17/ab.sh`, generated by `stage.py ab`.

Host results, slot 4 build of GCC aa680313e5b (stamp clean), `KNC_GCC_SLOT=4 python -m unittest tests.tools.test_s15_17`:
3 of 3 pass. Before the build the same three failed for the expected reasons: no `lock xadd` in the guided
functions, no `vprefetche1` in `gomp_team_start`, no `guided.h`. The built `gomp_team_start` has 7
`vprefetche1`. The library's exported symbols match the reproduction's copy. `knc_lint` passes on
`libgomp.so.1`.

I seeded two bugs in a copy of `guided.h`:
- forcing the CAS path (today's algorithm) fails the one-read-modify-write check in 6 cases;
- dropping the clamp at END fails coverage.

The probe now also checks guided coverage on the card: long and unsigned long long, up and down, chunks
1, 4 and 7, 0 to 40,000 iterations; `guided_check ok=1`.

## Card A/B result (lead run 2026-11-19, `.work/_state/logs/s15-17-ab.log`, captures `capture/ab-*.out`)

A is the knc 6d112cddb75 library; B is this ticket's GCC aa680313e5b. Runs alternate ABBA. Values are
medians: 3 processes per arm for the micro-benchmark, 9 for NPB.

| Case | 60: A -> B | 120: A -> B | 240: A -> B | B/A at 240 |
| --- | --- | --- | --- | --- |
| parallel_empty, us | 80 -> 42 | 152 -> 71 | 321 -> 146 | 0.454 |
| steady timeline, total / set-up before release, us | 76 / 60 -> 38 / 23 | 146 / 131 -> 65 / 48 | 308 / 292 -> 135 / 121 | 0.439 |
| parallel_for_static, us | 77 -> 41 | 154 -> 70 | 317 -> 141 | 0.444 |
| region after a 10 ms gap, us | 79 -> 40 | 159 -> 94 | 306 -> 119 | 0.389 |
| parallel guided,4 over 40,000, us | 3,653 -> 94 | 6,351 -> 120 | 11,910 -> 187 | 0.016 |
| guided,4 inside a region, us | 3,625 -> 84 | 6,267 -> 72 | 11,010 -> 71 | 0.006 |
| parallel dynamic,4, us | 1,906 -> 1,860 | 1,067 -> 1,014 | 790 -> 634 | 0.803 |
| dynamic,4 / static / single inside a region | unchanged within 3% | | | 0.99-1.02 |
| barrier inside a region, us | **11.7 -> 14.7** | 12.6 -> 12.4 | 11.7 -> 12.6 | 1.08 |
| critical inside a region, us | **118 -> 130** | 375 -> 360 | 853 -> 865 | 1.01 |
| after a 300 ms gap (threads asleep), us | 2,802 -> 2,753 | 3,215 -> 3,184 | 4,076 -> 3,951 | 0.97 |
| guided coverage check (96 cases) | ok, both | ok, both | ok, both | |

| Program | A | B | B/A |
| --- | --- | --- | --- |
| NPB-MG class A, default 240: NPB time / process wall | 0.20 s / 982.6 ms | 0.17 s / 946.2 ms | 0.85 / 0.963 |
| NPB-CG class A, default 240: NPB time / process wall | 0.35 s / 750.6 ms | 0.34 s / 760.3 ms | 0.97 / 1.013 (spread) |
| MilkyWay OpenMP, evolve time / 32 | killed at 300 s | killed at 300 s | **not measured** |

Both NPB programs verified 9 of 9 in each arm.

**Against the prediction.**
- **Fork:** the empty region at 240 fell 2.2x, against a predicted 3-5x. It is under the 2x rejection line,
  but 146 us is above the predicted 60-110. With prefetching, set-up still costs 0.5 us per thread
  (121 us / 239), about 2.6 line times instead of 6.5, so the transfers overlap only partly.
- **Guided:** inside a region it fell 155x at 240 threads, from 10 us to 0.064 us per chunk (prediction
  0.05-0.4).
- **NPB-MG:** 15% on its own time, 3.7% on the whole process, against 5-7% predicted.
- **NPB-CG:** unchanged, as predicted.

**Gate:** the micro costs fell by 2x or more (empty region 2.2x, guided 64x with the fork), and no program
got slower. NPB-CG's +1.3% wall time is inside its spread; its own time is 3% faster.

**Prefetch distance (`ab-distance.out`, 5 processes, steady timeline of 64 regions at 240 threads):**

| D | 0 (off) | 2 | 4 | 8 | 16 | 32 |
| --- | --- | --- | --- | --- | --- | --- |
| total us | 308.6 | 117.7 | 115.5 | 116.9 | 134.3 | 179.2 |

- A, which ignores D, measured 311-314 us in every column.
- D 2, 4 and 8 are equal within 2%; 16 and 32 are worse, probably because the queue of outstanding
  requests fills.
- At 120 threads D 8 measured 63.7 us against 145 off.
- **Default kept at 8.** It is the only value measured at all three team sizes (the micro A/B ran with
  it), and at 240 threads it is within 1.2% of the best.
- `first_region` (one sample per process, created threads, which the release loop does not prefetch)
  varies by ±10% in both arms, A included, so it says nothing about D.

**Open: barrier at 60 threads.** B is 26% slower than A (11.7 -> 14.7 us). Every B process measured
14.0-15.9 and every A process 11.1-12.4. critical is 10% slower at 60 threads. Neither changes at 120 or 240.
This ticket does not change the barrier, mutex or wait code: the functions are line-aligned in both
libraries and the hot data has the same line layout. Cause not found. A rerun of `ab-micro` at `t60` and
`t60+f0` would show whether it follows the prefetch or the library build.

**Follow-up staged (2026-11-19):** `.work/_shared/S15-17/t60.sh`, from `stage.py t60`.
- GCC branch: the lead merged knc into it (788233f888a). Slot 4 was rebuilt and the stamp is clean. The
  merged build's `libgomp.so.1` is byte-identical to `libgomp-B.so.1`, so the A/B above stands for it. Host
  tests pass 3 of 3.
- The job runs the probe's new `inregion` mode at 60 threads: 9 repeats of t60+f8 and t60+f0, each against
  A, ABBA order. About 3 min.
- Decision rule: if B with f0 is within 5% of A and B with f8 is at least 15% slower, the slowdown follows
  the prefetch. Then D defaults to 0 below some team size. If B with f0 is as slow as B with f8, it follows
  the build.
- Prediction: it follows the build, not the prefetch. The prefetch runs only in `gomp_team_start`, once
  before the 400 timed barriers. It touches no barrier line (`team->barrier` is not among the prefetched
  lines).

**60-thread follow-up result (lead run 2026-11-19, `capture/t60-table.txt`):** not confirmed, likely run-order
noise in the first A/B.
- Barrier at 60 threads, B/A: 1.061 with the prefetch off, 0.959 with distance 8. A ran 13.0-13.6 us and B
  13.1-13.8; the ranges overlap.
- critical, B/A: 0.987 and 0.985.
- The 26% and 10% from the first A/B did not reproduce with the runs interleaved. The defaults stay (distance
  8 at every team size).
