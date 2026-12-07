# S15-52 phase 1: compiler-generated prefetch helper thread, only for loops that fit

**For the owner (two questions, both open).**
1. Does a serial row measured with a helper count as serial for M5? The helper uses a second hardware context
   of the same core. The design below covers both answers; only one default in the runtime differs.
2. One development program fits (NPB-IS, one loop). Is one enough to build this? On the probe the helper is
   1.34x on that loop over today's code and 1.19x over the best in-thread prefetch; the gain on the whole IS
   run is estimated at about 7% and is not yet measured.

2026-11-19 (Eastern). No GCC change. Development units only; the held-out programs were not opened, built or
run. knc-boinc was read, not written. Probe `tools/s15_52_probe.c`, staged by `tools/s15_52_stage.py card`
(`.work/_shared/S15-52/s15-52-probe.mic`, installed gcc-knc-16.2.0 `-O2 -march=knc`, `knc_lint` clean); twin
runs by `tools/s15_52_stage.py twin`. Card results: the lead's two runs of that probe, 2026-11-19 14:35-14:38
EST (`.work/_state/s15-52-card/probe.out`, `probe-huge.out`), and S15-27 run 2 where named. A twin number is a
prediction, never a measurement.

**Short answer.** One development loop fits: the scatter pass of NPB-IS `rank`. With one worker on the core
the helper is 1.18x faster than the best in-thread prefetch (distance 16; distances 32-128 and a two-stage hint
are slower) and 1.34x faster than today's code, at any lead from 16 to 32, on small and on 2 MiB pages. So the
helper stays a helper: it is not within 10% of an in-thread form. It does not pay when the core already runs
two workers on that loop (0.97x; two plain workers beat one worker with a helper), on one-load indexed
updates (histograms), or on large indirect loads once the in-thread hint has a near and a far distance
(0.91x); those classes leave the fit rule. The probe did not reproduce NPB-IS's own rank time (78 ns per key
against the profile's 45.7), so the share of the IS run is still unmeasured; the estimate is 7% of the serial
run over today's code (4% over an in-thread hint), and phase 2 starts with a direct A/B on NPB-IS before any
compiler work. First implementation form, by the lead's decision: a fixed runtime loop driven by a descriptor;
the outlined slice only if a second shape appears.

## Census

Shares are of the serial GCC-KNC run (m4-baseline.md function and region tables) unless stated. "Gain" is the
whole-run gain of a helper over today's code.

| Unit | Region | Share | Shape | Footprint | Fit | Gain |
| --- | --- | --- | --- | --- | --- | --- |
| NPB-IS | rank count pass | about 4% (probe: 12% of the three passes, applied to the 35.22% region) | indexed read-modify-write, one-load slice: `cnt[key[i] >> s]++` | 4 KiB table, known at compile time | no: one-load slice (C2) and extent below half the L2 (C6) | none |
| NPB-IS | rank scatter pass | about 27% (probe: 78% of the three passes, applied to the 35.22% region; not measured on IS itself) | indexed store, two-load slice: `out[ptr[key[i] >> s]++] = key[i]`, 11 instructions per key | target 32 MiB with 1024 live lines (64 KiB, twice the L1), pointer table 4 KiB | fits | about 7% of the serial run (estimate; 4% over an in-thread hint); measured on the probe loop 1.34x and 1.18x |
| NPB-IS | rank per-bucket pass | about 4% (probe: 10% of the three passes) | indexed read-modify-write: `hist[out[k]]++` | table 2 MiB by extent, but each bucket touches a 2 KiB window; about 8192 trips per entry | no: one-load slice (C2); span sample far below 1 MiB (R3); trips below the minimum (R1) | none |
| NPB-IS | full_verify scatter | at most 3.25% (rank, randlc and create_seq are 96.75%) | two-load scatter `key_array[--ptr[buf[i]]] = buf[i]` | 32 MiB and 2 MiB tables, but the input is bucket-sorted, so targets are local | no: span sample (R3); below 5% | none |
| NPB-CG | sparse_ assembly | 10.55% (function); its row search 7.02% | per (row, entry): `rowstr(acol(.))` names a random row, then a search with a data-dependent exit and a shifting insert | `iv`/`v` beyond L2, about 0.17 M row visits of up to 9 lines | no: the hot loop is not counted (C1) and its body is far longer than the address slice (C5); one in-thread hint per row visit covers the same lines | none (at most 1.5%: 0.17 M visits x 9 lines x 0.29 us of 29.2 s) |
| zlib | hash insert | inside deflate_slow's 33.88% (not separable in the profile) | `head[hash(window[s..s+2])]` and `prev[]` stores | head, prev and window 64 KiB each: L2-resident | no: one-load slice, footprint inside the L2, and the body (match search) dwarfs the slice | none |
| MilkyWay | tree build | serial part 2.73 ms of a 60.3 ms step (knc-boinc S13-17, derived); insertion is already parallel | descent through cells: pointer chase | node pool | no: pointer chase (S15-27: helper equals next-node prefetch) | none |
| knc-boinc | histogram loops | hist_outliers 73.5 ms per likelihood call (their S13-17, twin), 6 calls in 128 steps | binning into a handful of small histograms after crlibm math per body | L1-sized | no: extent (C6); compute-bound | none |

