# Answers to questions-2 (tech lead, 2026-11-22)

Each answer was drafted from the repository (and knc-twin / model-first where stated) and fact-checked against the cited files.

## 1. PMU counters on MPSS 3.8.6

**Short answer: the repo has no raw PMU counter capture from MPSS 3.8.6.** On this image the only recorded facts are that the `cpu` event source is registered and that `perf_event_paranoid=1`. No counter-based metric has been checked, so measured issue-slot utilization can only be an optional extra that is not yet proven. The supported path is wall time plus TSC-tick timing plus an analytical or knc-twin bound.

**What has actually run**
- **The only successful `perf_event_open` was under MPSS 3.7.1, not 3.8.6.**
  - Source: the S9-19 lead note, "Card 2026-11-11" (`work/tickets/S9-19.md:42`). It says: "kernel 2.6.38.8+mpss3.7.1, no perf binary, perf_event_paranoid 1, hw cycles/instructions/branches counting ok, cycle sampling ok (IP only), branch-stack sampling EINVAL".
  - The events were generic `PERF_TYPE_HARDWARE` cycles, instructions and branch instructions (`tests/bench/autofdo/perf_probe.c:82-88`).
  - Only that ticket note survives. No raw probe output exists under `.work/_state`, and the "Fill in the probe lines when run" request in `docs/research/s9-19-auto.md:54` was never done.
  - "Counting ok" is the whole record. Nothing shows the counts were checked against a known amount of work.
- **The card was re-imaged to MPSS 3.8.6 on 2026-11-18 at 08:20** (`CURRENT_STATE.md:7`), so the 3.7.1 result does not carry over.
- **What is recorded on 3.8.6:**
  - `.work/_state/s15-29-card/p1.out` (card run 2026-11-19, 19:34-19:39 EST, per `docs/research/s15-29-delivery-curve.md:157`):
    - paranoid is 1 (lines 47-48);
    - governor is `performance` at 1238094 kHz (lines 53-56);
    - ECC is 1 (lines 83-84);
    - the event sources are breakpoint, cpu, software and tracepoint (lines 164-167);
    - all 12 cases show `"cycles_status":"off"`.
  - `docs/research/s15-40-minimal-kernel.md:317` and `.work/_state/s15-40-card/facts.out:92-96` show the same event sources. This is the stage-0 result dated 2026-11-19 14:06 EST (line 305).
  - That job "ran as root" (line 316), so the unprivileged case is not shown.
- **The planned calibration never ran.**
  - S12-12 G06 would count generic instructions and cycles as a group on known loops that must give `3*n` (`docs/research/s12-12-experiments.md:126-138`).
  - It is recorded as not run: "G06 PMU never ran" (`work/tickets/S15-03.md:48`) and "G06 not run" (`work/tickets/S14-06.md:36`).

**Your specific questions**
- **`card_run --cycles`:** `tools/card_run` has no cycles or perf option. `--cycles` is a flag of the membw benchmark (`tests/bench/membw/membw.c:593-601,736,972-975`).
  - It opens one generic `PERF_COUNT_HW_CPU_CYCLES` counter per timed thread, user mode only.
  - It has no retired-instructions counter and uses no raw events.
- **Retired instructions per thread on 3.8.6:** not checked.
- **Core or unhalted cycles on 3.8.6:** not checked.
  - The project's "cycles" are TSC ticks per thread.
  - With the governor at `performance`, TSC ticks and core cycles agree within 0.5% (`docs/research/knc-characterization.md:10-11`). That follows from the clock rates; it is not a PMU count.
- **Bundles or paired instructions:** no counter measurement exists.
  - INSTRUCTIONS_EXECUTED_V_PIPE ("counts paired execution") is known only from Intel's PMU document 327357-001, pp.12-16 (`docs/research/knc-reference-gaps.md:831-851`, the row at 847).
  - No raw encodings were ever opened.
  - The pairing facts the project has come from TSC-tick microprobes, not counters: `knc-characterization.md:26` and S15-03 E02 (`work/tickets/S14-03.md:38`).
- **Branch, cache/TLB and VPU events:** none has passed a small control on this card.
  - Generic branch-instruction counting opened on 3.7.1 only.
  - The G07 miss rate was never collected (`work/tickets/S14-06.md:36`).
  - Documented caveats (`knc-reference-gaps.md:849-851`):
    - BRANCHES_MISPREDICTED excludes BTB misses;
    - L2_READ_MISS can count prefetch and demand for the same address;
    - VPU active elements are not FLOPS.
  - The public v3.10 driver restricts listed CRI/L2 events to counter 0 and maps generic cache references and misses to L1 data events 0x28/0x29 (`knc-reference-gaps.md:866-872`). That is public source, not the installed 2.6.38-based kernel.
  - No uncore/GBOX counter definitions are verified. Register document 330991-001 was not found, so its counter and GBOX pages are known only secondhand (`knc-reference-gaps.md:1117`).

**The S15-29 hang: it is unknown whether the counter open succeeded first**
- What happened: attempt 2 on 2026-11-19, the 15:20 EST p1 run. Case 1 produced no output until the 18-minute deadline (`docs/research/s15-29-delivery-curve.md:67-71`; `work/tickets/S15-29.md:58`).
- Why the open result is unknown: membw prints `cycles_status` only at the end of a case (`membw.c:972-975`), and case 1 never reached that point.
- What was left on the card: pid 146347, with 120 threads in D state inside `do_exit`. It could not be killed before a card reboot.
- The cause is suspected, not proven:
  - The lead wrote "likely stuck in perf_event_open from --cycles 1" (`S15-29.md:58`, `CURRENT_STATE.md:300`).
  - The engineer wrote "Cause not proven" (`S15-29.md:56`).
- What changed afterwards: `--cycles` was dropped from p1, and the clean rerun collected no core cycles (`delivery-curve.md:179`).
- `sweep.sh probe` (`tests/bench/membw/sweep.sh:252-255`) runs `membw --probe 1`. That does one open of the same counter and prints the exact errno (`membw.c:1030-1041`). No output from it on 3.8.6 is recorded.

