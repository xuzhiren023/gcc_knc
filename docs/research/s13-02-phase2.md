# S13-02 phase 2: why four per core loses on short programs, and the density variable

Decision (2026-11-18, confirming batch): the default stays four per core; see the end of this note.

2026-11-18. Reads the phase 1 card batch (`.work/_shared/S13-02/capture`, lead run 2026-11-18, card 7120,
GCC `knc` 04233740366). Every number below is from those captures unless a source is named; medians of 5
runs (full profile) or 3 (3100, 5100). `s1`-`s4` are 60/120/180/240 threads, 1-4 per core, core places,
spread; `s4` is today's default written out. Plan and method: `s13-02-phase1.md`.

## Result of phase 1

Decision rule 2 (per-program) applied; rule 1 (per-region) failed.

| Program | `s1` | `s2` | `s3` | `s4` (default) | `s2` against `s4` | `s2` against the best |
| --- | --- | --- | --- | --- | --- | --- |
| NPB-CG | 0.772 s | 0.643 | 0.663 | 0.762 | -16% | best |
| NPB-EP | 1.966 | 1.917 | 2.283 | 2.320 | -17% | best |
| NPB-IS | 0.377 | 0.436 | 0.544 | 0.655 | -33% | +16% (`s1`) |
| NPB-MG | 0.769 | 0.821 | 0.923 | 0.997 | -18% | +7% (`s1`) |
| STREAM | 0.625 | 0.664 | 0.741 | 0.771 | -14% | +6% (`s1`) |

The 3100 and 5100 profiles agree: `s2` beats `s4` on all five in both (3% to 33%), and `s1` wins the same
three programs. Binding each thread to its own CPU (`p2` against `s2`) is 1-3% faster on all five, inside
the 5% gate; left alone. `d0` (nothing set) matches `s4` except its single cold first run of STREAM.

## Why four per core loses

The run is split into what the launcher and the region timer measured (seconds, full profile):