No indexed store or large-footprint indirect load in hot code, from the existing profiles (m4-baseline.md,
S15-27's census): the six PolyBench development kernels and STREAM (affine), NPB-EP (compute), NPB-MG and HPCG
(stencils; S12-30's hint was neutral on HPCG), SQLite (b-tree chase, 4.05%), knc-boinc's walk-order chase
(16.6 ms, a chase, already removed by their S13-17). Not profiled for this shape, and not opened here: Q1/Q2,
Q4, Q6 and WRF; by the kind of program (ray tracing, dense linear algebra, a lexer generator, a stencil model)
none is expected to have one (inference, to be confirmed by the phase 2 scan, which reports every loop that
passes the compile-time rule).

## Model

Written before the card run; the comparison with the run is under Card results.

```text
Model (model-first, deep tier; card inputs here are S15-27 run 2)
Region / fixed work / share p / plausible s / Amdahl cap: NPB-IS rank scatter pass, 11 passes of 2^23 keys;
  p = 0.25-0.29 (model split of the measured 35.22% region; unmeasured); s = 1.3-1.5; cap at s = 1.5: 1.09-1.11
Hardware / profile / cores / threads per core / compiler: 7120 full, one core, 1-4 contexts, gcc-knc-16.2.0 -O2
Accounting unit / time unit / evidence date / band: one key / core cycles (1 ns = 1.238) / 2026-11-19 / 25%
```

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| Issue, today's loop | spacing + dependency + address interlock | 11 instructions per key | `.work/_shared/S15-52/s15-52-probe.s` `scat_plain`; twin components (below) [E] | 13.0 cycles per key |
| Issue, in-thread hint | same, 17 instructions (two more loads in a dependent chain) | | `scat_pf`; twin [E] | 18.0 (+5.0) |
| Issue, two-stage hint | 21 instructions | | `scat_pf2`; twin [E] | 22.9 (+9.9) |
| Issue, published loop | 11 + one store per 16 keys | | `scat_pub`; twin [E] | 14.1 (+1.1) |
| Stall, today's loop (S15-27 probe layout) | measured - issue | 56.43 ns = 69.9 cycles | S15-27 run 2 [R] | 56.9 |
| Stall left with an in-thread hint at 16 | 60.3 - 18.0 | 48.68 ns | S15-27 run 2 [R] | 42.3 |
| Stall left with a helper, lead 32 | 45.8 - 14.1 | 36.96 ns | S15-27 run 2 [R] | 31.7 |
| New target line from memory | latency / 16 keys per line | 356.5 ticks | `memory_load_latency_idle` [R] | 22.3 if not overlapped |
| Target or pointer line from L2 | latency x L1 miss rate | 24.4 ticks; 1024 live lines + 64 table lines against 512 L1 lines | `l2_load_latency_idle`, `l1_data_capacity` [R] | up to 24 per miss |
| Page translation | first-level DTLB 64 small pages; target lines on ~1000 pages | | `small_page_dtlb_entries` [R] | unknown before the run |
| IS rank, three passes | region seconds / (11 x 2^23) | 4.216 s | m4-baseline region table [R] | 56.6 (45.7 ns) |
| IS count + per-bucket passes | issue-bound, tables in L1 | 2 x (5-8 cycles) | asm count `is_count` [E] | 10-16 (8-13 ns) |
| IS scatter pass | rank - the other two | | derived [E] | 40-46 (33-38 ns) |

```text
T_lb (scatter, per key): 13.0 cycles, the issue term with every line in L1 (conditional on the twin's issue
  rules; the twin's total for this loop is rejected, see Twin check).
T_pred, helper on IS: 44% of the stall removed, as on the S15-27 layout: scatter 1.36-1.46x; whole run
  1.05-1.10x.
T_pred, in-thread hint at 16 on IS: 1-2.5% of the run.
Predictions that the run could reject: is-count + is-scatter + is-bucket at 1W sum to 45.7 ns per key within
  10%; is-scatter 1W reads 33-38 ns; a two-stage in-thread hint (pointer table too) comes close to the helper.
```

## Card results

Lead, 2026-11-19 14:35-14:38 EST, both lines exit 0, `PIN contexts=4` on CPUs 1-4, every `CHECK` equal to the
plain loop, no `FAIL`, final `PASS`; helper coverage 1.000 on every `is-scatter` row. Sample spread at most
3.6% except `is-bucket` 1W 7% and `gather-1m` 2W+2H128 18%. Medians of three, ns per element.

| Case | Workers | Today's loop | Best in-thread | Best helper | Helper / best in-thread | Helper / today's |
| --- | --- | --- | --- | --- | --- | --- |
| `is-scatter` | 1 | 60.49 | 53.36 (hint at 16) | 45.03 (lead 16; 45.03 at 32) | 1.185 | 1.343 |
| `is-scatter` | 2 | 38.98 | none faster than plain (hint at 16: 40.02) | 40.18 (lead 16) | 0.970 | 0.970 |
| `is-scatter`, 2 MiB pages | 1 | 60.64 | 53.22 | 44.93 (lead 32) | 1.184 | 1.350 |
| `is-scatter`, 2 MiB pages | 2 | 38.75 | none faster than plain | 40.09 | 0.967 | 0.967 |
| `hist-64k` | 1 | 14.62 | 10.51 | 12.46 | 0.844 | 1.174 |
| `hist-512k` | 1 | 109.15 | 28.06 | 26.19 | 1.071 | 4.167 |
| `hist-4m` | 1 | 288.03 | 37.50 | 38.16 | 0.983 | 7.548 |
| `hist-64m` | 1 | 317.23 | 42.49 | 41.94 | 1.013 | 7.564 |
| `gather-1m` | 1 | 223.07 | 47.08 (hint at 16) | 38.38 | 1.227 | 5.813 |
| `gather-1m` | 2 | 126.68 | 32.69 | 30.70 | 1.065 | 4.126 |
| `gather-16m` | 1 | 315.41 | 35.35 (near 8 + far 64) | 39.00 | 0.907 | 8.087 |
| `gather-16m` | 2 | 179.67 | 27.30 (near 8 + far 64) | 38.11 | 0.716 | 4.715 |

Other `is-scatter` rows at one worker: in-thread hint at 32 / 64 / 128: 53.89 / 54.66 / 56.96; two-stage hint
at 16 / 32 / 64: 61.17 / 61.68 / 62.93 (slower than today's loop); helper lead 64 / 128: 45.91 / 48.03.
The other rank passes at one worker: `is-count` 9.37, `is-bucket` 8.12.

The rules applied as written:

| Rule | Reading | Result |
| --- | --- | --- |
| D1, one worker | helper / best in-thread 1.185 against 1.10 | passes: the helper counts in serial code and at one thread per core |
| D1, two workers | 0.970 against 1.10 | fails: no helper at two threads per core; two plain workers (38.98) also beat one worker with a helper (45.03) |
| D1, in-thread follow-up | in-thread / today's 1.134 against 1.16 | not met: no in-thread indexed-store prefetch for this two-load shape |
| D2, IS share | 9.37 + 60.49 + 8.12 = 77.98 ns per key against 45.7 within 10% | fails: the probe is not NPB-IS's timing, so no share and no whole-run gain is read from it |
| D3, one-load slices | 0.844 / 1.071 / 0.983 / 1.013 | fails at every size: one-load slices stay out of the rule |
| D4, large indirect loads | `gather-16m` 0.907 | fails: class (b) leaves the rule |
| D5, footprint and lead | only `is-scatter` passes; lead 16 and 32 equal | lead 32 (S15-27's value); the 1 MiB span default is untested between 64 KiB and 32 MiB |
| D6, pages | 2 MiB pages change no row by more than 1.5% | page translation is not the term; no page-size finding |

Model against measurement:

- Wrong: `is-scatter` was predicted at 33-38 ns per key and reads 60.5; the three passes sum to 78 ns against
  the profile's 45.7 for NPB-IS's rank bucket region. Either the profile's region seconds understate rank (the
  whole `rank` function is 5.631 s, 61 ns per key) or NPB-IS's compiled loops differ from the probe's. Not
  resolved here; it is why phase 2 starts with NPB-IS itself.
- Wrong: the two-stage in-thread hint. The hypothesis was that the in-thread hint loses to the helper because
  its pointer-table load misses the L1; covering the table as well made the loop slower than no hint at all.
  The in-thread cost is the slice's instructions and dependent loads in the in-order worker, as S15-27
  concluded, not the table miss.
- Held: the helper's gain is not a distance effect (in-thread is best at 16 and falls with distance; the
  helper is flat from 16 to 32). The published loop and the lead control cost little (coverage 1.000).
- Differs from S15-27: with two workers per core its probe read 1.19x for 2W+2H; this probe, with NPB-IS's
  `int` pointer table and static arrays, reads 0.97x. The two-worker case is dropped on this evidence.
- S15-27's 1.17x on 16 MiB indirect loads was the in-thread hint's distance: with a near and a far hint the
  in-thread form wins (0.91x for the helper).

Whole-run estimate for NPB-IS (not a measurement; the probe's ratios applied to the profile's region): scatter
78% of the rank bucket region's 4.216 s is 3.27 s; at 1.343x that saves 0.84 s of 12.0 s, 7.0% (1.075x). Over
an in-thread hint at 16: 0.51 s, 4.3%. Ceiling if the whole region were scatter: 9.0%.

Side finding, outside the helper: an in-thread hint on a one-load indexed update is 3.9x at a 512 KiB table and
7.2-7.7x at 4-64 MiB (`hist` rows), and the near-plus-far hint on a 16 MiB indirect load is 8.9x where a single
distance is 7.7x. GCC-KNC emits neither for a store today. No development unit has such a loop hot (NPB-IS's
histogram is bucket-local), so this is a recorded finding with no ticket (lead, 2026-11-19); its text is at the end.

verdict: go for the one fitting shape, serial or one thread per core, subject to the owner's two questions and
to the NPB-IS A/B that opens phase 2

## Fit rule

After the card run. **Compile time** (innermost loop; all must hold, else the loop is compiled exactly as
today):

- C1. Counted loop with one exit, no calls, no volatile or atomic access; not under `-fnon-call-exceptions` or
  `-ftrapv` (as S12-30).
- C2. One target reference executed on every iteration, a store or a read-modify-write, whose address is
  `base + scale * P[g(A[affine(i)])]`: `A` is a streamed array, `g` is a shift, mask or constant add, and `P` is
  one table load (two table loads at most). The table load is required: one-load slices (`hist[key[i]]++`)
  failed D3, and indirect loads failed D4.
- C3. The slice (the statements the address depends on) is loads and arithmetic only and depends on no
  loop-carried value except the induction variable. This excludes pointer chasing by construction.
- C4. No helper load can fault: the stream is read only at indices the loop itself reads; every table index is
  clamped into the table, whose extent must be known (declared size, array type, or a loop-invariant bound);
  the last level is a prefetch, never a load. The clamp makes the helper safe whatever it reads, so no alias
  proof is needed (a stale value only costs a useless hint).
- C5. Body at most 24 instructions per iteration without the slice (`--param=knc-helper-prefetch-max-body`):
  the helper pays by taking a dependent-load chain out of a short in-order body.
- C6. Not when the target's extent is known and at most 256 KiB (half of `l2_physical_capacity`).

**Run time** (at loop entry; all must hold, else the unchanged loop runs):

- R1. Trip count at least 65536 (`--param=knc-helper-prefetch-min-trips`): about 30 times the break-even
  against a 16 us futex wake at 10 cycles gained per iteration.
- R2. A sibling hardware context of the running CPU is in the process affinity mask and no other thread of the
  program runs on that core: serial code in a single-threaded process, or an OpenMP team at one thread per
  core. Never at two or more threads per core (D1), and never by widening the mask.
- R3. Span of 64 sampled target addresses at least 1 MiB (`--param=knc-helper-prefetch-min-span-kib`; S12-30's
  locality sample, reused). Untested between NPB-IS's bucket-local passes and its 32 MiB scatter.
- R4. `KNC_HELPER_PREFETCH=0` in the environment turns every helper off (one binary serves both A/B arms).

## Design

**Flags.** `-mknc-helper-prefetch=off|auto|force`; `-mknc-helper-prefetch` means `force`,
`-mno-knc-helper-prefetch` means `off`. Default `off` at every -O level under plain `-march=knc`; `-mphinix`
sets `auto` (the ticket's "automatic under -mphinix when the fit rule says yes"). `auto`: C1-C6 and R1-R4.
`force`: legality only (C1-C4) and R2, R4; profitability tests skipped. Active at -O2 and above, never at -Os.
With `off`, or when the rule says no, the function's code is byte-for-byte today's. x86 and every other
target: the hook returns false, output identical (ADR-0006).

**Serial question (owner, open).** If the owner counts a helper run as serial: `auto` applies in serial
code as above; an M5 serial row that uses it is run on a two-CPU mask (two contexts of one core) and is
labelled "serial + helper context". If the owner counts it as parallel: `auto` applies only inside OpenMP
regions at one thread per core (libgomp tells the runtime), serial code gets a helper only with `force`, and
serial rows stay on a one-CPU mask, where R2 fails and today's loop runs. The compiler part is the same for
both; only the R2 default in the runtime differs.

**First form: descriptor-driven runtime loop (lead, 2026-11-19).** The compiler does not generate the helper's
code. It recognises the one shape, fills a descriptor, versions the loop and publishes the position; the
helper's loop is a fixed routine in the runtime. An outlined slice function (built the way OpenMP regions are
outlined, with parloops' `create_loop_fn`) is deferred until a second fitting shape appears.

Compiler (GIMPLE, in `tree-ssa-loop-prefetch.cc` beside S12-30's `prefetch_indirect_reductions`, behind a new
target hook that only KNC defines, run before in-thread prefetch is planned so a loop gets one or the other):

1. Recognise C1-C6.
2. Fill a descriptor on the stack before the loop: stream base, element size and signedness, first index and
   trip count; the operation `g` (shift count, mask, addend); table base, element size and extent (the clamp
   bound); target base and scale; read or write intent. Addresses of the program's own objects only.
3. Version the loop (`loop_version`, as S12-30's `indirect_version_loop`):
   `if (n >= min_trips && span_sample >= min_span && (sy = __knc_helper_begin (&desc)))` runs the published
   copy and then `__knc_helper_end (sy)`; otherwise the original loop. Both runtime symbols are weak: an
   object linked without the runtime runs the original loop.
4. Published copy: the loop strip-mined by 16 with one store of the next index to `sy->progress` per strip
   (the form `scat_pub` measures). Stores, their order and all arithmetic are the original's, so results are
   bit-identical.

Runtime (in libgomp for `-fopenmp` programs, so R2 can read the team's places, and in a small static archive
`libknc_helper.a` otherwise, linked by the driver when the option is given at link time; weak references):

- `__knc_helper_begin`: R4; R2 (sibling list from sysfs once, affinity mask, `sched_getcpu`, team density from
  libgomp); find or create this thread's helper (one `pthread_create`, pinned to the sibling, 64 KiB stack, all
  signals blocked); hand it the descriptor and wake it. Returns the sync block or null. Any failure (no
  sibling, thread limit, a descriptor field outside what the fixed loop supports) returns null: today's loop.
- Helper loop (the probe's `scat_helper` with the descriptor's sizes; specialised copies for 4- and 8-byte
  stream and table elements so the hot strip has no per-element dispatch): hint a strip of 16 at a time, at
  most 32 iterations ahead; clamp every table index to the descriptor's extent before the load; `delay` when
  ahead; jump to the worker's position when behind; check `done` every strip. This is S15-27's protocol,
  measured at coverage 1.000.
- `__knc_helper_end`: sets `done` and waits for the helper's acknowledgement (at most one strip, about 0.3 us;
  futex after a bounded spin) before returning, so the helper never touches the descriptor or the arrays after
  the loop ends (they may be freed). The helper then spins with `delay` for 1 ms and parks on a futex.
- `fork`: the child's helper table is reset (`pthread_atfork`). Exit: helpers are detached.

**Exactness.** The helper executes loads the clamps keep inside known objects, and prefetches. It writes only
its own stack and the sync block. The worker's loop differs from today's by the strip-mining and one store to
the sync block. Results are bit-identical; the probe checked every variant against the plain loop on the card.

## Costs

| Cost | Value | Source |
| --- | --- | --- |
| Helper thread start, once per worker thread | 0.4-1 ms | S15-17 card repro: grow 60 to 240 threads 79.6 ms (`pthread_create`) [R] |
| Wake a parked helper | 16 us after the 1 ms spin; a few cycles while spinning (same L1) | S13-16 wake 16 us per thread [R] |
| Loop entry when the rule says no at run time | trip compare; if passed, 64-address sample and one call (about 0.1 us) | S12-30 sample; estimate [E] |
| Loop exit | set `done`, wait for the acknowledgement: about 0.3 us | one strip of the helper loop [E] |
| Publish | one store per 16 iterations: +1.1 cycles per key issue | twin issue terms [E]; inside the measured 1.34x [R] |
| Idle sibling in `delay` | no issue slots taken from the worker | `thread_issue_interval` [V] |
| Busy helper | shares the core's L1, miss slots and TLB; with two workers on the core it does not pay (0.97x) | this run [R] |
| Code size per fitting loop | published copy 183 bytes (today's loop 60), descriptor fill and entry/exit about 120 | `nm -S` of the probe kernels [R]; descriptor [E] |
| Runtime | helper loops about 290 bytes each (two to four copies), thread management 2-3 KiB, libpthread in programs that did not link it | `scat_helper` 287 bytes [R]; rest [E] |

## Twin check

knc-twin 0.4.0, profile `card-7120-measured`, 4096 NPB-IS keys, kernels from the probe's object by
`from_binary.py`; every result `unvalidated_scenario_estimate`, status ok.

| Kernel | Twin total, cycles per key | spacing | address interlock | dependency |
| --- | --- | --- | --- | --- |
| `scat_plain` | 365.8 (rejected) | 9.0 | 2.0 | 2.0 |
| `scat_pub` | 382.1 (rejected) | 10.1 | 2.0 | 2.0 |
| `scat_pf` (16 ahead) | 353.4 (rejected) | 13.0 | 3.0 | 2.0 |
| `scat_pf2` (16 and 32 ahead) | 361.2 (rejected) | 15.9 | 4.0 | 3.0 |

- The totals are rejected, as in S15-27: the twin charges about one blocking memory miss per key (4037 store
  misses in 4096 keys) even with every target line declared warm in L1 (2764 warm ranges accepted); the card
  reads 75 cycles. Only the issue-side components are used, as estimates of instruction cost.
- Unsupported: `scat_helper` cannot be converted (`delay` is not in the supported subset and gets no default
  cost), and the twin has no position line between contexts. The helper was therefore not simulated.
- Assumptions printed by the twin: true LRU stands in for the hardware's pseudo-LRU; L1 and L2 private to the
  core; first-level DTLB of 64 small pages with 29 cycles per miss, no second-level TLB or page walk; overflow
  flag after shifts left unchanged.
- The issue terms ranked the two-stage hint as the most expensive in-thread form (+9.9 cycles), which the card
  confirmed in direction (it is the slowest); they could not say whether it would hide enough stall to pay.
- For the knc-twin repository (the lead passes these on): warm ranges do not stop store misses on the scatter
  target; no `delay`; no cross-context memory line.

## Card probe

`.work/_shared/S15-52/s15-52-probe.mic` (source `tools/s15_52_probe.c`; host check in
`tests/tools/test_s15_52.py`). It pins four contexts of one core, prints them, and for each case runs every
variant three times (order reversed on odd samples), checks each variant's output against the plain loop and
the helper's lead against its bound, prints helper coverage, `SUMMARY` medians and one `BEST` line per case and
worker count, and ends with `PASS S15-52 probe complete` or exits 1.

| Case | What | Variants |
| --- | --- | --- |
| `is-count`, `is-bucket` | NPB-IS rank passes 1 and 3, class A sizes and types, static arrays | 1W, 2W |
| `is-scatter` | NPB-IS rank pass 2 | 1W, 2W; in-thread hint 16/32/64/128; two-stage hint 16/32/64; helper lead 16/32/64/128 (1W) and 16/32/64 (2W+2H) |
| `hist-64k/512k/4m/64m` | `hist[key[i]]++`, one-load slice, table size sweep | 1W; in-thread 16/32/64; helper 32/64 |
| `gather-1m/16m` | `s += a[j] * x[col[j]]`, x size sweep | 1W, 2W; in-thread 8/16/32/64; near 8 + far 64; helper 32/64/128 |

The lines the lead ran (both done, see Card results):

```
python tools/card_run --benchmark --timeout 900 .work/_shared/S15-52/s15-52-probe.mic
python tools/card_run --benchmark --timeout 300 .work/_shared/S15-52/s15-52-probe.mic --huge --case is-scatter
```

## Decision rule

Fixed before the run and applied under Card results. "Best in-thread" is the fastest of today's loop and every
in-thread hint at the same worker count; the `BEST` line prints `helper_vs_best_in_thread`.

- D1, mechanism (lead's rule): the helper counts on `is-scatter` only if `helper_vs_best_in_thread` is at
  least 1.10 at one worker. Same test at two workers for the OpenMP case. Below 1.10 at one worker: no helper
  thread; if `in_thread_vs_plain` is at least 1.16 the follow-up is an in-thread indexed-store prefetch
  (S12-30 extension) and S15-52 phase 2 is dropped.
- D2, IS share: the 1W medians of `is-count` + `is-scatter` + `is-bucket` must sum to 45.7 ns per key within
  10% (else the probe is not IS's layout and no share is read). Whole-run gain = 11 x 2^23 x (scatter 1W -
  scatter best helper) / 12.0 s. Phase 2 needs at least 5%: at least 6.5 ns per key saved.
- D3, one-load slices: if a `hist` case shows `helper_vs_best_in_thread` at least 1.10, C2 admits one-load
  slices from that table size up; otherwise C2 stays at "at least one table load".
- D4, class (b): kept only if `gather-16m` shows at least 1.10 at one worker. Otherwise indirect loads leave
  the rule (no development unit has one beyond the L2).
- D5, footprint: R3's default is the smallest swept size at which the helper wins by 1.10; lead default is
  the best lead on `is-scatter`.
- D6, pages: if `--huge` removes most of the stall for every variant (plain within 1.10 of the best helper),
  the finding is about page size for static arrays, not prefetch; report it and stop.

## Phase 2 ticket text

> **S15-52 phase 2 (gcc lane, deep, new_test_files: 3): prefetch helper thread for two-load indexed-store
> loops, descriptor-driven runtime loop, `-mknc-helper-prefetch=off|auto|force`, off by default, auto under
> -mphinix.** Design, fit rule (C1-C6, R1-R4), protocol, costs and the phase 1 card results:
> docs/research/s15-52-helper-prefetch.md. Measured on the probe loop (one worker per core): 1.34x over today's
> code, 1.18x over the best in-thread hint; no gain at two workers per core. Deps: the owner's rulings on
> serial rows (sets the R2 default only) and on one fitting program.
> 0. Before any GCC change: the runtime (`libknc_helper.a`: begin, end, the fixed helper loops, sibling and
>    affinity tests, park and wake, fork reset) with host tests, and a staged NPB-IS whose rank scatter calls
>    it by hand as the compiler would (the patched source is generated at staging time and stays out of git).
>    Lead card A/B, one binary, `KNC_HELPER_PREFETCH=0/1`, ADR-0010 pairs, serial on a two-CPU mask of one core.
>    Stop here if NPB-IS gains less than 5%: phase 1 could not read the whole-run gain (its probe read 78 ns
>    per key for the three rank passes against the profile's 45.7); the estimate is 7%.
> 1. Red first (T1): a scan test that the NPB-IS-shaped scatter gets a versioned loop, a descriptor whose
>    table extent equals the declared size, the published copy and the two runtime calls under `auto`; that
>    the count pass and a histogram (one-load slices), a CG-shaped reduction and a plain indirect load, a
>    pointer chase, a loop with a call and a table of unknown extent get nothing; and that with `off` the
>    assembly equals the build without the option. A run test (host and card): bit-identical results against
>    `off` with the table and the target ending at PROT_NONE guard pages, keys rewritten by another thread
>    during the loop (the clamp), trip counts 0, 1, 15, 16, 17 and 65536, a one-CPU mask, two threads on the
>    core, `KNC_HELPER_PREFETCH=0`, fork in the loop's caller, and thread-create failure.
> 2. Compiler: target hook `helper_prefetch_policy` (KNC only), recognition, descriptor and versioning in
>    `tree-ssa-loop-prefetch.cc`; no outlined function in this ticket. libgomp hook for team density (helper
>    only at one thread per core). Shared-file changes minimal and in their own commits; the runtime call and
>    the publish store are visible to the optimizer. An `-fopt-info` note for every loop that passes C1-C6;
>    list them for the development units.
> 3. T0, ICE sweeps, x86 identical (lead). Card A/B as in step 0 with the compiler-built NPB-IS, serial and at
>    one thread per core; controls where the rule says no (NPB-CG, zlib, SQLite, STREAM, MilkyWay) at
>    `-mphinix`, which must not be slower by more than noise and whose code must be unchanged unless a loop
>    passed C1-C6.
> Gate: 5% on NPB-IS with no control slower; one fitting program is the owner's call (ticket S15-52). Not in
> scope: one-load slices, indirect loads, two or more threads per core, an outlined slice.

Recorded finding, with the text a ticket would have (lead, 2026-11-19: no ticket: no development unit has such
a loop hot):

> **In-thread prefetch for indexed stores and updates with a one-load address (`hist[key[i]]++`) on KNC, and a
> far hint for large indirect loads (S12-30 extension).** S15-52's probe measured on one core an in-thread hint
> 16-32 elements ahead at 3.9x on a 512 KiB table and 7.2-7.7x at 4-64 MiB (1.39x at 64 KiB), and a near (8) +
> far (64, L2) hint pair on a 16 MiB indirect load at 8.9x against 7.7x for one distance (with two workers 27.3 against 38.5 ns per element). GCC-KNC emits no hint for an indexed store or update today. Census first (the development
> units' hot histograms are L1- or bucket-local, so name the programs that would gain before implementing),
> then S12-30's guard, sample and threshold method. Gate: 5% on one development unit, no control slower.

## For the lead and the owner

- Owner: the two questions at the top.
- Lead: phase 2 text above is descriptor-first as decided; its step 0 (accepted) is the NPB-IS A/B that phase 1
  could not give. The in-thread side finding is recorded, no ticket. The twin gaps are listed under Twin check.
- Red was ccaab815 (`tests.tools.test_s15_52`, 7 failures: note, ADR draft and probe missing); 7 of 7 on the
  host now. No x86 run and no GCC change in phase 1.
- ADR draft: `docs/research/s15-52-adr-draft.md`.