**What this means for your two calculations**
- **Wall-time / bound calculation:** this is supported today. It uses:
  - wall clock and TSC ticks;
  - the measured tables in `docs/research/knc-machine.yaml` and `knc-characterization.md`;
  - analytical bounds or knc-twin simulation.

  Label every number by which of these it comes from.
- **Measured issue-slot utilization:** this needs new card work first.
  1. On 3.8.6, open generic instructions and cycles, both as root and as an ordinary user.
  2. Confirm they match known work as G06 specifies.
  3. Only then try raw V_PIPE, branch, cache and VPU events, each against a small control.
- I ran no simulation or bound for this answer.

## 2. Same-core two-context handoff and fork/join

**Short answer: no.** The repo has no native same-core measurement of a warmed two-context handoff, an SPSC ring or a 2-way fork/join. Every sync number on record is whole-card libgomp, crosses cores, or is a ratio. I found no twin simulation or bound for this either. knc-twin cannot model it:
- Fences and `lock` RMWs need `latency.fence`, which is unknown in every bundled profile, so a region that uses them stops with `missing_parameter`.
- Coherence traffic is not modelled.
- Contexts that communicate through memory are rejected by the sequential functional model.

Source: `~/.claude/skills/knc-twin/references/architecture-model.md:105-106,160,202-203`. This skill file is outside the repo. model-first would need the same missing fence term.

**Closest probes (all measurements, 7120 card)**
- **Cross-core shared line** (S8-10 C11, card 2026-11-09 10:53Z, 3 launches). Source: `docs/research/knc-characterization.md:468-481`. Reader on cpu 1 (core 0), owners on cpu 5 (core 1) and cpu 121 (core 30).
  - Another core's L2 line: 190.6-195.0 ns/load. Own L2 hit: 21.2-21.5 ns, plus one outlier at 44.5.
  - Two cores, one shared line: 20.1/24.7/28.6 ns per increment. Padded to 64 B: 4.9-5.3 ns.
  - Barrier at 240 threads: one shared counter 26,810-28,410 ns; fan-in-4 tree 5,521-6,469 ns.
  - All rows are throughput per operation, neither one-way nor round-trip, and none is sibling-to-sibling. The conclusions drawn from them are marked superseded (S12-13) at `:484-485,494-499`, but the measured rows stand.
- **Spin policy on one core** (S9-08, card 2026-11-10, 3 launches). Source: `work/tickets/S9-08.md:49`. Worker time against running alone, with 1/2/3 spinning siblings:
  - No hint: 1.092/1.509/1.801.
  - `delay 32`: 0.991/1.017/1.068.
  - `delay 128`: 0.991/0.999/1.011.
  - `delay 512`: 0.997/0.998/1.004.
  - This is the throughput cost of spinning, not a handoff latency.
- **libgomp fork/join** (60/120/240 threads, lead runs 2026-11-19). Source: `docs/research/s15-17-libgomp-costs.md:104-120,170-178`.
  - Empty region: 70/150/324 us in the reproduction. In the A/B run, 80/152/321 fell to 42/71/146 us with S15-17.
  - Join barrier: 7-9 us.
  - Region after a 300 ms gap: 4,082 us at 240 (passive 8,953 us).
  - Shrink to a quarter, then grow back at 240: 79.6 ms.
  - The fork set-up works out to 1.25 us per thread, equal to 6.5 remote lines of 192 ns. No 2-thread or same-core row exists.
- **Same-core helper protocol** (S15-27/S15-52). Code: `tools/s15_52_probe.c:42-54,63-77,127-137,343,373-384` and `tools/s15_27_dae.c:39-49,255-262`.
  - The worker publishes its position to its own 64 B line every 16 elements with a relaxed (ordinary) store. The S15-27 pointer chase instead publishes every 8 nodes with a release store (`:260`).
  - The helper polls and runs `delay 16` while it is more than `lead` ahead.
  - The helper is pinned with `pthread_setaffinity_np` to a sibling read from sysfs `thread_siblings_list`.
  - The probes print `PIN` (affinity plus sysfs) and never call `sched_getcpu`, so the CPU each thread actually runs on is not checked.
  - Only end-to-end speedups were measured, never handoff latency:
    - S15-27: 1.32x with one worker, 1.19x with two (`work/tickets/S15-27.md:44`).
    - S15-52: 1.18x over the best in-thread hint, 1.34x over today's code, 0.97x with two workers.
  - Cost table (`docs/research/s15-52-helper-prefetch.md:251-255`):
    - Publish: +1.1 cycles per key (twin estimate).
    - Loop exit: about 0.3 us (estimate).
    - Waking a parked helper: 16 us (from S13-16).
    - Helper thread start: 0.4-1 ms (from S15-17).

**Publication sequence**
- **NGO stores need a fence.** S8-13 proved this for the compiler path. The sequence is:
  1. The `vmovnrngoaps` fill.
  2. `lock addl $0,(%rsp)` (`knc_storent_fence` in `imci.md`, per `docs/research/knc-microarch.md:117-120`).
  3. The flag store.
  - T1 checks this order in every NGO function: `tests/t1/knc-storent.c` (commit `012e79ea`).
  - T2 `tests/t2/knc-storent-publish.c:1-24,59-69` uses padded `flag`/`ack` lines. Writer/reader pairs are thread t and t+threads/2, so each pair crosses cores rather than being siblings.
  - Card results (`work/tickets/S8-13.md:68,76`, 2026-11-09): PASS with stale=0 over 120 pairs x 20 rounds, on 3 runs in two windows.
  - The no-fence control, run in the first window, also gave stale=0: "the card does not show the race here; the fence stays per the ISA".
  - Ordering contract: R27 pp.393-398 (`docs/research/knc-characterization.md:59-63`). `knc-microarch.md:120` cites pp.388-398 for eligibility and ordering.
- **Fence instruction.** KNC has no `mfence`, `sfence` or `lfence`; ordering uses a LOCK-prefixed instruction or CPUID (`docs/REVIEW_BRIEF.md:77`, `tools/knc_lint:23`). A seq_cst fence compiles to `lock or{l,q} $0,(%rsp)` (`work/tickets/S1-04.md:31,51`).
- **Ordinary IMCI stores: no proof in the repo.** The probes rely on x86 ordering for ordinary stores (a relaxed or release store, then plain loads). No litmus test or measurement covers ordinary `vmovaps` data stores followed by a flag store, either between siblings or across cores. Using ordinary stores first is consistent with project practice, but that order has not been tested.