| Program | Setting | Wall | Load and exit (outside the process's own clock) | First region entry | Entries under 1 ms: count x ms each | Other region time |
| --- | --- | --- | --- | --- | --- | --- |
| NPB-CG | `s1` / `s2` / `s4` | 0.772 / 0.643 / 0.762 | 0.080 / 0.093 / 0.133 | 0.130 / 0.181 / 0.257 | 18 x 0.63 / 2 x 0.15 / 2 x 0.29 | 0.548 / 0.368 / 0.370 |
| NPB-EP | `s1` / `s2` / `s4` | 1.966 / 1.917 / 2.320 | 0.134 / 0.199 / 0.319 | 0.143 / 0.290 / 0.620 | 1 entry | 1.699 / 1.426 / 1.378 |
| NPB-IS | `s1` / `s2` / `s4` | 0.377 / 0.436 / 0.655 | 0.090 / 0.106 / 0.145 | 0.117 / 0.113 / 0.141 | 2 entries | 0.168 / 0.215 / 0.366 |
| NPB-MG | `s1` / `s2` / `s4` | 0.769 / 0.821 / 0.997 | 0.325 / 0.363 / 0.461 | 0.022 / 0.050 / 0.090 | 264 x 0.16 / 274 x 0.24 / 270 x 0.40 | 0.376 / 0.337 / 0.334 |
| STREAM | `s1` / `s2` / `s4` | 0.625 / 0.664 / 0.771 | 0.042 / 0.048 / 0.065 | 0.016 / 0.042 / 0.074 | 1 entry | 0.268 / 0.267 / 0.317 |

Three costs grow with the number of threads and none of them is the kernels' own speed:

1. **Starting the team.** The first region entry creates the threads. The probe (an empty 20 ms region)
   took 34 ms at 60 threads and 90 ms at 240: about 0.3-0.4 ms per thread. EP's first region also does
   fixed work per thread, so it grows from 0.14 to 0.62 s.
2. **Ending the process.** Time between the program's own last instruction and the launcher seeing it
   exit grows by 23 ms (STREAM) to 185 ms (EP) from 60 to 240 threads: 0.1-1 ms per thread. Cause not
   isolated (240 spinning threads to stop and their stacks to unmap is the likely one: inference).
3. **Entering a region.** An entry under 1 ms costs 0.16 ms at 60 threads, 0.24 at 120 and 0.40 at 240
   (MG, 270 such entries: 63 ms more at `s4` than at `s1`). This matches S9-15's 0.30 ms at 240.

Together these are 60-100% of the gap on CG, EP and MG. In MG the regions themselves are *faster* at four
per core (0.334 against 0.376 s) and the run is still 30% slower. The whole runs last 0.4-2.3 s, so a
fixed 0.1-0.5 s decides them.

The kernels' own behaviour, once the fixed costs are removed ("other region time"):

| Kind | Program | `s1` | `s2` | `s4` | Reading |
| --- | --- | --- | --- | --- | --- |
| Issue-bound | EP main loop | 1.699 | 1.426 | 1.378 | two per core gives 96.6% of four |
| Issue-bound, sparse | CG | 0.548 | 0.368 | 0.370 | flat from two (`s3` 0.320 is best) |
| Stencil | MG | 0.376 | 0.337 | 0.334 | flat from two |
| Bandwidth-bound | STREAM | 0.268 | 0.267 | 0.317 | four per core 19% slower |
| Random access | IS | 0.168 | 0.215 | 0.366 | four per core 2.2x slower than one, 1.7x slower than two |

This is what the phase 1 model said: one context issues every second cycle, so two threads fill a core's
issue slots (`thread_issue_interval`, `core_bundle_rate` in `knc-machine.yaml`, V); threads three and
four help only where misses overlap, and hurt where the core's cache or the memory bus is the limit.
Spinning siblings are not the cause: with DELAY 128 they cost about 1% (S9-08), and at `s4` in these
regions every sibling is working, not spinning.

## Why the mixed replay cost so much

libgomp keeps a pool the size of the last team. When a region asks for fewer threads the surplus threads
leave the pool and exit (`libgomp/team.c`, `gomp_team_start`: the dock barrier is re-initialised and "the
extra threads should be exiting"); when the next region asks for more, they are created again with
`pthread_create`. So every region entry that grows the team pays thread creation:

| Program | Growing entries | Growth | Cost per entry | Per created thread |
| --- | --- | --- | --- | --- |
| NPB-MG | 117 (three region functions) | 60 -> 240 | 58-92 ms | 0.3-0.5 ms |
| NPB-MG | 35 | 60 -> 120 | 46 ms | 0.8 ms |
| NPB-CG | 16 | 60 -> 180 | 63 ms | 0.5 ms |
| STREAM | 20 | 60 -> 120 | 40 ms | 0.7 ms |
| NPB-EP | 1 | 60 -> 240 | 535 ms (with its per-thread set-up) | 3 ms |

MG: 152 growing entries account for 10.9 of its 11.6 s. A per-region policy would first need a pool that
keeps unused threads docked. The per-region bound it could then reach is 1-9% over the best single
density, so the policy is not proposed.

**Keeping surplus threads docked is not a trivial change** (lead question, 2026-11-18). The dock is one
counting barrier whose threshold is the team size: the master releases every docked thread together, and
a released thread that was given no function exits (`gomp_thread_start`). Parking the surplus instead
needs, in the shared `team.c` and not only in the KNC files:

- a second place to wait for threads outside the team, or a dock that releases only members (releasing
  all 240 and collecting the idle ones again would put the 240-thread entry cost on every small region);
- pool bookkeeping for parked threads (`pool->threads`, `threads_used`, `gomp_managed_threads`, the
  busy-count that selects the throttled spin, and pool teardown in `gomp_free_pool_helper`);
- binding: with spread, a team of another size puts its members on other places, and today a thread on
  the wrong place for its new slot is also made to exit and is created again (`affinity_count`), so a
  shrink followed by growth would still create threads unless parked threads are matched by place;
- the idle siblings' cost while parked and spinning (about 1% at DELAY 128, S9-08) and when they sleep.

Proposed as a follow-up ticket (deep, shared libgomp code, with a stress test for shrink-grow sequences
and a card measurement of region entry after a shrink); it matters to programs that use `num_threads`
or `omp_set_num_threads` with varying sizes, not to the default.

## Weighing the long-running evidence

| Program | Run | Threads 60 / 120 / 180 / 240 | Two per core against four | Source |
| --- | --- | --- | --- | --- |
| knc-boinc MilkyWay, large | 24 s | - / 25.80 / 24.44 / 24.41 s | +5.7% (single runs, about 4% spread) | knc-boinc `STATUS.md` 2026-11-17 window, read-only |
| HPCG 104³ | 10 min | 0.1242 / 0.1215 / - / 0.1223 GFLOP/s | -0.7% | `m4-baseline.md` OpenMP side panel (S11-18) |
| PhiChat | - | 2 per core for small decode, 4 for large decode and prefill | not our default: it sets its threads | `s14-cross-project-review.md` |

knc-boinc's result does not contradict phase 1: a 24 s run does not see the 0.1-0.5 s fixed costs, and
its kernels are the issue-bound kind, where two per core is within a few percent of four (EP here: 3.5%).
What phase 1 adds is the other kind: programs whose kernels lose 19% to 2.2x at four per core. knc-boinc's
ticket S13-16 (MilkyWay at 60/120/240, two 120-thread tasks against one of 240, and a libgomp
micro-benchmark) had no results when this was written.

Regret of each fixed default over the seven programs, steady-state kernels only (no start-up, no exit):

| Default | Worst case | Where |
| --- | --- | --- |
| 4 per core (today) | 2.2x slower than the best | IS; STREAM 19% |
| 2 per core | 28% slower than the best | IS against `s1`; CG 15% against `s3`; boinc 5.7%, EP 3.5% against four |
| 1 per core | 71% slower than the best | CG against `s3`; EP 23% |

Whole runs (the table at the top) say the same more strongly. Two per core has the smallest worst case in
both views, and it halves thread stacks and start-up for every program that does not ask for more.

## Proposal (implemented, then rejected by the confirming batch: the default stays four)

libgomp on KNC keeps its core places and spread binding and changes one number: the default team.

- **Default:** when libgomp builds its own core places and `OMP_NUM_THREADS` is not set,
  *nthreads-var* is the sum over the cores of min(2, CPUs of that core in the affinity mask): 120 on a
  7120, 118 on a 5110P, 112 on a 3120. With spread binding that is two threads per core, free among the
  core's CPUs, which is exactly `s2`.
- **Override:** `GOMP_KNC_THREADS_PER_CORE=1..4` picks the density (4 is the old default). Anything
  else is reported and ignored, as `GOMP_KNC_DELAY` is.
- **Explicit settings win, unchanged:** `OMP_NUM_THREADS`, `num_threads`, `omp_set_num_threads` set the
  team as before, whatever the variable says. `OMP_PLACES` or `GOMP_CPU_AFFINITY` given by the user means
  libgomp builds no core places, so neither the default nor the variable applies and the team is the
  generic one (one thread per available CPU). `omp_get_num_procs` still reports all CPUs of the places.
- **Fallback:** if the card's topology cannot be read, no core places are built and the generic default
  applies, as today.
- **Shown:** `OMP_DISPLAY_ENV=verbose` prints the density in use.
- **No calibration, no per-region change:** the cost counted for calibration is zero.

Not done here, and each would recover part of the gap for programs that ask for 240: cheaper region
entry at 240 threads (0.40 against 0.16 ms), keeping surplus threads docked instead of exiting, and the
exit cost. They are separate tickets if the lead wants them.

```text
Model
Region / fixed work / profile share p / plausible s / Amdahl cap: whole program run, default team /
  one complete run / p = 1 / s = s4 time over s2 time: 1.16-1.50 on the five short programs (measured),
  0.95-1.00 on the long ones (boinc, HPCG, measured elsewhere) / not a kernel change: no Amdahl cap
Hardware / effective profile / cores / threads per core / compiler commit: 7120, full (3100, 5100 as
  runner profiles) / 60, 56, 59 / 2 against 4 / knc 04233740366 plus this ticket's libgomp commit
Accounting unit / time unit / evidence date / uncertainty band: one run / seconds / 2026-11-18 / 5%,
  and the run-to-run range
```

| Term | Formula | Inputs | Source | Value at 120 against 240 threads |
| --- | --- | --- | --- | --- |
| Team start | (N - 1) x c | c = 0.3-0.4 ms | probe [R, this batch] | -35 to -50 ms once |
| Process exit | N x e | e = 0.1-1 ms | load-and-exit column [R] | -17 to -120 ms once |
| Region entry | entries x f(N) | f = 0.24 against 0.40 ms | MG entries under 1 ms [R] | -0.16 ms per entry |
| Issue-bound kernel | W / (n x min(k/2, 1)) | `thread_issue_interval` [V] | EP, CG, MG, boinc [R] | 0 to +6% |
| Memory-bound kernel | bytes / B(k) | B falls beyond 1-2 per core | STREAM, IS [R] | -16% to -41% |

```text
T_lb: none (a default, not a kernel).
T_pred: the new default (nothing set) equals s2 within the run-to-run spread on every program, and s4,
  s2, s1 set explicitly are unchanged from phase 1.
T_meas: confirm.sh, below: NPB-EP class B s2 +2.6% against s4; MilkyWay no valid run.
Decision rule (lead, 2026-11-18, before the run): two per core becomes the default only if it is at
  most 3% slower than four per core on every long compute-bound case in the batch (NPB-EP class B and
  the MilkyWay pilot, s2 against s4); otherwise the default stays four and the variable and the
  guidance ship (GOMP_KNC_DENSITY_DEFAULT back to 4, one line and its test).
Also rejects the implementation: the new default more than 3% from explicit s2 on two programs, or a
  wrong thread count in step 1.
```

Prediction for the rule, from class A: EP's main loop was 3.5% slower at two per core (1.426 against
1.378 s), and each run also saves about 0.4 s of fixed cost. At class B (four times the work, about 5.5 s
of loop) that predicts, for the whole run, two per core about 4% faster if the fixed costs stay as at
class A (6.2 against 6.45 s) and 3.5% slower on the loop alone: **close to the 3% line** for anything
longer. knc-boinc measured +5.7% on a 24 s MilkyWay run (single runs, 4% spread). So the rule may
well keep the default at four; the batch decides.

## Confirming batch (`.work/_shared/S13-02/confirm.sh`, lead only)

All jobs use this ticket's `libgomp.so.1` (`libgomp-new/`, from the slot 4 build tree, not installed:
nothing was written to `gcc-knc-16.2.0` or `gcc-knc-16.2.0-4`) and the phase 1 binaries; captures go to
`capture/new-*.out`. Staged by `tools/s13_02/stage.py confirm`.

