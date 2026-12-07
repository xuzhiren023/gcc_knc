# S15-30: break synchronized address phases (bandwidth P2)

Status 2026-11-19: **run once, no-go** for a broad default or runtime schedule. Lead ran `sweep.sh p2` 14:05-14:09
EST (4 min 39 s of card, exit 0; image 2.6.38.8+mpss3.8.6; every case on 2 MiB pages); output
`.work/_state/s15-30-card/p2.out`, analysis `p2_analyze.py`. No schedule won, so no `p2-confirm` was needed.
Binary built by the installed GCC-KNC 16.2.0 (read-only), linted; host tests pass. The Model, Prediction and
Decision rule sections were written before the run and are unchanged. Source:
[knc-bandwidth-moonshot.md](knc-bandwidth-moonshot.md) P2 and "First card session", minutes 23-43.

## What is being tested

`tests/bench/membw` gains schedules that change only the order in which whole chunks are visited. Each one is a
bijection of chunks onto workers, so every line is read (and written) exactly once per pass; the host test checks
this from a trace of every worker's ranges, and RMW validation on the host catches any double or missing visit.

| Schedule | Ownership and order | What it changes against block |
| --- | --- | --- |
| block | contiguous partition of `lines*w/T .. lines*(w+1)/T` (S11-05) | reference |
| cyclic | chunk i (4096 lines, 256 KiB) to worker i mod T, ascending | ownership, all workers inside one ~30 MiB window per array |
| rotate | cyclic ownership; worker w starts at its own index `w*K_w/T` and wraps once | timing phase only: same ownership as cyclic |
| permute | 2 MiB chunks in a fixed pseudo-random order, dealt cyclically | order of whole huge pages; offsets inside a page stay equal |

New controls: `--schedule` takes up to four schedules and runs them **in one allocation**, interleaved per sample
(sample r runs every schedule before sample r+1), so all schedules see the same physical pages and the same drift.
`--init-schedule block` gives every schedule the same initialization ownership (block); `same` (the old behaviour)
initializes with each schedule's own ownership. Timing scope, completion fences, validation and byte counting are
unchanged; the 90 s process alarm becomes 90 s per timed schedule. The inner loops are the S11-05 kernels: the
rebuilt `kernel_TRIAD_2_1_0_0` and `kernel_READ_1_1_0_0` have the same loop structure as the staged S11-05 binary
(every back-edge span equal within 3 instructions; the per-chunk call to the kernel is one extra call per 4096 lines).

## Model

Region: completed resident streaming passes, 2048 MiB per array, 32 passes, 5 samples; p (share of any program) is
unknown, so no whole-program gain is claimed. Hardware: production 7120P, 60 compute cores, 1.238 GHz nominal
(`nominal_core_clock`, `runner_compute_cores`), ECC on, MPSS 3.8.6, 2 MiB hugetlbfs pages (S15-11: `/mnt/huge`
mounted, pool 1024 + 7757 overcommit). Spread placement: workers 0-59 on the first sibling of cores 0-59, 60-119 on
the second. Unit: one timed sample (all passes, completion fence, last worker); seconds.

| Term | Formula | Inputs | Source | read120 | triad (60 or 120) |
| --- | --- | --- | --- | --- | --- |
| Pin transfer | W / 352e9 | W = 68.72 GB read, 206.16 GB triad (NGO, no RFO) | moonshot note, R01 p.27 [V] | 0.195 s | 0.586 s |
| Payload service | W / (297.8-338.0 GB/s) | ECC/refresh sensitivity | moonshot note [E] | 0.203-0.231 s | 0.610-0.692 s |
| Empirical class roof | W / best median | read 189.06 (S11-09 case 8, 2 MiB, 120 thr); triad 167.12 (sweep 3 case 15, 60 thr) | `stream_read_s11_09_bandwidth`, knc-memory-bandwidth.md [R] | 0.3635 s | 1.2336 s |
| Issue | lines x instr/line / (60 x 1.238e9 x 2) | triad 13.25 instr/line (S11-05 README count) | counted [R] | not binding | 0.10 s |
| Translation | page walks per 2 MiB crossed | 1024 pages per array; read120 2, triad120 6 live pages/core vs 8 entries | S15-11 note [E] | < 0.1% | < 0.1% |
| Chunk dispatch | calls per chunk | 1 call per 4096 lines (256 KiB) | counted | < 0.1% | < 0.1% |
| Occupancy (Little) | 60 N 64 / L | N and loaded L unknown | `production_usable_outstanding_lines`, `memory_load_latency_loaded` null | unknown | unknown |
| Bank/channel phase coincidence | — | address function unknown | R02 p.69 motivation only | unknown: **the term P2 measures** | unknown |

