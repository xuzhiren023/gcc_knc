# S15-20: libgomp on KNC parks the threads a shrinking team no longer needs

Status 2026-11-19 (engineer): model, design and failing host tests; nothing of this ticket has run on the card.
Evidence so far is S15-17 (`s15-17-libgomp-costs.md`, card 2026-11-19, 7120, libgomp at knc 6d112cddb75 and
788233f888a) and S13-02 phase 2 (`s13-02-phase2.md`, card 2026-11-18). Source references are to the slot 4 tree
at knc 547149516e1.

## Mechanism today (source)

`team.c` `gomp_team_start`, non-nested: the pool holds the members of the last team, waiting on one counting
barrier (the dock). The master sets up each member it keeps, releases the dock, and every thread it gave no function
leaves `gomp_thread_start` and exits. A later larger team calls `pthread_create` for each missing slot. With a
place list (KNC builds core places and binds spread by default) the members a smaller team keeps are chosen by
place (`affinity_thr`): 240 -> 60 keeps one thread on each core and lets the other three exit.

## Model (deep tier)

```text
Model
Region / fixed work / profile share p / plausible s / Amdahl cap: one region entry that grows the team after a
  smaller one (60 -> 240 unless said) / p: NPB-MG mixed replay 10.9 of 11.6 s (94%, S13-02), NPB-CG mixed about
  1.0 of 1.55 s, STREAM mixed about 0.8 of 1.38 s; 0 for a program that never changes its team size / s 100-400
  on the grow entry / MG mixed cap 1/(1-0.94) = 16.7, with s = 250: 15.7
Hardware / effective profile / cores / threads per core / compiler commit: 7120, full, 60, 1-4, knc 547149516e1
Accounting unit / time unit / evidence date / uncertainty band: one region entry / us / 2026-11-19 (S15-17) /
  factor 2 on the predicted entry (line counts from the struct layout, no trace; dock arrival overlap assumed)
```

| Term | Formula | Inputs | Source | Value, 60 -> 240 (30 -> 120) |
| --- | --- | --- | --- | --- |
| Today: create the missing threads | C x t_create | C = 180 (90); t_create = 0.44 ms (0.66) | S15-17 shrink-grow, grow region 79.6 ms (59.6) [R] | 79,600 (59,600) |
| Keep the old members (both builds) | M x t_setup | M = 59 (29); 0.5 us with the fork prefetch | S15-17 A/B: 121 us / 239 [R] | 30 (15) |
| Recall a parked thread, master side | C x L x t_line | L = 3-4 lines of the thread's data written (fn, data, park word and ts; task; place), no prefetch; t_line = 192 ns | layout (`libgomp.h` struct gomp_thread, KNC line padding), counted; S8-10 [R] | 105-140 (52-70) |
| Recalled threads reach the dock | C x t_line, overlapping the master's loop | one RMW each on the dock's `awaited` line | `config/linux/bar.h`; S15-17 join 7-9 us for 240 [R] | 10-35 |
| Release and join | as a steady region | - | S15-17: join 9 us [R] | 10-20 |
| Wake, only if the parked threads sleep (over 200 ms parked, or passive) | C x w | w = 16 us | S15-17: (4122-312)/239 [R] | +2,900 (+1,450) |
| Shrink: park the surplus | C x 1 x t_line | link and park word, both in line 0 of each | counted | +35 on today's 243 |

```text
T_lb: none claimed (a runtime protocol, not a bound on work). Reference floor: a steady 240-thread region is
  146 us (S15-17 B); a grow entry cannot be expected below that.
T_pred, grow 60 -> 240 with the parked threads still spinning: 30 + 105..140 + 10..35 + 10..20 = 155-225 us;
  with the factor 2 band 0.15-0.5 ms. Today 79.6 ms: 160-500x.
T_pred, same after more than 200 ms at the small size (asleep): 3.1-3.5 ms: about 25x.
T_pred, shrink 240 -> 60: 260-320 us (today 243).
T_meas: today's values are S15-17's; this ticket's are the staged A/B.
Dominant term today: thread creation (99.9% of the grow entry). After: the master's serial recall writes.
```

