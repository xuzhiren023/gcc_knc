# S13-02 phase 1: per-region thread density, staged card batch and model

2026-11-18. No libgomp change and no card job in this phase. GCC `knc` 04233740366, installed prefix
`.work/_shared/gcc-knc-16.2.0`. Everything below marked "predicted" is a prediction, not a result.

## Question

Does choosing 1, 2, 3 or 4 workers per core for each parallel region beat one setting for the whole
program, on the corpus OpenMP builds, by enough to pay for a runtime policy? The batch separates three
things that the earlier whole-run panels mix:

1. the default (four per core) against the best single setting for a program;
2. the best single setting against the best setting per region;
3. binding: free within a core (today), one CPU per thread, and cores filled four deep ("compact").

## What already exists (reused, not re-measured)

Historical OpenMP side panel, `docs/research/m4-baseline.md` "OpenMP side panel" (S11-18, card 7120,
launch to exit, median of 3, each thread on its own CPU, older spin default):

| Program | 60 threads | 120 | 240 (default) | default / best |
| --- | --- | --- | --- | --- |
| NPB-CG | 0.859 s | 0.661 | 0.729 | 1.10 |
| NPB-EP | 1.987 | 1.932 | 2.156 | 1.12 |
| NPB-IS | 0.367 | 0.398 | 0.573 | 1.56 |
| NPB-MG | 0.505 | 0.500 | 0.583 | 1.17 |
| STREAM | 0.630 | 0.655 | 0.766 | 1.22 |
| HPCG (GFLOP/s, higher is better) | 0.1242 | 0.1215 | 0.1223 | flat, within 2% |

These runs last 0.4 to 2.2 s, so starting 240 threads and the harness's own work (STREAM's 400 MB array
dump, the environment report) are a visible part of each. They cannot say whether the regions themselves
are slower at four per core. That is what the region timer adds.

Other inputs: region entry with a warm 240-thread team costs 0.30 ms (S9-15 lead note 2026-11-11, card,
reported); a spinning sibling at DELAY 128 costs a worker about 1% (same note); STREAM-class kernels
reach their best rate at one thread per core, 164-186 GB/s, read-only at two
(`knc-machine.yaml` `stream_sweep2_bandwidth`, R); one thread can issue at most every second cycle and a
core one bundle per cycle (`thread_issue_interval`, `core_bundle_rate`, V).

## Findings before any run

- **The knc-boinc 28% is not established.** Their own lead note of 2026-11-18 on S10-11 says the 57.3 s
  figure is from a different build (unbatched), no run of the batched package without the affinity
  settings is recorded, and a real task ran in the same time with and without it. Our ticket note cites
  it as evidence; treat it as a hypothesis. Their "compact" was also not fewer cores: it was 240 threads
  each bound to one CPU instead of free within its core. Configuration `p4` against `s4` tests exactly that.
- **Sibling order disagrees between two notes.** knc-boinc `s10-df-batch.md` says our default makes
  siblings `t, t+60, t+120, t+180`; `team.c` (spread, more threads than places) and `knc-libgomp.md`
  section 3 say `4c .. 4c+3`. Step 1 of the batch prints the CPU of threads 0-4 and settles it.
- **A region is coarser than a loop.** NPB-CG's solver is one parallel region with 18 worksharing loops
  inside (`cg.f90:465`); a per-region policy cannot give its sparse product and its dot products different
  team sizes. NPB-MG calls the same region functions at every grid level, so "per region" must mean
  per (function, size) to help there. The timer reports entries under 1 ms per region to show this.
- **HPCG takes about 10 minutes a launch at any thread count** (S11-28 pilot: 30 launches in 325 min,
  one OpenMP launch 589 s), most of it serial setup and the serial reference smoother. It is optional
  in the batch, with three settings only.
- **Class A is small for 240 threads.** If the regions that matter last under about 50 ms a run, the
  spread will decide the result; rerunning NPB at class B needs the class made a parameter of
  `tools/corpus.py`'s NPB recipe and is not staged here.

## Method

