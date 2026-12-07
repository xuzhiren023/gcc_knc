# S16-286: the "sampler hang" was a harness overrun, not a kernel wait

**Verdict.** `profile-sigprof.so` never hung a program on the card. In S16-280, job A gave B3 and C4 a repeat
count three to four times larger than their cap allowed. When the cap hit, `card_run` killed each staged target,
but the driver loop survived and kept starting new targets. That is what looked like "survived SIGKILL", and it is
why later jobs were refused. The S16-247 `perf_event_open` state-D incident is a separate problem and is still
open.

## Evidence

| Evidence | Source |
|---|---|
| Five seconds after each cap, the refused job saw **new** pids for `sh` and the target (B3 107523/107526 then 107706/107709; C4 25539/25543 then 26213/26217). Only `claude-program` (the driver) kept its pid, with ppid 1 | `.work/_shared/S16-280/prof/{A-hung-b3,B-refused,A,B}.out` |
| `owned_pid` owns a process only if its exe or cwd is under the run dir. `run-prof.sh` worked in `mktemp -d` (/tmp/tmp.*) and its exe is /bin/sh, so `stop_owned` killed only the current `.mic`, then returned 93 when the driver started the next one | `tools/card_run_remote.sh` (before this ticket) |
| B3 takes 13.64 s for one invocation, so 278 runs = 3792 s against a 1200 s cap. C4 takes 14.78 s, so 221 runs = 3266 s against the 739 s left after C1-C3. C2 confirms the arithmetic: 14 x 17.7 s = 248 s, measured 248.28 s | `S16-280/b3-split.out`, devcorpus report S16-215 column |
| **R1** (reproduction, profile-only; boot b5e1dacd; exit 0, no foreign processes; same `--benchmark --threads 1` as job A): B3 rc=0 in **14.12 s**, 4091 samples, `PROFILE_SAMPLER_COMPLETE`, state R with wchan 0 throughout. C4 rc=0 in **16.30 s**, 3667 samples, complete. No task was ever in state D | `.work/_shared/S16-286/repro/R1.out` |
| **Proof round 1** (fix 0eb99149): P1, S16-280's escape (a driver looping in `mktemp -d`), ended "stuck". The launch shell and the driver survived, and cleanup removed the run dir while they were alive. Cause: card_run runs `start_job` and `stop_owned` from one persistent control shell, so the launch and the watchdog are children of the stopping shell, and the first fix excluded that shell's whole subtree. `progress` also counted only exe/cwd-owned processes | `.work/_shared/S16-286/proof/P1.out`, `P2.out`, `P3.out` |
| **Proof round 2** (fix 483e0315, boot b5e1dacd): **D1**: a dry `owned_tree` scan takes 1.73-1.79 s with 1,035 PIDs, a progress sample 1.83 s, and the tree is the control shell, watchdog, launch and sleep. **P1**: "still progressing", then "stopped: cap", `result_class` timeout, `foreign_processes` [], `reaped` []. **P1b**: also stopped at the cap, `foreign_processes` []. **P2**: `foreign_processes` [], LEFTOVER=0 | `.work/_shared/S16-286/proof/D1.out`, `P1-r2.out`, `P1b.out`, `P2-r2.out` |

Kernel wait observed: **none.** Every sample showed the targets in state R. C4's main thread sat in
`futex_wait_queue_me` while its TBB workers started.

## C4's CPU account in R1 (user 20.69 s, system 54.01 s, wall 15.96 s)

This is TBB, not the sampler. Under `--benchmark` the job's affinity holds all 240 CPUs, so TBB starts 239
workers (`Threads: 240` in R1). The group's system time reached 40.25 s within about 7 s of the start and stayed
there while one thread worked (utime rising about 1 s per second). The remaining 14 s of system time came at
teardown. Thread start and teardown cost wall time too: 16.30 s against the 14.78 s gate, which ran the serial arm
with one core's CPUs. Multithreaded profiles therefore show fewer samples per CPU-second (49 here), because the
process-wide timer samples one thread at a time. Read C4's shares as main-thread work only.

## Sampling rate

At a nominal 10 ms, `ITIMER_PROF` delivers about **290-300 samples per CPU-second** on this kernel, not 100: B3
4091 / 13.73 s = 298, B2 (S16-149) 2562 / 8.59 s = 298, C1 (job A) 217 / 0.76 s = 285. An effective period of
about 3.4 ms matches one signal per scheduler tick of a roughly 300 Hz tick. The probable cause is the 2.6.38 path
that checks the itimer against tick-charged cputime (one jiffy per tick), while `getrusage` and `/proc` report
runtime scaled to `sum_exec_runtime`. That is not proven: the card has no `/proc/config.gz`, so `CONFIG_HZ` is
unread. The measured overhead stays small (B3 +3.5%; S16-149 0-5%).

No sampler change is needed. Every consumer takes shares from sample counts and seconds from `PROFILE_ACCOUNT`
(prof.py, `s11_15_attribution`, `s15_83`). None computes samples x `interval_us`. The capacity comment in
`profile-sigprof.c` now states the real rate.

## Fixes

1. `tools/card_run_remote.sh` `stop_owned`: kills the whole descendant tree of owned processes. The tree is found
   by PPid before any signal and kept across the TERM and KILL passes by start time. Only the stopping shell
   itself and the processes running the scan are excluded, never the stopping shell's other children (the launch
   and the watchdog). The final check retries for 3 s before returning 93. `progress` sums CPU ticks over the
   same tree, including reaped children. Tests use real processes in `test_card_recovery.RemoteReview`:
   `test_stop_owned_kills_launched_driver_working_outside_run_dir`, `test_stop_owned_from_the_launching_control_shell`
   and `test_progress_counts_driver_working_outside_run_dir`. Each is red on the helper before it.
2. `tools/corpus/profile-run.sh` replaces `run-prof.sh`. Its arguments are `CAP ID SINGLE_SECONDS ...`, and it
   sets n = max(1, floor(budget / single)), with a default budget of 30 s. It prints the plan and refuses
   (exit 2) a plan whose predicted time (sum of n x single x 1.15) is over the cap. All work stays under the
   run dir. Test:
   `tests/tools/test_profile_run.py`.

The sampler can be used again once fix 1 is merged. Size every profile job with `profile-run.sh`.