T_lb (conditional on the 352 GB/s pin rate): read 0.195 s, triad 0.586 s. T_pred for block is the measured history:
read 0.3635 s, triad60 1.234 s, triad120 2.80 s (73.64 GB/s). Utilization T_lb/T_meas at those: read 0.54, triad60
0.47, triad120 0.21. Issue and translation are far below; the gap sits in the unknown occupancy and phase terms.

**Mechanism H1 (the hypothesis this staging can falsify).** In block mode at 120 threads the two siblings of core c
own blocks exactly half the array apart (`lines*60/120 = 2^24` lines = 1 GiB), and triad's three arrays are 2 GiB +
128 B apart. Siblings share one core's issue, so they advance in lockstep: on 2 MiB pages, where page offset equals
physical offset below bit 21, each core keeps six streams on equal physical offsets (mod 2 MiB, within 2 lines),
i.e. on the same channel/bank pattern at different rows. Cyclic puts siblings 60 chunks (15 MiB) apart, so bits
18-20 differ; small pages randomize bits 12 and up. That fits the three history points: block 73.64, small pages
99.91, cyclic 147.87. H1 predicts: rotate recovers like cyclic (siblings 4140 chunks apart, an odd number of MiB);
**permuted 2 MiB chunks stay collapsed** (every worker sits at the same offset inside its own 2 MiB page);
initialization ownership does not matter on prefaulted huge pages (physical pages are fixed by the serial prefault;
ownership only leaves at most ~30 MiB of dirty lines in L2s, under 1% of 6 GiB).

## Prediction (written 2026-11-19, before any run)

Medians in GB/s, ranges are planning ranges (E), not intervals.

| Case (one allocation each) | block | cyclic | rotate | permute |
| --- | --- | --- | --- | --- |
| read120, block-owned init | 186-191 | 183-195 | 183-195 | 180-192 |
| triad120, block-owned init | 70-78 | 130-152 | within 10% of cyclic | 70-110 (H1) |
| triad60, block-owned init | 164-169 | within 3% of block | — | — |
| triad120, cyclic-owned init | within 5% of case 2 block | within 10% of case 2 cyclic | — | — |

Point forecast: **no read schedule gains 5%** (probability of a 5% read win about 20%), matching the moonshot's
0-25% read range at its low end; no triad120 schedule beats the triad60 block class winner (148 < 167), so the mixed
gain over the class winner is 0%. The 2x triad120 recovery is a rescue of a bad configuration, not a forecast over
the best baseline.

Falsifiers: H1 is rejected if permute recovers to at least 0.9x cyclic; "ownership causes the recovery" is rejected
if block-owned cyclic reaches 1.5x block; "timing phase alone matters" is rejected if rotate differs from cyclic by
more than 10% (same ownership, different phase).

## Decision rule (`p2_analyze.py` implements it)

1. References: read120 block vs 189.06 and triad60 block vs 167.12; over 3% drift makes this session the new
   baseline (compare schedules only inside an allocation). triad120 block is compared with 73.64 for information.
2. A **win** is median >= 1.05x block in the same allocation with min above block's max (non-overlapping samples).
3. Read: a schedule that wins on read120 survives only if neither triad120 nor triad60 under the same schedule loses
   more than 5% against block (no read gain traded for mixed loss).
4. Mixed: triad60 cyclic must win against triad60 block, or a triad120 schedule must beat the triad60 block (class
   winner) by 5% with non-overlapping samples.