Predictions, B against A (A = knc 547149516e1 built in slot 4, B = this ticket):

- `shrink_grow` at 240 (quarter): grow 0.15-0.5 ms against about 80; at 120: 0.1-0.3 ms against about 60. Rejected if
  the grow entry at 240 is above 4 ms (under 20x): then the recalled threads do not come back as modelled.
- Grow after a 300 ms gap at the small size: 2.5-4.5 ms.
- Shrink entry: at most 1.5x A.
- Thread count: the probe's count of distinct kernel thread IDs stays at the largest team in B and grows with every
  grow entry in A.
- Places: the place of every thread number, and each thread's affinity mask against its place, are the same in A and B
  after every shrink and grow.
- Work at the small team while 180 threads are parked and spinning (first 200 ms): at most 3% slower than A (S9-08:
  spinning siblings with DELAY 128 cost about 1%); after they sleep: equal.
- NPB-MG mixed replay: 0.72-0.90 s against 11.6 (the per-region bound is 0.698 s plus 152 grow entries). NPB-CG
  mixed: 0.60-0.70 s against 1.55. Rejected if NPB-MG mixed is above 1.5 s.
- Programs that keep one team size (NPB-CG, NPB-MG at the default, `omp_cost all`): within run-to-run spread; the
  only added work on their path is one read of the park word per thread per region.

## Design

Parking is in the KNC files; the shared `team.c` gets four hook macros that are empty unless a config header
defines them, as S15-17's prefetch hook. A copy of `team.c` under `config/linux/knc` was rejected: the thread's
idle loop, the choice of surplus threads and the creation loop are inside its static functions, 1,100 lines that
would then no longer follow upstream. With the macros undefined the preprocessed text of `team.c` is the same as
before, so x86 output is unchanged.

| Hook in `team.c` | Where | KNC definition (`config/linux/knc/team.c`) |
| --- | --- | --- |
| `gomp_thread_parked (pool, thr)` | `gomp_thread_start`, after the dock wait, before the thread reads its function | if the thread's park word is set: wait for the recall (spin as the dock does, then `futex_wait`), bind to the new place if told to, go back to the dock |
| `gomp_team_start_park (...)` | `gomp_team_start`, after the loop that sets up the kept members | record every surplus thread (the slots above the new size, or what is left on the `affinity_thr` lists) under its place and set its park word |
| `gomp_team_start_unpark (pool, start_data)` | creation loop, before `pthread_create` | take a parked thread for the slot: give it what a new thread gets from `start_data`, recall it; it arrives on the dock as a new thread would |
| `gomp_pool_unpark (pool)` | `gomp_free_thread`, `gomp_pause_host` | make every parked thread a member again so that the existing teardown ends it |

- **Park word** (`int park` in `struct gomp_thread`, `#ifdef __k1om__`, in the first line, with `fn`, which a thread
  that leaves the dock reads anyway and the master writes anyway, so an unchanged team pays no further line): RUN,
  PARKED, ASLEEP, RECALL, REBIND. The master writes PARKED while the thread waits on the dock and RECALL/REBIND once later; the
  thread reads the word only after it leaves the dock, and reads its function only after the word is RUN again and
  it has passed the dock a second time. A recall that comes before the thread has looked is therefore not lost,
  and the thread never runs a function without having been counted on the dock.
- **Lists** (`config/linux/knc/park.h`, no libgomp types, host-tested): parked threads by place, one set per pool
  (a pointer in `struct gomp_thread_pool`, `#ifdef __k1om__`, set to NULL by the new `config/linux/knc/pool.h`; per
  pool and not per master thread because `gomp_target_fallback` gives a thread a second, temporary pool). A slot takes a
  thread parked on its place; if there is none, any parked thread, which calls `pthread_setaffinity_np` on itself
  for the new place before it returns to the dock. Threads parked by the team start in progress are not taken by
  it (they are still on the dock); they become available at the next start.
