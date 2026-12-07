# Shared-card runner (S2-11)

`python tools/card_run PROGRAM [ARG ...]` runs a host-built executable on the
card. The owner rules on ticket S2-11 dated 2026-11-03 supersede S0-04's
foreign-process refusal and the old external workload lock.
Card jobs are lead-only; Codex sandbox accounts are refused before admission, so leave built binaries for the lead.

## Local status dashboard

Run `python tools/knc_dashboard.py serve` and open `http://127.0.0.1:8765/`
(`--port PORT` selects another port). `snapshot` prints the same JSON as
`/api/status`. Collections are cached for 300 seconds; **Refresh now** can
collect once per 30 seconds. This reads the shared ledger, host MicSmc and
Windows CPU/process data without contacting the card. Unknown estimates stay
unknown. Twin completion medians include refresh sampling delay and only cover
runs observed by this dashboard; its only saved data is
`.work/_state/dashboard-twin-history.json`. The lead checks live card readings.

## Configuration

The default configuration is the main checkout's gitignored
`config/card.local.json`, including from `<main>/.work/<ticket>`. It is never
copied into a worktree. Required settings are `host`, `identity`, `knownHosts`
and `ledger`; `memoryMB` defaults to none (S9-23), `timeout` to 60 seconds and
`transportTimeout` to 10 seconds. `maxStageMiB` defaults to 64 and must be a
positive integer. It caps the total bytes staged: program, extra files, static
helper and watchdog script. Validation and size refusal happen before connection
or admission, since the card's filesystem uses RAM. `pinHelper` defaults to the main checkout's
`.work/_shared/claude-pin.mic` (a donor-built static executable), and `unpackHelper`
to `.work/_shared/claude-unpack.mic`. Limits must be finite and positive; memory
must be an integer from 1 through 16384 MB (`CARD_MEMORY_MIB`, the 7120P's memory).

Budgets (S9-14, owner 2026-11-10). In our exclusive turns (no other project's job
running in the ledger) the memory budget is `MemFree` less 1536 MiB
(`MEMORY_MARGIN_MIB`) and jobs may use any of cores 0-59. While another project's
job runs, the 10240 MiB budget (`MEMORY_BUDGET_MIB`) applies and its ledger cores
(0-39) stay taken. `--profile 3100|5100|7100|full` runs a job as that card would:
cores 0-55, 0-58 or 0-59 and a sampled resident-plus-swap tree limit of
5632 MiB (3100) or 7680 MiB (5100); 7100 and full have no profile memory cap.
Profiles never set `RLIMIT_AS`. S9-23 (owner 2026-11-10): an exclusive job with no declared `memoryMB` and no
3100/5100 profile gets no `RLIMIT_AS` (`claude-pin` memory 0; receipt and ledger `memoryLimitMiB`
null); the MemFree admission check still runs, and shared mode keeps the 10240 MiB cap. `--benchmark --profile` keeps the whole card (ledger cores 0-59)
but pins to the profile's cores. The receipt and ledger rows carry `profile`. A
profile does not model the clock or memory bandwidth per core (see `--help`).
The 7100 profile needs the S9-14 `claude-pin.mic`, which accepts up to 16384 MiB.

SSH uses the configured identity, strict known-host checking, batch mode,
`IdentitiesOnly=yes`, `HostKeyAlgorithms=ssh-ed25519`, no user SSH config,
a five-second connection timeout and keep-alives (`ServerAliveInterval=5`, `ServerAliveCountMax=3`). Workloads and uploads are never replayed.
After loss of the control session, the runner reconnects once to check the boot
ID and perform guarded cleanup only.
This also applies if the connection is lost during signalling or cleanup after
the final snapshot succeeded. The one recovery attempt repeats only boot
verification and guarded cleanup; a second connection failure stops recovery.
No reboot, MPSS, module, sysctl, huge-page or `/etc` changes are made.

Options before PROGRAM are `--config`, `--lock`, `--timeout`,
`--transport-timeout`, repeatable `--file PATH`, repeatable `--sidecar-file PATH` (only with `--sidecar`), `--file-list LIST`, and `--receipt` (the existing spelling for the single
runtime result). `--external-lock` and `--baseline-name` remain parseable for
compatibility. External lock settings are ignored; baseline names only filter
which foreign processes are reported, never whether work may run.

Each `--file PATH` stages a regular host file beside `claude-program` under its
base name, using the same guarded raw SSH stdin stream. Source paths may include
directories; destination names must be plain names without `/`, `\\`, NUL, `.`
or `..`. Duplicate base names and runner names (`claude-program`, `claude-pin`,
`claude-watchdog.sh`, `claude-pinned`, `stdout`, `stderr`, `status`) are refused
before admission. Executable host files receive mode 700; other files receive
mode 600. Cleanup removes all extra files with the run directory. For example:
`python tools/card_run --file batch/test1.mic --file batch/input driver.mic`.
The driver's children inherit both core pinning and the job's per-process
address-space limit through `claude-pin`, so these settings apply to every
program the driver starts. The limit is not aggregate memory for the batch.
Host files the lead must read are never 0700: prepare card programs as 0755 and data files as 0644.

### One upload per job (S4-12)

`--file-list LIST` names one repo-relative path per line (CRLF and blank lines
ignored), added after any `--file`. With it, the job opens two upload
connections whatever the file count: the static `claude-unpack` helper
(`tools/claude-unpack.c`), then one stream holding `claude-program`, `claude-pin`,
`claude-watchdog.sh` and every listed file. There is no per-file chmod. The
stream is `claude-pack 1\n`, then per file `<600|700> <size> <name>\n` and the
bytes, then `end <count>\n`. The helper runs in the guarded job directory with
the exact stream length as its argument. It refuses the `staging_name` cases,
`claude-unpack`, `claude-pinned`, `stdout`, `stderr` and `status`; creates with
`O_EXCL|O_NOFOLLOW`, so duplicates and planted links fail; requires 700 for ELF
data and 600 otherwise; and on a short, long or malformed stream removes every
file it created and exits nonzero. Host checks (names, duplicates, size with
both helpers counted against `maxStageMiB`) still run before admission. A relative
`--file` or list entry under `.work/_shared/` that does not exist from where card_run runs (the
working directory, or the checkout holding card_run) is taken from the main checkout, so a ticket
worktree's card_run can stage shared files (S15-81); any other missing path still fails.

### Parallel torture batches (S2-18)

`claude-torture [-j N] [--limit-mb M] LIST` runs at most N programs at once;
N defaults to 1. Each program has its own two-second deadline and process
group. PASS/FAIL/TIMEOUT lines and saved diagnostics stay in list order even
when programs finish out of order. Each child's output is buffered separately
until its result can be emitted. Crashes and nonzero exits report FAIL.

Pass `--threads N` before PROGRAM for jobs whose layout is not fixed (default 1).
Admission claims ceil(N/4) free physical cores, from 59 downward, with all four
logical CPUs per core. `--cores 3,17` selects an explicit layout instead; core 60
is never used. Set the job configuration's `memoryMB` to at least N times M,
where M is the per-program address-space limit in MiB. For example, N=80 and
M=96 require `memoryMB: 7680`; stage the list and all its executables as usual,
then pass `-j 80 --limit-mb 96 LIST` after the driver executable in the
`tools/card_run` command. The admission budget (S9-14) and free-memory
reserve still apply. Driver overhead and staged files also need free card RAM.

The driver reads the job budget from the inherited `RLIMIT_AS` set by
`claude-pin`, checks N times M against it before starting any program, and
sets each child's own `RLIMIT_AS` to M. No CPU affinity is changed. Without
`--limit-mb`, parallel runs divide the inherited budget equally among N
children; serial runs retain their existing inherited limits. Thus
`-j 80 LIST` with `memoryMB: 6400` also gives each program 80 MiB.
An unlimited inherited budget refuses parallel execution because it
cannot establish the declared reservation. Job timeout cleanup still applies
to all children; driver TERM/HUP/INT also kills and reaps active test groups.
Native validation belongs to the lead: rerun S2-08's 256-program batch at N=30
after S2-17, with later batches using the full execute suite.

### Packed serial timing jobs (S15-81, S16-63)

Serial A/B jobs may share one exclusive timed job, one job per core. The owner allowed
compute-bound packs on 2026-11-20 and extended the rule to serial memory-touching jobs on
2026-11-28, with footprint and bandwidth budgets based on the 3100 profile.

`card_run --benchmark --pack N [--file-list LIST] MANIFEST` admits and records one ordinary
exclusive `--benchmark` job (cores 0-59, `timingValid: true`), so sharing with knc-boinc and
PhiWeather does not change. MANIFEST (LF only, one line per job) is `NAME|CLASS|PROGRAM ARGS|LINKS`:
PROGRAM and LINKS name staged files, and each `STAGED:LINK` becomes a symlink in the job's own
directory. A manifest may contain only one CLASS, either `compute` or `memory`. Mixed or unknown
classes, malformed lines and repeated names refuse the run before any connection. Mark a job
`compute` only when its working set fits the core's L2, as fannkuch, clox and nbody do. N is 1–30
for `compute` and 1–20 for `memory`. A manifest holds at most 120 jobs. `--pack` refuses `--profile`
and `--threads`.

For a `memory` pack, the default cap per slot is `min(4096, 5632 // N)` MiB, where `//` rounds down.
For example, `--pack 3` gives each slot 1877 MiB. `--pack-memory-mib MIB` can lower the cap.
Admission reserves N times the cap and requires the total to fit both the 5632 MiB footprint limit
and the exclusive `MemFree` less 1536 MiB budget. The footprint limit uses the runner's 3100
profile capacity setting. [Machine parameters](research/knc-machine.yaml)

For bandwidth admission, budget about 6 GB/s per active worker. S15-54 reported about 5.96 GB/s
Copy and 4.45 GB/s Triad in its single-worker STREAM run on the production project card
(`.work/_shared/S15-54/STREAM/card.txt`). The owner's 3100 planning estimate is about 125 GB/s.
It uses 56 cores × 4.2 GB/s per core × (186 / 348), with the reported production 7120P read rate
of about 186 GB/s from S11-06 and the owner's 348 GB/s nominal
reference. Admission budgets 20 workers at those estimates. Each worker counts separately, and
the pack runner supports one worker per job. [S11-06 bandwidth results](research/knc-memory-bandwidth.md)

`claude-pin` sets the soft and hard `RLIMIT_AS` on each slot, including filler. The limit applies
per process and is inherited by descendants. Use serial jobs that wait for their worker and keep
the total live memory of the driver and its descendants within the slot budget. Memory packs
require a `claude-pin` helper built from the S16-63 source or later for peak reporting.

Packed timings are for screening only. Compare runs with the same slot count and workload mix,
then rerun flagged results exclusively. Never use packed timings to support claims about
effects under 3.5%, including regression thresholds of 2% or less. Use exclusive timings for
release acceptance, cost-model calibration, and whole-card scaling.
The 3.5% figure comes from only two exclusive runs and is provisional: every later exclusive repeat of the same
binaries updates the repeatability estimate, and a wider spread tightens what packed screening may support.

Before using a new memory-pack width for screening, compare the same breadth workload and binaries
under exclusive and packed conditions. Use repeated exclusive runs of those binaries to establish
the observed run-to-run change in the on/off ratio. The relative gap between the packed and
exclusive ratios must be within that observed change. Every packed child must exit zero and
report peak memory below its cap.

S16-74 passed this check at width 3 with the default 1877 MiB cap per slot. The six-pair ludcmp
on/off ratio (on median divided by off median) was 0.969598 exclusive and 0.995727 packed,
a 2.69% relative gap. The earlier S16-63 exclusive ratio of 1.005079 on the same binaries gives
a 3.53% exclusive-to-exclusive change. The 2.69% gap exceeded the original 1% threshold.
Individual pair ratios ranged from 0.945625 to 1.025254 exclusive (7.96 percentage points)
and from 0.944599 to 1.031192 packed (8.66 percentage points). The ludcmp, LU, and Cholesky
children all exited zero and each reported 62,932 KiB peak RSS (3.3% of its cap).

`tools/card_pack.sh` is staged as the program. It runs K = min(N, jobs) slots, slot i on physical
core i*60/K (the OS core and logical CPU 0 are never used), one thread per core pinned with
`claude-pin`. Job j runs in wave j/K on slot j%K. Each measured run has K-1 busy neighbours, as in
S15-79: a slot whose job has finished reruns it (filler, output discarded) until every measured
job of its wave has finished, and in the last wave of a batch the idle slots run filler copies
of job (s*K+i) mod J from the start, so the tail of a batch is measured under the same load.

Each packed job gets its own ledger `start` and `finish` rows (`jobId`, `parentJobId`, `packName`,
`cores: [core]`, `logicalCpus: [cpu]`, `timingValid: true`; the finish adds its exit code and the
card's `cardStart`/`cardEnd` epoch seconds), and its own output and receipt in `pack/NAME.txt` and
`pack/NAME.json` beside `--receipt` (not in the shared receipt retention). The parent receipt lists
them under `packed`. Every child finish row is appended, each on its own, before any output is
written and before the parent's finish, also after a timeout, an interrupt or a failed output
write, so no timed row of ours stays open. A job the driver never reported finishes as an
infrastructure failure. Packed rows are not overlaps. For memory packs, `packClass` in the ledger
and `pack_class` in the child receipt are `packed_memory`. The child records its cap in
`memoryLimitMiB` or `memory_limit_mib`, respectively. The measured command's largest per-process
peak RSS (KiB, including waited-for descendants) appears as `peakMemoryKiB` in the ledger finish
and `peak_memory_kib` in the receipt.

Compute pack evidence (S15-79, `docs/research/s15-79-packing.md`; 7120P, ECC off, base clock): fannkuch,
clox-fib and nbody kept their alone B/A within 0.03% (median over slots) at K = 8, 16 and 30, worst
single slot 0.31%, absolute time 0.998-1.002 of alone; 30 A/B jobs took 271 s instead of about
2,800 s. STREAM, NPB-MG, PB-ludcmp and SQLite failed the rule at every K (STREAM 13% slower at
K=30). A packed result within 0.5% of B/A 1.00, or a decision that hangs on it, is rerun alone.
Acceptance (S15-81, 2026-11-21 00:21-00:33 EST, `tools/s15_81/accept.py`): `--pack 1` alone, `--pack 30`
with fannkuch, clox-fib and nbody 10 times each, then alone again. Median packed B/A moved by 0.01%,
0.01% and 0.05% (limit 0.20%), worst single slot 0.29% (clox-fib), all 36 jobs exit 0, with 72 child
ledger rows over the three runs (60 in the packed run); 30 packed A/B jobs took 3.6 card minutes, 3 alone took 3.8.

## Sidecars

`--sidecar PACKFILE` uses the pack manifest format. Its entries' input files go in `--sidecar-file` (staged only while the sidecar runs, dropped with it; the same path as a main `--file` stages once, a different file of the same name drops the sidecar; `--sidecar-file` without `--sidecar` is refused). `--file` and `--file-list` belong to the main job and are never dropped with the sidecar, so a hand run that stages entry inputs with `--file` keeps them staged on the main job.
Declare `--cores` or `--threads` for the main program. One job holds the card lock; its ledger row claims only the
main job's cores and the spare cores its sidecars use (and their CPUs), not the whole card. Sidecars
use one logical CPU per spare physical core, in waves without filler. There are at most 20 jobs and
5632 MiB of sidecar caps. Each cap defaults to 256 MiB (`--sidecar-memory-mib`). The main job uses
its usual memory limit, and the runner admits sidecars only when their caps fit beside it in the
live memory budget. Each slot has its own directory and watchdog (`--sidecar-timeout`, default 30
seconds). The parent receipt has each sidecar's exit code and up to 4 KiB of stdout. The cap is
`ulimit -f` (512-byte BusyBox blocks) on every file the sidecar writes, and SIGXFSZ kills the program past it. On main failure
the runner stops the sidecars and gathers completed reports. The receipt and finish row mark
`overlapping: sidecar`. `--benchmark` with `--sidecar` is refused.

The receipt records `sidecar_launch_seconds` (the start RPC) and `sidecar_collect_seconds` (wait plus read after main ended), for checking the 5 s per-wave slack on the first card run.

`tools/card_sidecar_attach.py QUEUE LINE` (S16-227) is the lead queue's hook: it prints LINE, with `--sidecar` and the entries' input files added from `QUEUE`, never anything else. Any problem prints LINE unchanged. Entries are `NAME|CLASS|PROGRAM ARGS|LINKS` appended with `--append` (inputs in `QUEUE.files/`, passed as `--sidecar-file`: staged only with the sidecar, so a main `--file` of the same name is never dropped); claims live in `QUEUE.claims/` and the next call settles them from `<pack>.result.json`: not run means requeue once, then `QUEUE.rejects`. Run it with the Windows Python, one queue runner at a time.

The main watchdog is a dead-man switch for host loss: it sleeps the main limit plus the sidecar wait and
the transport timeout, then cleans up the whole run dir.

Known limits:
- On a main timeout or an infrastructure stop, the final snapshot can still list our own sidecars under `foreign_processes`; only the normal path collects them first.
- The single reconnect after an SSH loss can outlast the main watchdog budget; it is a fault path and cleanup still runs.
- A sidecar that chdirs out of `sidecars/` counts as main for progress and for `stop_owned main`; isolation is by cwd only.
- After an SSH loss, sidecar reports are read before the reconnect, so a short outage loses them.
- `overlapping: sidecar` can be missing when `start_sidecar` errors after the remote launch.

## Enforcement

- Read the configured shared JSONL ledger before connecting and again at
  admission. Append complete JSON objects with one append syscall each; never
  rewrite or truncate the ledger. Malformed or missing ledgers fail closed.
  A start record precedes staging and includes `agent: "claude"`, job ID,
  physical cores, logical CPUs, memory MB, start and expected end. Every admitted
  job appends a finish record after cleanup, also on staging/program failure,
  timeout or card fault. The shared schema uses `event: start/finish`, `jobId`,
  `cores`, `logicalCpus`, `memoryLimitMiB`, `startTime`, `expectedEnd`,
  `endTime`, `outcome` and `timingValid: false`; finish carries the same job
  metadata. Other-agent `gpt61` lines use the same schema. Legacy runner
  `job_id`/`end` lines are readable without rewriting history. Ledger write
  errors are infrastructure failures, and an overlap scan failure does not
  suppress the finish append.
- Hold our local lock (default `<main>/.work/_state/card.lock`) and a mandatory
  `claude-admission.lock` beside the ledger through final ledger writes.
  The latter prevents callers with different `--lock` values from racing our
  admission checks. These locks serialize our invocations; other projects do
  not take them. Create atomically, refuse on existing/stale locks, and remove
  only locks this invocation created. No external/shared-card lock is taken.
- Parse the card's `/proc/cpuinfo` processor/core pairs. Claim free physical
  cores 0 through 59 using every project's open ledger claims, waiting within
  the admission timeout if too few are free. Pass that
  mapping through the run, including admission waits and cleanup reconnects.
  Read cpuinfo once, using one `awk` pass to emit only processor/core fields
  and block separators; subsequent snapshots skip cpuinfo. Pass the
  explicit CPU list to the static `claude-pin` helper. It calls
  `sched_setaffinity(0, ...)` before executing the program; a failed syscall
  prevents execution and names the failure. No eligible CPUs refuses admission.
  Affinity is inherited by the workload's children.
  Snapshots do not claim pinning succeeded. After affinity and memory limits
  succeed, the helper creates `claude-pinned` immediately before exec and removes
  it if exec fails. A completed launch without that marker is an infrastructure
  failure, with no program exit status; the ledger finish records that outcome.
  A marked program may itself return 125, 126 or 127 without being misclassified.
- Read `MemFree` from `/proc/meminfo` before staging using one `awk` invocation
  per snapshot. Reserve the declared memory against all
  active ledger entries of ours (`project: "gcc-knc"`, or no `project` and a
  `claude-` plus 32 hex digits job ID); other projects' rows do not count.
  Ended jobs release their reservation.
  Wait while the total exceeds the budget (S9-14) or the reservation would leave less
  than 1536 MB of `MemFree`. Re-read both ledger and memory after each wait;
  the configured timeout bounds admission waiting. Expiration refuses without
  staging the executable. Expected-end estimates never expire reservations.
- Sharing with timed jobs (S5-04, S5-19). `--benchmark` requires an empty ledger,
  claims cores 0-59 and records `timingValid: true`. While waiting it appends a
  timed `queued` row with `queuedTime`; start or superseded closes that queue.
  It also refuses when a card process snapshot finds a non-baseline workload,
  checking again after staging immediately before the timed program starts.
  The MPSS daemon names are built-in to the baseline and merged with configured names.
  Fresh timed queues (under three hours old) from other projects also hold back
  ordinary jobs so the ledger can drain. If the last timed finish was ours,
  another project's fresh queue makes benchmark admission refuse with "their turn"
  on timeout. Queues close on start, finish (including cancelled), or superseded;
  legacy queues without timingValid and queuedTime are ignored.
  Our start, finish and fault rows carry
  `"project": "gcc-knc"`. While any open row that is not ours has
  `"timingValid": true` (the PhiWeather tuning session's timed runs), card_run
  refuses before connecting, staging or writing a row (and again on each admission pass), naming the job and its
  `expectedEnd`; it never retries, so the caller waits and tries again.
  Staging steps other than uploads must finish within `--stage-timeout` (default 120 s). Each SSH upload has
  its own limit from its size (S15-82): 0.5 MiB/s, half the slowest upload in the S15-57 receipts (1.16 MiB/s),
  and never less than 60 s, so a 64 MiB pack gets 128 s. A slower step is stopped, cleaned up and finished as
  an infrastructure failure. The S3-10 torture row stages its 1,680 files through `--file-list`, in one pack.
- Deadlines check progress first (S15-82, owner 2026-11-21). When an upload, the program or a finalization
  step (`stop_owned`, `cleanup`) reaches its limit, card_run takes two progress samples a probe window apart
  (15 s, or half the limit if that is shorter). Uploads and the program use the card-side `progress` helper:
  CPU ticks (`/proc/<pid>/stat` utime+stime) of our processes, leaving out the profile memory monitor, and
  the bytes of every file in our directory. Finalization uses its own heartbeat: `stop_owned` prints a line
  every 32 PIDs it scans. If the sample changed, the step gets a quarter of its limit more (at least the
  window), again at each new deadline, up to twice the original limit. If it did not change and the step
  has not ended meanwhile (polled once), it is stopped as before with reason `stuck`; at twice the limit
  with reason `cap`. Upload bytes go through a writer thread, so a hung link cannot hold off the deadline. The reason is in the error
  (`SSH upload deadline (stuck)`, `card program deadline exceeded (cap)`, `operation deadline (stuck)`).
  Each extension and stop is printed to stderr and kept in the receipt's `deadlines` list, with one
  `upload` row per SSH upload giving its bytes, seconds, `mib_per_second` and limit. Our ledger rows
  stay open during grace, since the job is still running; every row is still finished on all paths,
  also after a host interrupt during finalization.
- The owner-reported card has no taskset, and its cgroup memory controller is
  disabled with no mounted controllers. Enabling it needs a forbidden kernel/boot
  change (S11-29 lead answer). Profiles therefore use one persistent BusyBox awk
  reader pinned to OS CPU 0 with `claude-pin` (its marker is isolated from the
  program's marker). Shell globbing lists PIDs without spawning `ls`; only PIDs
  at or above the job root need `/proc/*/stat` reads for ancestry. A new PID below
  the root that was absent at the initial sample signals wraparound and enables
  full scanning for the remainder of the job. Sum `VmRSS` and `VmSwap` from
  each live member's status. Retain observed descendants across reparenting,
  identify PIDs by start time, skip vanished/short records, and kill the tree
  when its usage exceeds the profile cap. The initial sample precedes program
  execution. Each subsequent sample sleeps 0.1 seconds; scan time adds to that
  interval. Spikes or entire short-lived descendants between samples can pass.
  Shared resident pages count once per process mapping, as reported by VmRSS.
  Receipt fields `profile_memory_limit_mib`, `peak_resident_kib`, and
  `peak_memory_kib` record the cap and sampled tree peaks (KiB). An excess is
  `resource`, with peak and limit in the reason. `monitor_cpu_ticks` measures
  reader user/system CPU plus reaped listing-shell/sleep children from its own
  proc stat; divide by the card's CLK_TCK and receipt wall time (`card_minutes * 60`)
  to measure overhead. The lead's 2026-11-14 round at cbe9a3d6 measured
  46456 and 47497 ticks in 549 and 555 seconds: about 85% of one hardware
  thread on OS CPU 0, above the original 5% target. The lead accepted this
  cost because CPU 0 is outside the 3100/5100 jobs' affinity, so it does not
  consume their assigned CPUs. Reducing monitor cost is a follow-up.
  A report read failure on
  timeout is recorded as `memory_report_error` while preserving the timeout.
  There is no busy loop or arena/stack
  environment override. Full/7100 collect peaks without a profile cap.
  For non-profile declared limits, `claude-pin` still sets soft and hard
  `RLIMIT_AS` to the declared MiB before
  exec; failure prevents execution. Address space is stricter than resident
  memory for a single process, and includes mappings and reservations as well
  as resident pages. The limit survives fork/exec, but is per process, not an
  aggregate descendant memory controller. Ledger admission bounds the sum of
  our declared job limits to 10240 MiB; multi-process jobs must account for this
  per-process limitation. This is the backend explicitly selected by the owner.
- Stage exclusively in `/tmp/claude/claude-<random-id>/`, with executable
  `claude-program`, control shell name `claude-control`, and watchdog
  `claude-watchdog`. No ports are allocated. Short-lived system utilities
  retain their system utility names during control, transfer and cleanup. Each
  destructive operation checks the exact directory shape, its owner, physical cwd and original boot ID. The runner
  resolves `/tmp` with `cd /tmp && pwd -P` once per remote shell, since the
  card may link it to `/var/volatile/tmp`. The physical cwd must equal that
  exact resolved prefix plus `/claude/claude-<32 lowercase hex>`; a symlink
  for the job directory or a redirected `claude` parent cannot pass. Upload,
  watchdog, reconnect cleanup and stale recovery use the same guard. Each
  failed directory or boot guard prints the failed check to stderr.
  Process identity checks use the exact physical job path so a live process
  under symlinked `/tmp` prevents stale recovery and remains identifiable for
  guarded cleanup. Each snapshot also emits that physical path in a `RUNDIR`
  record, including before staging. The host excludes executable/cwd paths
  inside either the logical or physical job directory from foreign-process
  reports; matching includes a path boundary, so sibling directories stay
  foreign. Ownership
  uses the exact executable/cwd path, never a broad process name. At stop
  (`stop_owned`), every descendant of an owned process is ours too, found by
  PPid before any signal and kept across the TERM and KILL passes by start
  time, so a driver that execs outside our directory and changes cwd (S16-286:
  S16-280's `run-prof.sh` in its own `mktemp -d` folder) is killed with its
  children instead of starting the next target.
- Report other users' processes in `foreign_processes`; leave them alone.
  Snapshots exclude the control shell's PID and its direct children by PPid,
  including before staging changes its cwd; foreign names do not grant exclusion.
  One shell pass reads process identities and skips kernel threads by PID/PPid.
  One numeric `ls` reads all user-process executable/cwd links and one `awk`
  joins them to identities. No snapshot forks `readlink` or a subshell per PID;
  the fake `/proc` test counts utility commands and shell read/printf calls
  with 300 kernel threads and 240 CPU blocks of 25 lines each.
  Cleanup and stale recovery also skip PID 2 and PPid 2 using shell reads
  before inspecting executable/cwd links. Kernel-thread links can exist as
  dangling symlinks, so their presence alone cannot identify a user process.
  Command-count tests cover all cleanup passes and stale recovery with 300
  such threads.
  Signals target only processes in our exact directory, rechecking identity after the boot guard, never by broad name/group.
  Guarded TERM/KILL cleanup removes our exact staging directory. Stdout/stderr are copied back in bounded chunks before normal
  cleanup. A separate HUP-ignoring watchdog applies the same guards after twice the
  program timeout (the S15-82 grace cap) plus `max(5 seconds, 2 * transportTimeout)`.
  After removing our job directory, `rmdir /tmp/claude` removes the RAM-backed
  parent only when empty, preserving any sibling job directories.
  Before admission is recorded or files are staged, stale recovery considers
  only `/tmp/claude/claude-<32 lowercase hex>` directories. The exact path,
  non-symlink, owner, physical cwd and original boot guards apply. Any live
  process with its executable or cwd in a candidate keeps it; stale recovery
  never signals processes. Foreign names and symlinks are left untouched.
- Recheck boot ID before execution, after execution and before any signal or
  removal. A changed boot or a failed connection on the one reconnect is an
  infrastructure failure: append `card-fault`, then finish. An ordinary remote
  command failure or a recovered connection on the same boot records only
  `infrastructure-failure` in the finish line. Do not signal/remove on an
  unknown or changed boot. A deadline during signalling or cleanup after a
  successful reconnect is infrastructure, without a `card-fault` line.
  A reconnected shell checks the original boot before
  entering the exact existing job directory to clean it; it never restages or
  executes the job. Report confirmed faults on the ticket so the lead can
  escalate. The watchdog also refuses destructive operations on another boot.

Required utility checks run before creating a remote staging directory. They
name every missing tool rather than returning an unexplained status 94. The
list is `readlink ls id cat dd chmod sleep mkdir rm rmdir awk` plus shell
builtins. The lead's probe reported `stat` and `base64` missing and `od`
available. Directory ownership now uses `LC_ALL=C ls -ldn` and `id -u`.
Program, static helper and watchdog bytes are uploaded on separate, bounded
SSH stdin streams to guarded `cat` commands, without an encoding tool. The
lead's 12:03 run found BusyBox 1.19.4 rejects `head -c` and `od -A`. Output now
uses separate bounded SSH stdout streams running guarded
`dd if=<stdout-or-stderr> bs=65536 skip=<block-offset> count=<1-or-2>`, with the actual
filename selected from those two names. An unaligned byte offset reads at most
two blocks; the host trims the prefix and delivers at most 64 KiB per chunk.
Status is checked immediately on the existing control session, then after
delays of 0.5, 1, 2, 4 and at most 5 seconds. While the job runs, stdout and
stderr each open one bounded download connection no more often than every
10 seconds; there is no initial download. Once status reports completion,
both streams are drained without poll delays until an empty pair is read.
A quiet 60-second job therefore needs at most 14 output connections,
including the final drain; larger completed output needs additional bounded
chunks. Execution deadlines still apply throughout polling and draining.
Memory packs can run a full wave before publishing stdout. For those packs,
the runner checks both file lengths over the existing control session and
opens a download only for a stream that grew past its delivered offset. It
drains the completed files up to their final lengths.
This avoids one-byte reads on the card. Raw reads preserve
binary stdout/stderr, trailing newlines and control-marker-like bytes, and
advance a separate byte offset per stream. Every control operation is labelled (`snapshot`, `stage-create`,
`stage-chmod`, `start-job`, `read-stdout`, `read-stderr`, `read-status`,
`stop_owned`, `cleanup`, `reap-stale`, plus connection setup steps). Command
stderr is merged before the completion marker so nonzero status reports include
the step name and diagnostics. Deadlines and ended sessions also name the step
and include captured partial output. Upload failures name the file and include
stderr; download failures name the stream and include stderr. A command's nonzero exit keeps the control protocol usable; a transport
failure invalidates that session. Admission happens before remote
mkdir or upload. The second SSH streams recheck the original boot and directory
owner/cwd; partial uploads remain in our directory for guarded cleanup.

## Build and native handoff

Run builds through `tools/run.py`. With the shared toolchain's `cross/bin` and
`cygwin/bin` on PATH, use that Cygwin's `python3.12` to run the wrapper. From a
Cygwin shell in this worktree, the donor build commands inside the wrapper are:

```sh
k1om-mpss-linux-gcc -O2 -static --sysroot=../_shared/toolchain/sysroot -L<static-sysroot>/usr/lib64 tools/claude-pin.c -o ../_shared/claude-pin.mic
k1om-mpss-linux-gcc -O2 -Wall -Wextra -Werror -static --sysroot=../_shared/toolchain/sysroot -L<static-sysroot>/usr/lib64 tools/claude-unpack.c -o ../_shared/claude-unpack.mic
k1om-mpss-linux-gcc -O2 --sysroot=../_shared/toolchain/sysroot tests/tools/card_hello.c -o ../_shared/claude-hello.mic
```

The shared sysroot lacks static `libc.a`. The helper link uses the original
bootstrap sysroot's static library in place with `-L`; no toolchain or library
is copied. `<static-sysroot>` is a K1OM sysroot that has `usr/lib64/libc.a` (on the
project's first host, the PhiWeather bootstrap sysroot). Quote that entire `-L...` argument when invoking from PowerShell.

The static helper is host-built for KNC and is never executed on the host.
The main checkout can use its default helper path; `pinHelper` can name that
same shared artifact explicitly. The owner requires the interactive lead to
run every native job, using this branch's `tools/card_run` and the shared
configuration. Engineer sessions do not read the key or connect to the card.
The lead runs `python tools/card_run ../_shared/claude-hello.mic` from this
worktree and posts exit status, result path, ledger start/finish, boot IDs and
card minutes to S2-11. If the result reports a card fault, ask on the ticket;
the lead escalates. Never claim fake-transport or build success as native
execution.

## Result and fake seam

The single overwritten result defaults to `tests/out/card-result.json`; it is
runtime output, never committed. Fields include `result_class`, `exit_code`,
`program_exit_code`, both boot IDs, `card_minutes`, detail, job ID, staging path,
memory MB, selected logical CPUs, foreign processes and `overlapping_jobs`.
`reaped` lists stale job paths removed during admission; `stale_kept` lists
stale candidate paths retained because a live process uses their cwd or
executable. Both default to empty lists. Foreign names and symlinks are not
stale candidates and do not appear in either list.
Overlaps include jobs already active at admission and jobs starting during ours,
even when they also end during ours. Card minutes account only for execution;
there are no performance/timing claims. Classes are `program`, `refused`,
`timeout`, and `infrastructure`; runner exits are 125, 124, and 126 respectively.
The result class distinguishes program statuses that collide with those values.

`run` accepts program/argv, local and legacy external-lock/baseline arguments,
timeouts, result path, transport, ledger path, memory MB, optional `files`,
`max_stage_mib` (default 64) and an injectable
monotonic clock. A fake session provides `snapshot`, `stage`, `execute`,
`reap_stale`, `signal_owned`, `cleanup` and `close`. `snapshot` accepts
`include_cpuinfo` (default true); the runner requests it only for the first
snapshot, including across a cleanup reconnect. Snapshots contain boot ID,
processes, filtered cpuinfo/meminfo, and `physical_run_dir` when supplied by the
remote shell. They may report known pinning unavailability for early
refusal. SSH checks enforcement at execution through the helper marker.
`reap_stale` returns a mapping containing the `reaped` and `stale_kept` lists.
Execute receives the explicit
logical CPU list, memory MB, execution timeout and watchdog timeout.
`tests/tools/test_card_shared.py` tests the shared rules without SSH; its shell
fixture locates `sh` through PATH.

## Validation status

The original approved RED is ae87007. Owner-follow-up RED 0ec400e adds the
BusyBox replacements, helper syscall-order/failure seams and the gpt61 ledger
schema. The failing run is in
`.work/_state/logs/S2_11_owner_red-20261103-110522.log`; the legacy tests also
exposed their old fixture API and were migrated to the new shared policy.
The owner/lead's probe of 19cf929 returned 94 before staging: no native program
ran and no ledger start was written. Native acceptance of this revision belongs
to the lead under the owner's 11:02 decision. Final fake/build results are
recorded in the ticket submission.

The final fake run passed 32 of 34 tests; its two failing cases were a comment
matching the removed utility name and Cygwin CPU inspection macros requiring
a mutable mask. After those fixes the focused two-case run passed, without
repeating passing cases. Logs: `S2_11_owner_green-20261103-110731.log` and
`S2_11_owner_green_fixes-20261103-110926.log` in `.work/_state/logs/`.
The static donor helper build passed with the original bootstrap static libc:
`.work/_state/logs/S2_11_pin_build-20261103-110845.log`.

Review RED db52e6b and corrected fixture RED cc2afae cover the helper marker,
snapshot PID exclusions, removal of the constant pinning claim and empty-parent
cleanup. All five focused T0 cases passed in
`.work/_state/logs/S2_11_review_green-20261103-112036.log`. After changing the
missing-marker response to keep SSH usable for cleanup rather than report a
transport fault, the affected classification case passed in
`.work/_state/logs/S2_11_review_marker_green-20261103-112110.log`.
The updated static donor helper build passed in
`.work/_state/logs/S2_11_review_pin_build-20261103-112049.log`.
No card access was attempted; native donor hello remains with the lead.

Native-review RED e1e5cf8 covers snapshot command counts, named failures and
stderr, same-boot failure classification, one reconnect without job replay, and
guarded stale cleanup. Eight focused tests produced nine expected assertion
failures and no errors in `S2_11_native_review_red_fixture-20261103-112835.log`.
The card-related T0 suite passed all 46 cases in
`S2_11_native_review_green-20261103-113049.log` under `.work/_state/logs/`.
The lead's 11:25 run of 61a8a62 established ledger/core mapping/boot reporting
but did not execute hello; native hello acceptance still requires the lead's
rerun of this revision. No native result is inferred from these fake tests.
RED 8ef9669 additionally covers a session lost during cleanup after a successful
final snapshot (`S2_11_cleanup_reconnect_red-20261103-113215.log`, one expected
assertion failure). After extending the same recovery path to all finalization
steps, the five affected recovery/classification cases passed in
`S2_11_cleanup_reconnect_green-20261103-113229.log`; the other passing cases
were not repeated.

Eighth-round RED 6bbd99d reproduces physical-path process misclassification and
the native BusyBox output-option failures. Both cases failed as expected in
`S2_11_eighth_red-20261103-120214.log`. In
`S2_11_eighth_green-20261103-120347.log`, eight focused cases passed; the binary
case exposed slow one-byte `dd` reads and the timeout selector named the wrong
test class. Block reads with host-side byte trimming fixed the download. The
binary and corrected timeout cases then passed in
`S2_11_eighth_green_output-20261103-120439.log`; passing cases were not repeated.
All logs are under `.work/_state/logs/`. The interactive lead reruns donor hello
at the default 10-second transport timeout, checks native acceptance, and
confirms our watchdog/program are absent from foreign-process evidence.


S11-29 native acceptance (lead round, 2026-11-14 01:32-01:52 EST,
cbe9a3d6): HPCG 104 cubed OpenMP completed under 3100 at 224 threads
(exit 0, VALID, all checks PASSED, 51 optimized iterations, 549 seconds,
peak resident 942804 KiB) and 5100 at 236 threads (exit 0, VALID, all
checks PASSED, 50 iterations, 555 seconds, peak resident 933108 KiB).
The 6 GiB toucher under 3100 failed as `resource`, peak resident plus swap
5874952 KiB over the 5767168 KiB limit; the 1 GiB toucher exited zero.
Receipts are under `.work/_shared/S11-29/`; the lead log is
`.work/_state/logs/S11_29_card2-20261114-013238.log`. Host validation passed
six tests in `.work/_state/logs/S11_29_revision-20261114-011227.log`;
passing checks were not repeated. The monitor cost and lead acceptance
of its CPU 0 isolation are recorded above. No engineer card jobs ran.