**Gaps for your test.** The repo has nothing on:
- one-way or round-trip latency within one core;
- block sizes 1/8/32/128;
- the cost of a cold first handoff;
- a 2-thread fork/join;
- `lock` RMW or fence latency (also missing from the twin).

**Card state.** ECC off and Turbo off until 2026-12-01; this comes from auto-memory, not from a repo file. S15-67's card jobs ran overnight 2026-11-19/20 with Turbo on (`docs/research/knc-machine.yaml:719-720`, `int32_mac_core_ceiling` `hardware_status`; `work/tickets/S15-67.md:52`). None of the runs above records ECC or Turbo state.

## 3. One vs two sibling contexts on fixed independent work

**Short answer:** yes for both, within one core. The knc-twin core scale simulated one and two contexts on one core for both forms (engine 0.4.0, profile `card-7120-measured`, 2026-11-22). Every number below is an `unvalidated_scenario_estimate` from the twin, not a measurement. None of the kernels declares a validated shape (validated shapes: `C:\Users\user\.claude\skills\knc-twin\references\validation.md:48-59`). The twin's reference files are in the skill folder, not in the repo. Nothing was edited in the repo, and no card job ran. The kernels are hand-written assembly, not GCC output, so there is no code layout. The twin therefore does not model prefix decode, padding or encoding-pairing limits.

**Measured facts the comparison rests on** (S6-03, 2026-11-06, one core, governor `performance`, TSC about 1232 MHz; ticks per op per thread):
- One context issues at most every other cycle. Two contexts reach one vector op per cycle per core (`docs/research/knc-characterization.md:17-18`).
- `vpaddd.rt` 2.08 / 2.32* (1 / 2 threads, line 92). `vpxord.rt` 2.07 / 2.07 (line 94).
- `pair.vector_vector` 4.09 (vector ops did not pair), `pair.vector_scalar` 2.08 (lines 169-170). `l1.store_normal` 2.20 / 2.27 (line 179).
- `vpmulld` reg rt: 1.035 ticks per instruction per core at 2 threads (`docs/research/intdot-baseline.md:323`; card run 2026-11-20, Turbo on, boot 7947cfd6).
- Machine file: 4 contexts, 2-cycle issue interval per context, 1 bundle per core cycle, 32 KiB L1 per core (`docs/research/knc-machine.yaml:79,90,101,243`).

**Vector form, y = (a*c + b) ^ d.** 2048 uint32 (a, b, y = 24 KiB < 32 KiB L1, aligned, disjoint), 128 vectors. Two contexts each do 64 vectors with no synchronization. Cycles per vector, warm L1 (twin simulation):

| loop form | 1 ctx | 2 ctx | 4 ctx | what binds |
|---|---|---|---|---|
| rolled (load, `vpmulld`, `vpaddd` mem, `vpxord`, store, 3 scalars) | 20.99 | 10.50 | 6.25 | dependency chain (in-order) |
| rolled, `vpmadd231d` instead of mul+add | 16.99 | 8.50 | n/a | dependency chain |
| unrolled x4 (independent chains) | 9.99 | 5.00 | 5.00 | 1 ctx: 2-cycle spacing; 2+ ctx: core issue slots (utilization 1.00) |

- **Issue counts (unrolled):** 5 issue events per vector (640 for 128 vectors). The 3 scalars per iteration pair into V slots (96 pairs), and no store paired.
- **Analytical floors (unrolled):** 1 context 5 × 2 = 10 cycles per vector, 2 contexts 5 × 1 = 5. The L1 port floor is 3 accesses per vector at 1 per cycle = 3, so it does not bind.
- **Result:** two contexts give 2.0x, either by hiding the latency (rolled) or by filling the slots one context leaves idle (unrolled). Four contexts add nothing once the loop is unrolled.
- **L1:** the footprint is the same 24 KiB whether one or two contexts run, so splitting adds no L1 pressure.

**Cold start** (line tracking, cold from memory; twin simulation). Whole run, 128 vectors:
- Unrolled: 13599 (1 ctx), 8947 (2 ctx), 9785 (4 ctx) cycles, against 1279 and 640 warm.
- One-time cold term (cold minus warm): about 12320 (1 ctx) and 8307 (2 ctx).
- Analytical floor: 384 lines at the twin's 20 cycles per line = 7680. That rate is a sequential-stream measurement at four threads and includes the hardware prefetcher (S6-03 gives 19.5 ticks per line per core; `C:\Users\user\.claude\skills\knc-twin\references\parameters.md:75`).
- Assumptions in the twin result: true LRU instead of pseudo-LRU, an assumed L2 hardware-prefetcher sub-model, and no card-level memory sharing.

**Dependent form, s = s*c + a[i]** (uint32, two independent rows of 512, source order kept within each row; warm L1, twin simulation):

| layout | cycles per element | total cycles |
|---|---|---|
| 1 context, row 0 then row 1 | 14.00 | 14337 |
| 1 context, the two rows interleaved | 8.00 | 8191 |
| 2 contexts, one row each | 7.00 | 7168 |

- **Bound:** the twin's trace lower bound for the serial order is 6656 cycles (`dependency_critical_path`, class `conditional_bound`; 13 per element per row). The chain binds in every layout.
- **Result:** two contexts give 2.0x over the serial order, but only 1.14x over a single context that interleaves the rows.
- **Cold:** 2 contexts 8913 cycles, 1 context interleaved 10949, serial 17147.
- **Caveat:** the chain rests on `latency.scalar_imul` = 10. That value is documented (R02 p.56) but not measured on this card (`C:\Users\user\.claude\skills\knc-twin\references\parameters.md:100,195`). The repo has no scalar imul measurement. The profile gives imul only a latency, with no throughput or unit-sharing figure. This matters little here, because each context issues about one imul per 14 cycles.