| Step | Job | Expected | Card time |
| --- | --- | --- | --- |
| 1 | probe: `d0,k1,k2,k3,k4,n3,n4,t0,s4` | S13_PLACE threads 120, 60, 120, 180, 240, 180, 240, 240, 240 with that many per core on 60 cores (`n3`, `n4` set `GOMP_KNC_THREADS_PER_CORE=1` too, so `OMP_NUM_THREADS` must win; `t0` is `OMP_PLACES=threads` alone) | 2 min |
| 2 | STREAM, CG, MG, EP, IS: `d0,s4,s2,s1` x 5 | `d0` equals `s2`; `s4`, `s2`, `s1` as in phase 1 | 6 min |
| 3 | NPB-EP class B: `d0,s4,s2,s1` x 5 (new build, `NPB-EP-B/`) | decision rule: `s2` at most 3% slower than `s4` | 3 min |
| 4 | HPCG: `s4,s2,s1` | GFLOP/s within 5% of each other (mostly serial set-up: for the record) | 30 min |
| 5 | MilkyWay pilot: `s4,s2` (file list no longer names `milkyway-nbody` twice) | decision rule, as step 3; run time unknown, capped at 20 min a run | up to 40 min |

Read with `python .work/_shared/S13-02/analyze.py table .work/_shared/S13-02/capture/new-[A-Z]*.out`.