Per-region timing is an **OMPT-free link-time wrapper**, not the corpus harness (which only times launch
to exit): `tools/s13_02/region_wrap.c` is linked into the unchanged corpus OpenMP builds with
`-Wl,--wrap=` for the eleven `GOMP_parallel*` entry points GCC 16 emits. For each outermost region
(keyed by its outlined function) it records entries, total and longest time, and entries under 1 ms, and
writes them at exit. It reads the clock twice per entry and reports that cost. It can also set a
region's team size from an environment table when the program asked for the default: with core places and
spread binding, 60/120/180/240 threads are exactly 1-4 per core, so a per-region policy is replayed with
existing controls only.

`density_launch` runs all settings inside one `card_run` job per program and profile, in rotated order,
and uses only `OMP_NUM_THREADS`, `OMP_PLACES` and `OMP_PROC_BIND` (n = granted cores: 60, 56, 59):

| Name | Threads | Places and binding |
| --- | --- | --- |
| `s1`-`s4` | k·n | one place per core, spread: k per core, free among the core's CPUs. `s4` is today's default written out |
| `p1`-`p4` | k·n | k single-CPU places on every core, close: each thread on its own CPU |
| `c1`-`c3` | k·n | all single-CPU places in core order, close: k·n/4 cores filled four deep |
| `d0` | 240 | nothing set (once per program: checks that `s4` equals the default) |
| `mixed` | per region | `s4` plus the per-region table |

Spin (`GOMP_SPINCOUNT`, `GOMP_KNC_DELAY`) stays at the defaults: 200 ms and DELAY 128. In `mixed`, the
threads a region does not use stay docked and spinning beside the workers, which is the real cost a policy
would pay; S9-15 measured it at about 1%.

Programs: STREAM (built from `stream.c` directly, without the corpus dump wrapper), NPB-CG, MG, EP, IS
class A, HPCG 104³ fixed work, MilkyWay N-body with `-fopenmp` (the M5 corpus case). All `-O2 -march=knc
-fopenmp`, linted. No held-out program was unpacked, compiled or run: only the NPB and HPCG archives and
`stream.c` were extracted (to `.work/_state/s13-02/src`). Each run must end with exit 0, the timer's
totals and the program's own verification line, or it is left out of every median.

## Model

knc-twin is not used: it models one kernel on one core and has no thread-density input. The model is
work, span and shared-resource roofs.

```text
Model
Region / fixed work / profile share p / plausible s / Amdahl cap: every outermost parallel region of
  the seven programs / one complete run / p per region unknown (first measured by this batch) /
  s unknown / whole-run cap from the historical panel: 1.10-1.56x for a per-program choice
Hardware / effective profile / cores / threads per core / compiler commit: 7120, full (3100 and 5100
  as runner profiles only) / 60, 56, 59 / 1-4 / knc 04233740366
Accounting unit / time unit / evidence date / uncertainty band: one program run / seconds /
  2026-11-11..18 / 15%, and at least the run-to-run range of each region
```

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| Issue-bound work | T = W / (n · min(k/2, 1)) | one context issues every 2nd cycle; a core issues 1 bundle per cycle | `thread_issue_interval`, `core_bundle_rate` [V] | k=2 is at most 2x k=1; k=3, 4 add nothing in this term |
| Stall-bound work | T = W / (n · k) while misses overlap | dependent loads leave issue slots free | `memory_load_latency_loaded`: no value for these loops | up to k; unknown per region |
| Bandwidth-bound work | T = bytes / B | B = 164-186 GB/s, best at 1 per core (read: 2) | `stream_sweep2_bandwidth` [R, full profile only] | k=1 best; 3100/5100 unknown |
| Region entry and exit | N_r · f(k·n) | f(240) = 0.30 ms warm | S9-15 lead note [R] | 0.30 ms per entry at 240; f(60..180) unknown |
| Team size change | N_changes · g | new team, re-dock | none | unknown: measured by `mixed` |
| Idle siblings spinning | about 1% of the worker | DELAY 128 | S9-15 lead note [R] | about 1% |