5. Recovery: triad120 cyclic/block >= 1.5 with block-owned init -> schedule/translation; < 1.5 but >= 1.5 with
   cyclic-owned init (case 4) -> ownership/mapping; neither -> not reproduced on this image.
6. Each survivor runs `p2-confirm LABEL SCHEDULE`: fresh mapping, reversed ownership (initialized by the winning
   schedule), and 1536 MiB arrays. **Go** only if the win holds in all three. Otherwise **no-go** for a broad default
   (moonshot kill rule: gain under 5%, gone with a fresh mapping, or traded for mixed loss).
7. A go of 10% or more on read is the moonshot's bar for a runtime/compiler ticket plus a GEMV transfer check; 5-10%
   is useful but does not explain the gap.

## Card time

`p2`: 4 invocations, 12 schedule-cases; expected about 5 min (per schedule-sample about 3-4.5 s of
initialization/validation, which uses scalar modulo per element, plus 0.37 s read or 1.2-2.8 s triad timing; sweep 3
averaged 26 s per single-schedule case); cap 18 min of alarms, outer timeout 19 min. `p2-confirm`: 3 invocations of
two schedules, expected about 2.5 min per pair, cap 11 min. Expected P2 total about 10 min with two survivors; the
moonshot window is 20 min.

## Phase 2 ticket text

Not issued: the decision rule says no-go (no schedule won at a class reference). The draft written before the run
is kept below only so a later experiment with a different result can reuse it.

<details><summary>Draft (unused)</summary>

> **KNC runtime: address-phase-aware static ownership for streaming loops (S15-30 phase 2; lane gcc4, code, depth
> standard, new_test_files 1).** S15-30 measured, in one fixed 2 MiB-page allocation on the 7120P, `<schedule>` at
> `<label>`: `<median>` GB/s vs block `<median>` (`<gain>`%, samples `<min-max>` vs `<min-max>`), holding with a
> fresh mapping (`<gain>`%), reversed ownership (`<gain>`%) and 1536 MiB (`<gain>`%); triad60 `<...>`;
> output `.work/_state/s15-30-card/`. **Do.** If the winner is cyclic: no new schedule kind is needed (OpenMP
> `schedule(static, chunk)` already gives it); add to libgomp on `-march=knc` an opt-in environment switch
> (`GOMP_KNC_STATIC_CHUNK=<bytes>`, default off) that, for `schedule(runtime)` and `schedule(auto)` loops only,
> selects static with a chunk of `<4096 lines / element size>` iterations; never change plain `schedule(static)`
> semantics. If the winner is rotate or permute: add an opt-in KNC schedule for `schedule(runtime)`/`auto` only
> (`OMP_SCHEDULE=knc_rotate,<chunk>` or `knc_permute,<chunk>`) implemented in `libgomp/loop.c`/`iter.c` as a
> bijection of whole chunks, with the same iteration-to-thread assignment for equal trip counts and thread counts
> (so `nowait` reuse stays valid). Document both in the libgomp KNC notes with these measurements. **Acceptance.**
> Host/libgomp tests: every iteration exactly once for trip counts 0, 1, chunk-1, chunk+1 and 10^6 + 7 at 1, 7, 60,
> 120, 240 threads; same assignment on two consecutive loops; x86 libgomp unchanged (built only for k1om, x86
> identity left to the batch check). Card: membw `p2` triad120 and read120 cases built through the libgomp path
> reproduce S15-30's medians within 5%; labelled runtime/OpenMP panel (ADR-0015 pairs) with and without the switch
> on the OpenMP units; opt-in unless the panel shows no program slower. Never held-out programs.

</details>

## Results (card 2026-11-19 14:05-14:09 EST, `.work/_state/s15-30-card/p2.out`)

Medians of five samples, GB/s, min-max in brackets; each row is one allocation with its schedules interleaved.