Staged 2026-11-18 21:04 EST from the slot 4 build of GCC dfc36fb1f9e (stamp clean; `libgomp-new/libgomp.so.1`
is byte-identical to `gcc-build-4/k1om-mpss-linux/libgomp/.libs/libgomp.so.1.0.0`); NPB-EP-B built at class
B. Expected card time: about 41 min for steps 1-4, plus at most 40 min for step 5.

## Result of the confirming batch and decision (2026-11-18 22:50 EST)

Lead ran `confirm.sh`, every job exit 0 (log `.work/_state/logs/s13-02-confirm.log`, captures
`capture/new-*.out`, `capture/table-new.txt`). Medians of 5 runs (EP class B, short programs), single runs
(HPCG, MilkyWay).

| Case | `d0` (new default, 120) | `s1` | `s2` | `s4` | `s2` against `s4` |
| --- | --- | --- | --- | --- | --- |
| NPB-EP class B, whole run | 6.353 s | 7.104 | 6.246 | 6.090 | **+2.6%** (main loop 5.734 against 5.283: +8.5%) |
| HPCG 104³, whole run (for the record) | - | 534.6 s | 539.3 | 484.9 | +11.2% |
| MilkyWay pilot | - | - | invalid | invalid | no data: both runs killed at the 1200 s limit (status 137) |
| knc-boinc S13-16, MilkyWay 40k step (read-only, lead note 21:30 EST) | - | 85.4 ms (60) | 66.3 ms (120) | 60.3 ms (240) | **+10%** |
| NPB-CG / EP / IS / MG / STREAM (class A) | 0.644 / 1.875 / 0.484 / 0.881 / 0.676 | 0.789 / 1.908 / 0.369 / 0.753 / 0.622 | 0.645 / 1.867 / 0.443 / 0.817 / 0.656 | 0.776 / 2.323 / 0.660 / 0.973 / 0.799 | -17% / -20% / -33% / -16% / -18% |