**Scope and support:**
- These are true multi-context simulations on one core, which is the twin's quantitative scale. On the held-out characterization rows at two threads, the median error is 0.4% and the worst is 18.2% (`validation.md:63-64`).
- Multi-context `sample-loop` is refused, so every figure comes from a full `simulate`.
- Every form asked about is supported. The one-operand `imul` is rejected, but neither variant uses it.
- The unit/ring and card scales were not used. They give a direction only, and the question needs only one core.
- The repo has no card measurement of this kernel or of the dependent recurrence.

Kernels, generator and results are in `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\tw\`: `gen.py`, kernels in `k\`, results in `r\`, run logs `r_*.log`.

## 4. Per-loop baseline snapshot and current compiler identity

**Short answer: no.** The repo has no code-and-data snapshot for estimating the baseline/attainable gap at one worker on one core. Some pieces exist, listed below. A scenario for the missing rows would be useful if it is labelled as a scenario.

**What exists (all measurements unless marked otherwise)**
- **Loop PC shares (current).** S15-83 ran one SIGPROF-sampled serial `-O3 -march=knc` launch per program on the card on 2026-11-22 (7120, ECC off, Turbo off). 23 of 25 programs are profiled; Q1 and Q6 run in under 25 ms. Shares are per source loop, for example `gemm.c:93 main` at 83.3% (`.work/_shared/S15-83/report.md:61`). The method and caveats are in `docs/research/s15-83-serial-shape.md:13-23`: one launch per program, and each loop's share is an upper bound because a loop is classed by its first refusal.
- **No matching -S.** The objects and binaries are kept under `.work/_shared/S15-83/build/knc-ser/<unit>/` (110 files, 26 `.o`). The eight build arms hold 1284 files and none of them is a `.s` file. Disassembly would have to be produced from those objects.
- **Historical PC shares (M4 era).** GEMM 84.261%, CG 84.241%, Jacobi 42.647%, heat-3d 36.735%, zlib 13.223%, MG 11.538%. The MG figure comes from the OpenMP body and is not a serial share. Four of the six have fewer than 300 PCs. None is qualified for current whole-program timing, and all predate the current codegen (`docs/research/s14-26-sms-bound.md:92-100`).
- **Whole-program one-worker times.** S15-28: 18 units, -O2 vs -mphinix (`docs/research/s15-28-autotune.md:55-77`). S15-83: median seconds per arm (`.work/_shared/S15-83/detail.md:110`).
- **Static bounds (knc-twin, analytical, not measured).** S14-26 gives a 0% SMS cap on 5 of 6 hot loops. NPB-CG has a 25% cap on its loop, about 21% after multiplying by its unqualified historical PC share (`docs/research/s14-26-sms-bound.md:3-11`).
- **Not in the repo:**
  - native iteration or phase times per loop;
  - any per-loop L1/L2/DRAM classification;
  - any whole-program issue rate measured against the limit of one bundle per 2 cycles (`docs/research/single-core-inventory-2026-11-22.md:221`).
- The only checks of the twin's bounds against the card are its int8-dot rows: 11% pessimistic on `.L8`/`.L45` and 10% optimistic on `.L78` (`docs/research/intdot-baseline.md:194-201`).

**Compiler and runtime prefix**
- The newest installed prefix is `.work/_shared/gcc-knc-16.2.0-5`. Its VERSION file says: knc `975d3a900ea`, slot 3 build, isl, installed 2026-11-19 EST (`CURRENT_STATE.md:28`; `docs/research/external-review-2026-11-22-answers.md:64-68`). S15-83 used it, and so did S15-92's arms (`docs/research/s15-92-loop-nests.md:8`).
- The knc head is `17fecb616db` (Merge S15-86), 26 commits ahead of -5. No prefix is installed for it. Per `git merge-base`, these merges are in knc but **not** in -5:
  - S15-06 and S15-60;
  - S15-66, S15-69, S15-73 and S15-74;
  - S15-75 (`6fcadd30728`);
  - S15-86 (`3b4c6ad195b`).
- **S15-75 (density-1 bridge cost):** approved 2026-11-21 04:25 (`work/tickets/S15-75.md:67`). It is merged into knc but is in no installed prefix. Its card A/B used the slot-4 GCC build `682d2a20379` (`work/tickets/S15-75.md:45`).
- **S15-94 (libgomp start-up):** `state: blocked` (`work/tickets/S15-94.md:4`). The green build is GCC `550751c1af9` on slot 4 (`:50`). That commit is in neither knc nor -5 (per git). The card A/B output exists (`.work/_shared/S15-94/ab/out.txt`, 2026-11-22 18:32). The ticket has no entry after the 18:19 ask, so the output has not been reviewed.
- **S15-91 and S15-92:** both are `gcc: no` research tickets, approved 2026-11-22 at 17:23 and 17:40. Both are hand prototypes and changed no compiler (`work/tickets/S15-91.md:55`, `work/tickets/S15-92.md:56`).

**Development set: unchanged since round 2**
- `tools/corpus.py` was last changed 2026-11-19 (S15-65, `fff1175b`). WRF is still the 8x15 dm+sm primary row (`tools/corpus.py:126`, `:161`). The held-out set is `{PB-adi, PB-durbin, bzip2, Q3, Q5, FFTW}` (`:43`).
- `tools/corpus.py` has no GEMV unit, and I found no GEMV corpus source or input. ADR-0016 lists a quantized GEMV unit (`docs/adr/0016-m5-definition.md:20`). The 2026-11-17 note on S14-08 says that, "if kept", it would be a plain C reference GEMV (`work/tickets/S14-08.md:29`).
- The measured one-worker set is S15-28's 18 units; WRF is "not measured" (`docs/research/s15-28-autotune.md:76-77`). S15-75 checked code identity on 19 units. S15-90 (whole-card panel, ADR-0017) is `state: ready` with no frozen rows (`work/tickets/S15-90.md:4`).
- I found no recorded owner decision about WRF's hybrid lane.

**Suggestion.** For any missing row you publish, state which prefix it assumes. Today that is -5, which predates S15-06, 60, 66, 69, 73, 74, 75 and 86, and S15-94. A new prefix built from the knc head is needed before a paired measurement can replace your scenario.

## 5. S15-52 helper-thread details and prior trials

**Short answer.** The 1.18x comes from one synthetic probe loop run on the card, and what it measured is a prefetch helper only. No probe in the repo has run real independent arithmetic on the sibling context. None has tried a split where an access worker hands values to an execute worker. Nobody measured the first-launch cost or the cost of a parked helper; the design only estimates them. Phase 2 was never ticketed.

**Source.** The lead ran it on the card on 2026-11-19, 14:35-14:38 EST, with `PIN contexts=4 cpus=1,2,3,4 (one core; -1 unused)` (`.work/_state/s15-52-card/probe.out:1`). The note records the run but not whether ECC or Turbo was on. The run came before that evening's window for the ECC and Turbo tickets (`CURRENT_STATE.md:122`). Note: `docs/research/s15-52-helper-prefetch.md`. Probe: `tools/s15_52_probe.c`. Ticket `work/tickets/S15-52.md` is done (approved 16:00, line 63).

**Baselines** (ns per key, median of 3; `probe.out:17-129`, note lines 97-113):
- One worker:
  - Today's loop: 60.485.
  - Best in-thread hint: 53.362 at distance 16. Distances 32/64/128: 53.892/54.655/56.961. Two-stage hint 16/32/64: 61.174/61.678/62.934, which is slower than no hint at all.
  - Helper: lead 16 = 45.031, lead 32 = 45.032, lead 64 = 45.907, lead 128 = 48.034.
  - Ratios: helper over best in-thread `1.1850`; helper over today's loop `1.3432` (`probe.out:128`).
- Two workers: plain 38.979; best case with two workers plus two helpers 40.182. Ratio `0.9701` (`probe.out:129`).
- 2 MiB pages change no row by more than 1.5% (note lines 101-102, 127).

**How work is placed on the core, the lead and the footprint:**
- One core, four contexts. With helpers, worker w runs on context 2w and its helper on 2w+1 (probe lines 386-387). Two workers each take half of the keys (lines 489-493).
- The worker publishes its position every 16 keys (`PUB`, line 42). The helper waits with `delay` while it is more than the lead ahead, and jumps to the worker's position when it falls behind (lines 65-77, 141-160). Coverage is 1.000. Leads 16 and 32 tie, and lead 32 was chosen (note line 126).
- Footprint (NPB-IS class A, static arrays, probe lines 477-484): 2^23 `int` keys (32 MiB); a 32 MiB scatter target with 1024 live lines (64 KiB, twice the L1); a 4 KiB pointer table (note line 37).

**First-launch cost: not measured.**
- The probe creates its threads before the timer starts and joins them after it stops (`timed()`, lines 434-463; timer at lines 452 and 459). The helper ends with the loop, so the probe never parks or wakes it.
- The design gives estimates only (note lines 249-259):
  - Helper start: 0.4-1 ms, inferred from S15-17, where growing from 60 to 240 threads took 79.6 ms.
  - Waking a parked helper: 16 us (S13-16).
  - Loop entry about 0.1 us; loop exit about 0.3 us.
- The minimum trip count of 65536 (rule R1, line 181) is derived from that 16 us wake.

**Whole-program gain: an estimate, not a measurement.**
- About 7.0% of a serial NPB-IS run, or 4.3% over an in-thread hint (note lines 146-148).
- The probe did not reproduce IS's timing. Its three rank passes total 77.98 ns per key against the profile's 45.7, so rule D2 failed (line 123).
- Phase 2 step 0, an A/B test on NPB-IS itself, never ran, because no phase 2 ticket exists.
- The owner's two questions are still open (`CURRENT_STATE.md:301`): does a serial run with a helper count as serial, and is one program enough.

**Real arithmetic on the sibling, or a split that hands values over: no.**
- The helper only loads `key` and `ptr` (with the index clamped to the table) and issues a prefetch. It never stores anything and never supplies values (probe lines 139-160; ticket line 31).
- S15-27 is titled "decoupled access/execute" (`docs/research/s15-27-dae.md:1`). Its helper also only hints or walks ahead of the worker's published position (`:98-104`).
- An earlier repo search for "producer/consumer" found nothing relevant. That search was about forwarding temporary arrays between loop stages, not about threads on sibling contexts (`docs/research/external-review-2026-11-22-answers.md:184`).
- The only sibling doing real work is the plain two-worker split, and it beats one worker with a helper: 38.98 against 45.03 here, and 35.42 against 36.96 in S15-27 run 2 (`s15-27-dae.md:168`).

**Limits established** (card measurements unless marked):
- **In-thread hints.**
  - The in-thread hint is best at distance 16 and gets worse with distance. The two-stage hint makes the loop slower.
  - Cause: the hint's dependent loads stall the in-order worker. The pointer-table miss is not the cost (note lines 135-139).
  - S15-27's model had capped the helper's scatter gain at 1.1x; it measured 1.32x (`s15-27-dae.md:193-198`).
- **Where S15-27's helper lost** (run 2, 2026-11-19, `s15-27-dae.md:160-187`):
  - CG-shaped indexed reduction: 0.983 serially and 0.796 at two workers per core.
  - Pointer chase: the helper equals next-node prefetch (0.983 and 1.036).
  - 16 MiB indirect load: S15-27 read 1.17x. S15-52 shows that gain came only from the in-thread hint's distance. Against an in-thread hint with a near and a far distance, the helper is 0.907 at one worker and 0.716 at two (note lines 109-110, 143-144).
  - Model bound, not measured: the helper's prefetches use the same 8 outstanding-miss slots per core, so the helper gains at most 8/7.3 = 1.1x (`s15-27-dae.md:60`).
  - S15-27 verdict: no-go (line 206).
- **One-load histogram updates.** Helper over best in-thread is 0.844/1.071/0.983/1.013 across table sizes (note line 124).
- **Parked threads.** S15-20 parks only OpenMP threads. With it, growing from 60 to 240 threads went from 79.8 ms to 0.50 ms (`work/tickets/S15-20.md:51`). The helper has never used it. The helper's own park-and-wake design (spin with `delay` for 1 ms, then futex) is not measured (note lines 238-240).
- **Twin.** The twin cannot simulate the helper: it has no `delay` and no way to model memory traffic between contexts. Its scatter totals were rejected, and only its issue components were used (note lines 263-284).

I ran no new simulation for this answer.
# Answers to questions-3 (tech lead, 2026-11-22)

Drafted from the repository and knc-twin, fact-checked against the cited files. Two corrections to answers-2 are stated inside answers 1 and 2.

## 1. Scalar recurrence: twin vs S12-21 imul

## Reconciling the scalar recurrence twin result with S12-21

**Short answer.** You are right. The earlier twin answer models `imul` with a latency of 10 and with no throughput limit. So its 8.00 cycles per element for the interleaved layout is optimistic against the S12-21 measurement. That answer was also wrong to say the repo has no scalar imul measurement (`.work/_shared/review-codex/answers-2.md:178`).

**What the twin assumed** (from the engine source, version 0.4.0, profile `card-7120-measured`)
- **Operand form:** `imull %ecx, %eax`, the two-operand 32-bit register form, followed by an `addl (mem), reg` that hits in L1. The generator is `scratchpad\tw\gen.py:65-80`.
- **Throughput model:** class `scalar_imul` uses only the U pipe. Its latency is `latency.scalar_imul` = 10, and it has no occupancy key (`C:/Users/user/Documents/knc-twin/scripts/knc_model/isa.py:18`). The value's status is "documented", from R02 p.56. The profile notes that R02 places imul in the x87 unit (`.../references/parameters.md:100,195`).
- **What limits it:** imul has no occupancy or resource rule. Those rules exist for x87 mul/div/sqrt, gather/scatter, idiv, fences, L2 prefetch and no-read stores (`timing.py:174-181,202-209,381,403`), but not for imul. The only limits on imul are the 2-cycle spacing between issues from one context (`core.min_issue_gap_same_context` = 2, `parameters.md:151`) and the U pipe.
- **Interleaved run:** 16 cycles per iteration for 2 elements, which is one imul every 8 cycles (`tw\r\dep_ilv_warm\summary.md`: 8191 cycles; the limits are dependency first, then spacing).

**S12-21 measurement against the twin**
- **Measured kernel:** each iteration has 64 unrolled `imull %edx,%rNd` and then `decq/jnz`, on one context (`tools/s12_21_stage.py:69-91`). This is the same operand form as the twin's.
- **Measured result:** about 9.06 TSC ticks per imul with one dependent chain, and 9.07 with 8 independent chains (`docs/research/s12-21-phase1.md:187-205`). The report itself says the result "cannot distinguish dependency latency from a shared execution limit" (`:204`).
  - The lead accepted the window timings as uncontended, because the job ran alone (`work/tickets/S12-21.md:75,77`).
  - The lead's notes describe the cost as "unpipelined" (`:75,77`).
- **Twin on the same kernel** (simulated, functional check ok, result class `unvalidated_scenario_estimate`):
  - dependent: 10.00 cycles per imul, 10% above the measurement;
  - 8 chains: 2.03 cycles per imul, 4.5x faster than the measurement.
- So the twin cannot reproduce the S12-21 throughput row.
- **Can the twin represent a 9-10 cycle occupancy?** Not without an engine change.
  - An overlay can change the latency, but occupancy is decided per class in the engine code. It cannot be added to `scalar_imul` through the profile.
  - The existing x87 occupancy is one variable for the whole core (`timing.py:96`), so it could only model a unit shared by the core.
  - I made no engine change.

**Analytical sensitivity** (not simulated)
- Exact recurrence: `s = s*c + a[i]`, uint32, 2 rows x 512 elements, warm L1.
- C is the latency path per element per row: 14 at the twin's L = 10 (the trace bound is 13), or about 13 at L of about 9.
- O is the imul occupancy: 9.07 measured on one context. Ticks count as cycles, because the TSC and the core clock agree within 0.5% (`parameters.md:53`).
- Cycles per element for each layout:
  - serial: max(C, O)
  - 1 context, interleaved: max(8.0, O)
  - 2 contexts, unit per context: max(C/2, O/2)
  - 2 contexts, unit shared by the core: max(C/2, O)

| layout (1024 elements) | twin, O = 0 | O = 9.07, unit per context | O = 9.07, unit shared by the core (hypothesis) |
|---|---|---|---|
| 1 context, serial | 14.0 (14337) | 13-14, no change (C > O) | same |
| 1 context, interleaved | 8.00 (8191) | **>= 9.07 (>= 9288), occupancy limits it** | same |
| 2 contexts, one row each | 7.00 (7168) | 6.5-7, no change | **>= 9.07 (>= 9288)** |

Values are cycles per element; total cycles are in brackets.

- **Interleaving is limited by occupancy** as soon as O > 8, so the measured 9.07 limits it. Its gain over serial falls from 1.75x to at most about 1.4-1.5x.
- **Unit per context:** 2 contexts beat interleaving by about 1.3-1.4x, not by the twin's 1.14x.
- **Unit shared by the core:** 2 contexts gain about nothing over interleaving, and about 1.4-1.5x over serial.
  - This case rests on a hypothesis only. R02 placing imul in the x87 unit fits it, but does not prove it.
  - The repo has no two-context imul measurement, because S12-21 pinned one CPU (`s12-21-phase1.md:197`). Keep this case separate until such a measurement exists.
- **A third reading the data cannot rule out:** imul may stall its context's issue, rather than only occupying a multiplier.
  - The S12-21 kernel contains only imuls, so it cannot tell these cases apart.
  - If it is so, the other 3-4 issue events in each iteration add to the 2 x O, giving roughly 11-13 cycles per element interleaved. This figure is a rough analytical guess.

**How each figure is supported**
- Measured: 9.06 and 9.07, on one context only.
- Simulated: the twin rows above and the two replays of the S12-21 kernel.
- Analytical: the table above.
- Not in the repo: any imul throughput measurement with two contexts or with mixed instructions.

Files are in `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\s1221\`:
- `gen.py`
- `k\s1221_32reg_dependent.json` and `k\s1221_32reg_independent.json`
- `r\dependent\result.json` and `r\independent\result.json`

I made no repo edits and ran no card job.

## 2. The aligned L1 vector loop, pairing, and the cold bound

## Follow-up 2: the aligned L1 vector loop and the cold bound

**Which loop.** It is the "unrolled x4" row (`answers-2.md:154`). Each iteration handles 4 vectors on 4 independent chains: 4× `vmovdqa32` load, 4× `vpmulld`, 4× `vpaddd mem` (b[i] is the folded operand), 4× `vpxord`, 4× `vmovdqa32` store, then `addq`/`cmpq`/`jne`. That is 23 instructions per iteration, and 736 dynamic instructions over 32 iterations. The kernel source is lines 106-113 of `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\tw\gen.py`, which is a scratch file outside the repo. All figures here are simulation output (twin engine 0.4.0, profile `card-7120-measured`, result class `unvalidated_scenario_estimate`).

**Pairs, from the twin's issue log (warm).** The log shows 3 pairs per iteration (96 over the run). That gives 23 − 3 = 20 issue events per iteration, or 5 per vector (640 in total):
- `vpxord` of chain 3 on U, paired with the store of chain 0 on V
- store of chain 3 on U, paired with `addq` on V
- `cmpq` on U, paired with `jne` on V
- Everything else issues alone on U. Two vector ops never pair, which matches the measurement: `pair.vector_vector` 4.09 (`docs/research/knc-characterization.md:170`).

**Correction to answer 3.** Line 156 says the 3 scalars pair into V slots and that no store paired. Both statements are wrong. One store per iteration pairs on V, and `cmpq` issues on U. The warm total of 96 pairs and 640 events is still right. In the cold runs the default twin records only 64 pairs and 672 events.

**Folded memory operand.** In the issue log, every `vpaddd mem` completes 4 cycles after it issues. That is the register-chain latency, with no extra cost for the folded load. This matches the measured case. In S8-01 C9 the memory-operand chain cost 4.03/4.02 against 4.02 for the register chain at 1/2 threads, and the folded load was off the recurrence (`knc-characterization.md:417-432`). Our kernel has the same shape: the b[i] address depends only on `rax`, and the chain runs through the register operand. In the unrolled loop no latency binds in any case. The twin reports issue spacing as the binding limit at 1 context, and core issue slots (utilization 1.00) at 2 and 4.

**Store in its own bundle.** The twin does not assume this. Its V-eligible classes include `vector_store`, from R02 Table 3-1 p.34 (skill `references/parameters.md:224`). No issue-bound measurement in the repo isolates vector arithmetic on U plus a vector store on V. The twin's store-pairing evidence has two parts:
- `spill_reload.rt`, a plain load plus a store: 4.26/4.20 at 4/2 threads (`knc-characterization.md:160`). `pairing.load_store_pair` is derived from this one (`parameters.md:121`).
- The S8-12 C9 memory chain (`vaddps` with a folded load, then a store). This one is latency-bound (`references/validation.md:84`, `knc-characterization.md:434-445`).

I reran the twin with `vector_store` removed from the V-eligible classes (an overlay profile, so this is uncalibrated). That gives 21 events per iteration (672 in total) and these cycles per vector. These are simulations, not card runs.

| | 1 ctx | 2 ctx | 4 ctx |
|---|---|---|---|
| twin default | 9.99 | 5.00 | 5.00 |
| no vector-store pairing | 10.49 | 5.25 | 5.25 |

The 2.0x from 1 to 2 contexts holds either way. The L1 port limit also holds: 3 accesses per vector at 1 per cycle is below 5.25. The 2x is still unmeasured. The repo has no card run of this kernel, so treat the 2x as a hypothesis.

**Cold run.** You are right that the twin's single memory rate comes from load-stream evidence. The twin uses one memory fill per 20 core cycles for this core, for every line it fills. That 20 is `memory.load_rt` per core at 4 threads, 19.48 ticks per line (`knc-characterization.md:186`; `parameters.md:75`). The twin applies the same rate at every context count. Its core-scale runs do not model card-level sharing or coherence traffic.

**Isolated controls in the repo (measured on one core; 16 MiB per core footprint, `tests/bench/knc-char/driver.c:224`):**

| per line, per core | 1 thr | 2 thr | 4 thr | source |
|---|---|---|---|---|
| reads (`memory.load_rt`) | 37.35 | 23.89 (47.78/2) | 19.48 | `knc-characterization.md:186` |
| normal stores (`memory.store_normal`) | 38.28 | 24.47 (48.93/2) | 19.96 | `knc-characterization.md:187` |
| `vmovaps`, 16 MiB per core (S8-01 C1) | 37.94 | – | 19.9 | `knc-characterization.md:213-217` |

The repo has no per-core mixed read/write rate. The mixed-stream figures it does have are card-wide S11-06 sweep 2 medians: copy 163.9, triad 168.2 and RMW 179.4 GB/s (`docs/research/knc-memory-bandwidth.md:560-562`). None of them is a per-core rate. Line 135 of that file gives only an endpoint model, `Bmix_ideal`.

**Do these tighten the cold bound? No, not legitimately.**
- Adding the two endpoints (256 read lines for a and b, plus 128 store lines for y) gives 14461 / 9248 / 7542 cycles at 1/2/4 siblings. That sum assumes reads and writes share one fill path serially, and no measurement shows that.
- The 1- and 2-thread rates are per-thread concurrency limits of a single stream. A thread running 2 load streams and 1 store stream may overlap more, so these rates are not floors for this kernel.
- The store rates come from 16 MiB streams, which include writebacks. A 24 KiB run would not pay writebacks within its run time.
- The only floor free of those assumptions is the larger of the two terms at 4 siblings: max(256×19.48, 128×19.96) ≈ 4987 cycles. That is looser than the 7680 in answer 3.
- One more caution: the twin gives 4 contexts (9785) as slower than 2 (8947). That goes against the direction of the 4-thread controls and has not been tested.

**What I'd suggest you write.**
- Present the warm 2x as a hypothesis. Its issue count depends on one pairing rule that has not been measured.
- Label 13599 / 8947 / 9785 as directional simulations.
- Call the 7680 floor a conditional bound that rests on the read-stream rate.

Sensitivity run (scratch, outside the repo): the overlay profile is `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\tw\ov-nostorepair.json`. Its results are in `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\tw\r\ns_u4_1`, `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\tw\r\ns_u4_2` and `C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\tw\r\ns_u4_4`. Nothing was edited in the repo, and no card job ran.

## 3. DTLB and L1 pressure with two busy siblings

## 3 (follow-up). One-core DTLB / L1 pressure with two busy siblings on disjoint ranges

**Short answer: no.** The repo has no one-core probe that does read/modify/write with two busy siblings on disjoint ranges, for either the DTLB or L1 bandwidth. The measured 64-page figure rules out a 64-entry budget per context. It does not show whether the 64 entries are shared or split evenly among the active contexts. For two equal streams, both readings give about 64 pages per core in total, or about 32 per stream. You are right to treat both numbers as experimental variables.

**DTLB: what is measured** (S8-12 C4, card 2026-11-08, one core; the characterization doc says one launch per point, while the README rerun lines say five launches, `README.md:136-137`)
- The test is a dependent pointer chase, **load-only**, with one line per 4 KiB page. Each line sits at offset 64*(5i mod 64), so every L1 set is used (`tests/bench/knc-char/driver.c:107-110`). Each worker has its own pages, and the KiB per core is "divided exactly among siblings" (`tests/bench/knc-char/README.md:158`; `s8_memory.py:17-20`; `driver.c:219-222`).
- **Only 1 and 4 threads were run. There is no 2-thread point** (`README.md:141-142`).
- Results in ticks per load (`docs/research/knc-characterization.md:270-271`):
  - 64 pages per core: 3.02 at 1 thread, 4.13 at 4 threads.
  - 96 pages per core: 31.76 at 1 thread, 11.75 at 4 threads.
  - At 96 pages, each of the 4 threads touches only 24 pages, yet it still misses. That **excludes 64 entries per context**.
  - Shared-64 and an even split among active contexts both fit the data.
  - The knee lies somewhere between 64 and 96 pages. Nothing between those was swept.
  - Why the 4-thread miss cost is only 7.6 ticks over the hit (11.75 against 4.13), not about 29, is unexplained. It could be overlapping walks or partial hits.
- The machine file says `scope: core` (`docs/research/knc-machine.yaml:265-274`). S15-11 says "shared by siblings" (`docs/research/s15-11-huge-pages.md:25`), but that is an inference from C4, not a separate measurement. The open gap G08 lists "sibling sharing under asymmetric access" as missing (`docs/research/knc-reference-gaps.md:260-268`).
- **Closest two-sibling data: S15-11 many-stream** (`s15-11-huge-pages.md:67-93`). Each thread runs 28 read streams and 1 write stream on its own ranges, at 2 threads per core.
  - This is **whole-card**, not one core. It reports 4 KiB against 2 MiB ratios, not a page-count knee.
  - The l2/29 case at 2 threads per core gives 1.75x.
  - The doc explains that as a 4-way, 16-set DTLB overflowing on even-page stream starts. That is an inference, and the R01 page behind it was not re-read. If true, regular layouts get **less than 64** entries.

**L1 load/store mix: what is measured** (S6-03, one core; ticks per op per thread at 1/2/4 threads, `knc-characterization.md:83,160,177-179`)
- **Load-only and store-only.** These use sequential lines in a per-worker buffer of 16 KiB per core divided among siblings, so 16/8/4 KiB per worker (`driver.c:224-227`).
  - `l1.load_rt`: 2.20 / 2.27 / 4.38.
  - `l1.store_normal`: 2.20 / 2.27 / 4.38.
  - At 2 threads that is about 1.13 ticks per access per core.
- **The only mixed row is `spill_reload.rt`:** 5.09 / 4.20 / 4.26 ticks per store-then-reload pair. It uses eight `%rsp` slots per thread, and each reload reads the **same address** as its store (`tests/bench/knc-char/kernels.py:83-94`).
  - At 2 threads, 4.20 per pair is what the issue limit alone predicts: two unpaired issues per pair, one issue every 2 cycles per context. So the L1 port is never tested.
  - Only at 4 threads (1.07 per pair per core) does it show a load and a store completing in one core cycle.
- **C9 memory chain** (`:441`): 11.07 at 1 thread, 13.08 at 2 threads. This is a same-address dependent recurrence, so it measures latency, not bandwidth.
- No streaming RMW case (load a[i], op, store y[i]) at 2 threads exists.

**What the twin assumes** (skill references, outside the repo)
- **DTLB:** one 64-entry, **fully associative** LRU per core, in the single memory model that all contexts of a core-scale run share (`knc-twin/scripts/knc_model/timing.py:69`, `cache.py:117,124`; `references/architecture-model.md:146-149`).
  - That ignores S15-11's set-associativity inference.
  - The 29-cycle penalty comes from C4 at 1 thread (and R06). Second-level TLB misses and page walks are not modelled.
- **L1 port:** 1 access per cycle per core (`references/parameters.md:161`). This value is documented, and the alternative value of 2 is untested.
  - With `pairing.load_store_pair=True` (`parameters.md:121`, derived from the 4-thread spill_reload row), the simulator lets **one load and one store** use the port in the same cycle. Two loads, or two stores, in one cycle are still blocked (`timing.py:222-227`). The doc line "the L1 port limit counts loads" (`architecture-model.md:54-55`) simplifies this, and `:87` still describes the limit as loads plus stores.
  - Under this model, an RMW stream with one store per load adds no port cycles for the store.
- **Earlier section 3 did not test either assumption.** Its footprint was 24 KiB, about 6 pages. Its stated L1 floor of "3 accesses ... at 1 per cycle" counted the store (`.work/_shared/review-codex/answers-2.md:157`), unlike the simulator, which pairs one store with one load per cycle. The floor did not bind under either rule, so the result stands.

**Recommendation for your model.** Keep both as experimental variables:
- DTLB budget per stream between "shared 64" and "64 split by active contexts", with a lower reach for power-of-two pitches.
- L1 mix between 1 access per cycle and one load plus one store per cycle at 2 threads.

The missing probe is C4 at `--threads 2` with points 48/64/80/96 and a sweep of uneven splits, plus an `l1.rmw_rt` stream (load, op, store to a disjoint line) at 1/2/4 threads. Neither exists today. Nothing was simulated or run on the card for this answer.