| Case | block | cyclic | rotate | permute |
| --- | --- | --- | --- | --- |
| read120, block-owned init | **191.96** [189.65-192.26] | 186.46 [185.87-187.39], -2.9% | 185.62 [185.43-187.04], -3.3% | 191.06 [189.75-191.98], -0.5% |
| triad120, block-owned init | 74.97 [74.64-75.03] | 146.99 [142.78-150.36], 1.96x | 147.87 [139.94-150.95], 1.97x | 122.99 [120.67-138.12], 1.64x |
| triad60, block-owned init | **166.48** [164.54-166.60] | 157.53 [157.19-157.59], -5.4% | — | — |
| triad120, cyclic-owned init | 76.61 [76.43-76.83] | 148.67 [136.78-151.20], 1.94x | — | — |

References: read120 block 191.96 vs 189.06 (S11-09, +1.5%), triad60 block 166.48 vs 167.12 (-0.4%), triad120 block
74.97 vs 73.64 (+1.8%): no drift over 3% on the new MPSS 3.8.6 image, so the historical numbers still apply.
Model: T_lb/T_meas = 0.195/0.358 = 0.55 for read120, 0.586/1.238 = 0.47 for triad60, 0.586/2.750 = 0.21 for triad120
block.

Prediction against measurement:

| Predicted | Measured | Verdict |
| --- | --- | --- |
| read120 block 186-191 | 191.96 | just above the range |
| no read schedule gains 5% | best -0.5% (permute); cyclic and rotate lose 3%, samples not overlapping | held; cyclic is a real loss on read |
| triad120 block 70-78, cyclic 130-152, rotate within 10% of cyclic | 74.97, 146.99, rotate +0.6% vs cyclic | held |
| triad120 permute 70-110 (H1) | 122.99 (1.64x), wide spread | **missed**: H1 in its strong form is refuted |
| triad60 cyclic within 3% of block | -5.4%, non-overlapping | **missed**: cyclic costs the class winner 5% |
| ownership does not matter (cyclic-owned within 5%/10%) | block +2.2%, cyclic +1.1% | held |
| nothing beats triad60 167 | best triad120 147.87, -11.2% | held |

Decision (rule written before the run): **no-go**. No schedule gained 5% over block at either class reference
(read120 best -0.5%, triad60 cyclic -5.4%), and no triad120 schedule reached the triad60 class winner. The moonshot
kill rule for the broad-default proposal applies: no phase 2 runtime or libgomp ticket. The P2 share of the
moonshot's 205-240 GB/s read estimate is zero on this evidence. Keep block (contiguous) ownership as the default for
streaming at 1 thread/core (triad) and 2 threads/core (read).

What was learned (mechanism, for P3 and later work):
- **The triad120 collapse is caused by the timed schedule, not by who initialized the data.** Cyclic recovers 1.96x
  with block-owned initialization; cyclic-owned initialization changes block by +2.2% and cyclic by +1.1%. The
  third-sweep 73.64 -> 147.87 recovery reproduces in one fixed allocation (74.97 -> 146.99).
- **Rotating each worker's starting chunk adds nothing** (rotate vs cyclic +0.6% on triad120, -0.5% on read120):
  with cyclic ownership the start phase is irrelevant.
- **Equal offsets inside 2 MiB pages are not the whole cause** (H1 refuted in its strong form): permuted 2 MiB
  chunks keep every worker at the same page offset yet recover 1.64x, against cyclic's 1.96x. Inference, not
  measured: with a serial prefault the hugetlb frames are probably close to physically contiguous, so block
  siblings 1 GiB apart in virtual space are also about 1 GiB apart physically and agree in bits above 21 too;
  permute breaks those bits, cyclic also breaks bits 18-20. The conflict then depends on address bits on both sides
  of 2 MiB, which needs the P3 physical-address map to settle; it cannot be tuned from schedules alone.
- **What helps 2-thread triad hurts the class winners.** Cyclic 256 KiB chunks cost read120 2.9% and triad60 5.4%
  (samples not overlapping), consistent with the moonshot's listed risk of lost spatial prefetch at chunk switches
  (inference). A program that streams triad-like loops at 2 threads/core with block static schedules can lose
  half its bandwidth; the remedy measured here is 1 thread/core (triad60, 166.48), not a new schedule.