- **Bound on threads:** members plus parked threads never exceed the largest team the pool has had, except
  transiently by threads a start created while it also parked some; later surplus threads then exit as today.
- **Counts:** parked threads are not in `gomp_managed_threads` (as today, where they have exited), so the throttled
  spin is chosen as before. The dock's threshold and every generic count are unchanged: a parked thread passes the
  dock exactly where an exiting thread did, and a recalled one arrives where a created one did.
- **Thread identity:** a team of the same size as the last one takes the unchanged path, so thread numbers stay on
  the same threads and threadprivate data persists as the specification requires. After a change of team size the
  specification leaves threadprivate data of the other threads unspecified; a recalled thread keeps the values it
  had (a created thread would have initial values).
- **Switch:** `GOMP_KNC_PARK=0` restores today's behaviour (documented in `libgomp.texi`).
- **Waiting:** a parked thread spins as long as a docked thread does (`GOMP_SPINCOUNT`, 200 ms by default on KNC,
  `OMP_WAIT_POLICY`), then sleeps on its own word; the master wakes only the threads that sleep.

## Accepted limits (lead, 2026-11-19; in `libgomp.texi`)

- A thread parked by a team start cannot be taken by that same start: it is still on the dock. A start that both
  drops threads bound to some places and needs threads on others still creates the latter, as today. It does not
  happen for spread or close teams no larger than the pool's largest team.
- A recalled thread keeps the threadprivate values it had.

## Host results (GCC 777d7e599e0 on knc 547149516e1)

- **x86 unchanged:** libgomp configured out of tree for `x86_64-pc-cygwin` with the Cygwin GCC (config path
  `posix`); `team.c`, `parallel.c` and `task.c` compiled with `-O2 -g0` from knc and from this branch give
  byte-identical objects. A Linux/futex x86 libgomp cannot be configured on this host (no x86 Linux compiler or
  sysroot); the hooks are in `team.c` only, which has no futex code. The 4 h x86 check was not run.
- **Seeded bugs** in copies of `park.h`, each caught by `park_host.c`: a start takes a thread it parked itself (20
  failures); a recall never asks for a wake (the sleeper misses it); a thread of another place is preferred (20);
  no bound on live threads (20).

## Not proven

Everything on the card. The Linux x86 build is argued from the empty macros and the Cygwin x86-64 objects.

## Card A/B (staged 2026-11-19; lead runs)