**Rule applied as fixed:** two per core becomes the default only if it is at most 3% slower than four on
every long compute-bound case. EP class B passes (+2.6%); the MilkyWay pilot gave no valid run, so it
cannot pass; the one MilkyWay measurement there is (knc-boinc S13-16, 40k) is +10%, and HPCG, outside
the rule, is +11%. **The default stays four per core** (`GOMP_KNC_DENSITY_DEFAULT 4`, GCC e7db23b5225);
`GOMP_KNC_THREADS_PER_CORE=1..4` and the guidance ship.

Other findings of the batch:

- Step 1 is right: the probe saw 120, 60, 120, 180, 240, 180, 240, 240, 240 threads at
  `d0,k1,k2,k3,k4,n3,n4,t0,s4`, 1-4 per core as asked; `OMP_NUM_THREADS` won over the variable.
- The new default at 120 (`d0`) matched explicit `s2` on CG and EP but was 9% (IS), 8% (MG) and 3%
  (STREAM) slower, mostly in the first region (MG 0.131 against 0.083 s, STREAM 0.066 against 0.043 s).
  The main difference between them is that `s2` gives `OMP_PLACES` itself, so libgomp's own core places
  are not built. Cause not isolated. It also applies to `GOMP_KNC_THREADS_PER_CORE=2` now; a user who
  wants two per core can set `OMP_PLACES=cores OMP_NUM_THREADS=120` instead.
- The MilkyWay pilot runs longer than 20 min at both densities; a rerun needs a smaller workload or a
  higher limit.
- HPCG at four per core was 11% faster than at two in this batch, against 0.7% the other way in
  S11-18's side panel (GFLOP/s); the gap is in two regions (-96192: 10.4 against 38.4 s), single runs.

## User texts

- `libgomp.texi` (GCC e7db23b5225, KNC section), `docs/gcc-knc-flags.md` (threads per core) and
  `docs/USING.md` (section 5): the default is four per core (240), `GOMP_KNC_THREADS_PER_CORE` sets 1-4,
  and when to try 2 or 1 (short programs, many small regions, streaming code). The default is unchanged,
  so there is no old default to restore.
- `--param knc-threads-per-core` defaults to 4, which matches the runtime default again.

Docked surplus threads: not a trivial fix, a follow-up (see "Why the mixed replay cost so much").

## Not done, not proven

- The slot 4 library was not rebuilt after the revert (only `GOMP_KNC_DENSITY_DEFAULT` and the manual
  changed; the host test reads `card.h`). With the default at 4, `d0` is the generic 240-thread team built
  over core places, as before this ticket; not rerun on the card.
- Why `d0` at 120 was slower than explicit `s2` on IS and MG is open (above).
- WRF and PhiChat set their own thread counts and are not affected; no run of either is claimed.
- The exit cost's cause is an inference.