```text
T_lb: per region, min over the 11 settings of its measured time (plus the best single setting's time
  outside regions). Conditional and empirical: it ignores the cost of changing the team.
T_pred (per-region gain over the best single setting, predicted): under 5% for STREAM, EP, IS, CG and
  HPCG, because each has one resource class or one dominant region; MG and MilkyWay unknown.
  Per-program gain over the default (predicted from the historical panel): 10-56% on five programs,
  but partly start-up; the regions' own share is unknown.
T_meas: not measured.
Bound utilization / prediction ratio: not available before the batch.
Diagnosis / dominant term / decision: none yet; decision rules below.
Candidate: a per-region policy only if `mixed` passes the gate; otherwise a per-program default.
Rejects the prediction: `mixed` at least 5% faster than the best single density on two programs.
```

## Decision rules (fixed before the run; `analyze.py decide`)

Times are whole runs (regions plus everything else), medians of valid runs, full profile.

1. **Per-region policy (phase 2 as the ticket describes):** the `mixed` replay is at least 5% faster
   than the best single density (`s1`-`s4`) on at least two programs, and on no program more than 2%
   slower. The replay table changes a region only if it is at least 1% of the run and its own gain is
   at least 3%.
2. **Per-program default instead:** rule 1 fails, and the best single density is at least 5% faster
   than `s4` on at least two programs. Then the finding is that four per core is the wrong default
   (which k, and whether by a start-up probe or a fixed value, is the lead's call), not a per-region policy.
3. **No-go:** neither.

Read separately, not gated: `p4` against `s4` (does binding each thread to a CPU matter: the knc-boinc
claim); `c1`-`c3` against `s1`-`s3`; `d0` against `s4` (must agree within the spread); 3100 and 5100
against full (same winner per region or not). A binding effect of 5% or more on two programs is a default
question of its own and goes to the lead as a separate note.

## Staged batch (`.work/_shared/S13-02/`)

`batch.sh` holds the exact `card_run` lines (all `--benchmark`, `--transfer ssh`, 3100/5100 by
`--profile`); `files-<program>.txt` are the upload lists; captures go to `capture/`. Run it from the main
checkout in Git Bash, or line by line. Per-run kill limit 40 s for the short programs.

| Step | Jobs | Runs | Expected card time |
| --- | --- | --- | --- |
| 1 placement probe, full | 1 | 12 | 2 min |
| 2 sweep, full: STREAM, CG, MG, EP, IS; 11 settings x 5 + `d0` | 5 | 280 | 10 min |
| 3 MilkyWay pilot, full: `s4`, `s1` | 1 | 2 | unknown; capped at 40 min |
| 4 `mixed` replay, full: `s4`, best single, `mixed` x 5 | 5 | 75 | 7 min |
| 5 sweep, 3100 and 5100: 11 settings x 3 + `d0` | 10 | 340 | 17 min |
| 6 optional HPCG, full: `s4`, `s1`, `s2` | 1 | 3 | 30 min |
| 7 optional MilkyWay sweep, full, 1 run each | 1 | 12 | 12 x the pilot's run |

Steps 1, 2, 4 and 5: **about 36 min** (run times from the historical panel, compact settings taken as up
to 4x longer, and an assumed 1 min of `card_run` overhead per job, which is not measured here). With the
pilot, 40 to 76 min. Step 4 reads step 2's captures (`analyze.py replay`), so it must follow it.

Afterwards: `python .work/_shared/S13-02/analyze.py table capture/full-*.out` prints seconds per region
and setting; `decide` prints the rule that applies.

## Not done, not proven

- Nothing here has run on the card. The launcher and timer are tested on the host only (Cygwin GCC 14,
  two pretended cores): records, place lists and the region table; not the
  per-run kill limit, KNC's sysfs topology read or real binding. Step 1 is the first native check; stop if it fails.
- `card_run` overhead per job, MilkyWay's run time and every region share are unknown until the batch.
- WRF (about 9,850 regions per rank-step, barrier wait 45-58% of samples,
  `s14-cross-project-review.md`) is the strongest case for this ticket and is not in the corpus. The
  wrapper is one object and eleven link flags, so the staged smpar build could be relinked with it;
  that is PhiWeather's program and the lead's decision.