`bash .work/_shared/S15-20/ab.sh` from the main checkout: 5 `card_run` jobs, about 10 min, generated by
`python3 tools/s15_20/stage.py ab`. A is `libgomp-A.so.1`, the slot 4 build of knc 547149516e1 (byte-identical to
S15-17's B); B is `libgomp-B.so.1`, the slot 4 build of GCC b855cd9fce9 (stamp clean). Host tests on that build:
`KNC_GCC_SLOT=4 python -m unittest tests.tools.test_s15_20 tests.tools.test_s15_17`, 7 of 7. `knc_lint` passes on
the launcher, both probes and the library. The decision rule is in the header of `ab.sh` and is the prediction
list above; read the captures with `python .work/_shared/S15-20/analyze.py .work/_shared/S15-20/capture/ab-*.out`.
The parked path itself (recall, rebind, teardown) has not executed anywhere yet: it cannot run on this host.

## Card A/B result (lead run 2026-11-19 14:14-14:22 EST, every job exit 0, captures `.work/_shared/S15-20/capture/ab-*.out`, table `ab-table.txt`)

A is knc 547149516e1, B is GCC b855cd9fce9. No run hung or was killed. Medians of 3 processes (probes) or 5 (NPB).

| Rule | Measured | Verdict |
| --- | --- | --- |
| 1. check: every line ok, places equal, B's thread count equal to its largest team | Team size, affinity masks, CPUs and sums right in all 944 regions. The place of every thread number is the same in A and B in all 59 regions of every configuration. Kernel threads created: A 2,457 (240 team) and 1,315 (120); B 240 and 120; B with `GOMP_KNC_PARK=0` 2,457. **One threadprivate failure, the same in A, B and B with parking off:** see below | passes except for a fault that A has too |
| 2. grow 60 -> 240 at most 0.05 of A; rejected above 4 ms | 79.8 ms -> 0.50 ms (0.006); 120 -> 240: 78.9 -> 0.49; 30 -> 120: 56.6 -> 0.21; passive 141.9 -> 11.2 ms | pass |
| 2. shrink at most 1.5x | 245 -> 295 us (1.20); to a half 440 -> 350 | pass |
| 2. work on 60 threads beside 180 parked, at most 1.03 | 1,149 -> 1,144 us (0.996); steady 1,028 -> 1,024 | pass |
| 3. one team size, nothing over 5% slower at 240 | largest: parallel_empty 127.5 -> 132.5 us (1.039), guided 1.038, static 1.037, 10 ms gap 1.035; steady timeline 0.993 | pass |
| 4. NPB-MG mixed under 1.5 s | wall 11.55 s -> 0.960 s (NPB time 8.78 -> 0.21 s) | pass |
| 4. NPB-CG mixed under 0.80 s | wall 1.571 -> 0.618 s (NPB time 1.2 -> 0.3) | pass |
| 4. d0, s4, best single density within 3% | wall: MG 0.996, 0.983, 1.022; CG 1.009, 0.977, 0.992; every run verified | pass |

**Against the prediction.**
- Grow with spinning parked threads: 0.50 ms, at the top of the predicted 0.15-0.5 ms (160x faster than A). At
  1.9 us per recalled thread (0.34 ms above a steady region, 180 threads) the master's recall costs more than the
  3-4 lines modelled (0.6-0.8 us): the spinning thread reads the line the master is writing. A prefetch as in the
  release loop is the next candidate; not done here.
- Grow after 300 ms (asleep): 4.76 ms against 2.5-4.5 predicted (A 59.2 ms).
- Shrink: 295 us against 260-320 predicted.
- NPB-MG mixed: 0.96 s, above the predicted 0.72-0.90 and equal to the default (0.95 s); the best single density
  (s1) is 0.76 s. With thread creation gone, a per-region team size still does not beat one density on MG, as
  S13-02 concluded from its bound. NPB-CG mixed 0.618 s is 3% faster than its best single density (0.638).

**Not in the 240-thread rule, for the record:** at 60 threads (`t60`) B is 5-8% slower in parallel_empty (36.8 ->
38.7 us), parallel_for_static (1.056), static inside a region (13.5 -> 14.6 us) and barrier (1.064), and faster in
critical (0.93). S15-17 saw differences of this size at 60 threads that did not reproduce when interleaved. Not
followed up (lead, 2026-11-19).

**The threadprivate failure is not from this ticket.** In `d0` and `s4` (240 CPUs), region 25 (125 threads,
directly after region 24 of 125 threads, which follows one of 119) reports 5 threads without their threadprivate
value, in A, in B and in B with parking off, 2 of 2 runs each. The cause is visible in the same lines: the places by
thread number differ between regions 24 and 25 (sig b752316542fe21c6 against 3a01b929d484b987) in every build, so
knc's `gomp_team_start` binds a 125-thread spread team differently when it follows a 119-thread team than when it
follows itself, and the second region moves 5 threads. The other 11 repeated sizes (20 to 240, among them 183, 158,
67) keep their places. The 120-CPU run has no such pair and passes. Where in the place arithmetic the two paths
differ is not found. The lead confirmed it as a knc baseline defect (2026-11-19); it is ticket S15-60.

**After the run:** knc moved to a3d8933b7e1 (S15-19, no libgomp change). The GCC branch was rebased onto it
(4cbe326c3da), slot 4 rebuilt (stamp clean); its `libgomp.so.1` is byte-identical to the measured `libgomp-B.so.1`,
and the host tests pass 7 of 7 on it.

## S15-60: cause of the threadprivate failure, and an upstream report draft

**Cause (generic `libgomp/team.c`, so upstream too).** In `gomp_team_start`, non-nested, with places, a team larger
than the pool (`nthreads > old_threads_used`) whose first old thread is on the wrong place builds `affinity_thr` and
sets `n = nthreads`. When every old thread has been given a thread number, the release loop reaches
`affinity_count == 0` at `i == old_threads_used` and breaks, after the `switch (bind)` at the top of that iteration
has already stepped `p`/`k` for thread number `i`. The check after the loop then frees `affinity_thr` (the
`i == old_threads_used` branch) and the launch loop continues at the same `i`, stepping `p`/`k` once more. Thread
numbers `old_threads_used` to `nthreads - 1` get the places one step further on than the arithmetic gives them. The
next team of the same size starts from a full pool, keeps the threads whose place is right and rematches the others,
so those thread numbers go to other threads and lose their threadprivate values. 119 -> 125 on 60 places: threads
119-124 at places 0,0,1,1,2,2 instead of 59,0,1,2,3,4; 5 threads move in the next 125-thread team.

**Fix (GCC 221f0c3820d).** `team.c` gets a hook `gomp_team_start_affinity_resume ()`, default `true` (every other
target unchanged); KNC defines it `false`, so this case takes the existing branch that computes the places again
from thread number 1 and skips the slots already filled. Host test `tests/tools/test_s15_60.py` (the lane's real
`gomp_team_start` in a harness): red 5 moved, green 0. Card recheck pending (lead).

**Upstream report draft (not sent; sending is the owner's decision).**

> Title: libgomp: thread places shifted by one step after a team grows with OMP_PROC_BIND, losing threadprivate data
>
> In gomp_team_start (libgomp/team.c), for a non-nested team that is larger than the thread pool, when the old
> threads are rematched through affinity_thr and all of them get a thread number, the release loop breaks on
> affinity_count == 0 at i == old_threads_used after the bind switch has already advanced p/k for thread i. The
> check after the loop takes the "i == old_threads_used" shortcut, drops affinity_thr and the launch loop advances
> p/k again for the same i. The new threads are therefore bound one step further on than intended. The next team
> of the same size recomputes the correct places and hands those thread numbers to different threads, so
> threadprivate variables do not persist between two consecutive parallel regions with the same number of threads
> (the threadprivate persistence conditions of the OpenMP specification), with dyn-var false.
>
> Reproducer: gomp_team_start compiled in a host harness that stubs the rest of libgomp and records each thread's
> place and identity (spread, master on the first place). 4 places, teams of 7, 8, 8: thread 7 is on place 0 in
> the first 8-thread team and on place 3 in the second, and is a different thread (our GCC 16.2-based team.c,
> placement code as upstream; 2026-11-19). 60 places, 119, 125, 125: threads 119-124 shift, 5 threads change. The user-level form would be
> OMP_PLACES="{0},{1},{2},{3}" OMP_PROC_BIND=spread with regions of num_threads 7, 8, 8 checking a threadprivate
> variable; that form has not been run.
>
> Possible fix: do not take the shortcut when the loop broke after advancing the place for thread i (for example,
> test affinity_count == 0 before the bind switch, or fall through to the recompute-from-1 branch, as our KNC
> configuration does).

**S15-60 card recheck (lead run 2026-11-19, capture `.work/_shared/S15-60/capture/check.out`).** S15-20's check job
(`park_probe check`, d0, t120, s4, d0+p0, 2 repeats) with `libgomp-F.so.1` (slot 3 build of 221f0c3820d): 8 of 8
`case=check ok=1`, 472 region lines, none with tp_bad above 0. Regions 24 and 25 have the same sig in every
configuration and repeat; at 240 CPUs it is 3a01b929d484b987, the sig region 25 had in S15-20, so the first 125-thread
team now gets the places the second one always had. x86 not run (lead, at approval).
