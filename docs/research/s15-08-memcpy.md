# S15-08 phase 1: memcpy and memset on KNC (model before measurement)

**Verdict (2026-11-19 15:20 EST): measured no-go for a memcpy/memset feature. Phase 2 does not start.** No GCC
change. This applies the fixed rule to all 18 development units after the 15:08 EST rerun.

- **Only STREAM clears 5%:** predicted saving 22.6-26.9%.
- **SQLite is next at 3.7-4.7%** (point estimates, aligned and best-offset rows; 4.6-5.8% at most when scaled to the
  plain run time).
  - The 0-63 B probe replaced the assumed 2x. Measured, masked short copies are 1.4-2.4x faster than glibc at
    0-16 B, but no faster at 24-63 B. Short fills are no faster at all.
- **Everyone else is under 2%:** MG 1.6%, zlib 1.6%, CG 0.2%, IS 0.3%.

STREAM's two calls come from loops that loop distribution turned into library calls. Keeping them as vector loops
needs no library. The ticket text for that is at the end of this note.

## Final results (rerun 2026-11-19, done 15:08 EST, lead; probe-small 10.4 s, all checks ok)

| Unit | mem* share | Predicted saving, best offset / aligned |
|---|---|---|
| STREAM | 33.1% | 26.9% / 22.6% |
| SQLite | 8.6% (10.6% against plain) | 4.7% / 3.7% |
| NPB-MG | 3.4% (514 k calls, 22% at fixed-size sites) | 1.6% / 1.6% |
| zlib | 1.8% | 1.6% / 1.3% |
| NPB-IS, NPB-CG, Q1, Q4 | 0.2-0.5% | at most 0.3% |
| NPB-EP, Q2, Q6, MilkyWay, PolyBench (6) | at most 0.05% | 0 |

**Short lengths** (1 thread, ticks per call, glibc against masked uint8 chunks `k8`):

| | 0 B | 4-16 B | 24-32 B | 48-63 B |
|---|---|---|---|---|
| copy | 42 / 19 | 73-126 / 51-55 | 106-208 / 98-109 | 112-269 / 145-202 |
| set | 26 / 33 | 64-165 / 61-63 | 79-158 / 101-103 | 91-166 / 141-188 |

The k8 cost is mostly per-chunk mask and line-crossing branches. A scalar short path might do better, but that is
call overhead in libc, not IMCI, and it would still be under 5% on SQLite.

**What the vectorizer's own copy loop gives.** The `up` row is what gcc-knc emits for a dword copy loop
(unpack/pack, prefetch 2 KiB and 1 KiB ahead). Against glibc it is 3.9x at 64 B, 1.9x at 0.5 KiB, 1.65x at 4 KiB,
4.4x at 64 KiB and 2.6x at 1 MiB. Offsets m8 and al give the same.

The aligned fill with exclusive prefetch (`a`) is 2.3x glibc at 1 MiB and 5.1x at 64 KiB. Without prefetch (`u`)
the fill is only 1.1-1.2x above 32 KiB.

## Window 1 results (card 2026-11-19 13:49-13:59 EST, lead ran lead.sh, exit 0)

Captures: `.work/_shared/S15-08/out/`. Reduced by `python tools/s15_08/analyze.py`.

**Probe** (7120, one core: logical CPUs 1-4, TSC 1.2351 GHz):
- 600 rows, all checks ok, 17.3 s.
- Ratio is glibc ticks / IMCI ticks per call, 1 thread. The best IMCI row is `a`/`nr` when aligned, `u` at m4/m8.

| Size | Copy, both 64-aligned | Copy, best offset | Set, aligned | glibc copy, ticks/call |
|---|---|---|---|---|
| 64 B | 3.9 | 7.4 | 1.6 | 122 |
| 512 B | 1.9 | 7.1 | 1.7 | 301 |
| 4 KiB | 1.7 | 8.1 | 1.9 | 1645 |
| 32 KiB | 4.3 | 11.0 | 2.0 | 33,984 |
| 64 KiB | 4.4 | 11.6 | 5.1 | 67,161 |
| 1 MiB | 3.1 | 5.5 | 3.8 | 1,450,684 |

At 4 threads the aligned copy ratio is 1.5-2.0 above 64 KiB, as modeled (memory roof). The L1-hot ratios at 1-16
KiB came out at 1.7-1.9, below the predicted 2-3.5.

**Profiles** (serial; the share is in-call ticks over the run's ticks, rdtsc cost removed):

| Unit | Run s (plain) | mem* share | Predicted saving, best offset / aligned |
|---|---|---|---|
| STREAM | 9.17 (9.4) | 33.1% | **26.9% / 22.6%** (two calls: memcpy 20 x 128 MiB, memset 1 x 128 MiB, both constant size) |
| SQLite | 2.24 (1.8) | 8.6% (10.6% against the plain run) | **5.2% / 4.2%** (5.2-6.4% / 4.2-5.2% against the plain run) |
| zlib | 1.25 (1.3) | 1.8% | 1.6% / 1.3% |
| NPB-IS | 11.53 (11.6) | 0.49% | 0.3% |
| PB-cholesky, PB-ludcmp, PB-atax | as plain | 0.01-0.05% | under 0.05% |
| MilkyWay (400 bodies) | 159.3 (159) | 0.001% | 0 |
| PB-gemm, PB-heat-3d, PB-jacobi-2d, Q6 | as plain | 0 calls | 0 |
| NPB-CG, NPB-EP, NPB-MG, Q4 | failed: libgfortran.so.5 not found (exit 127) | | not measured |
| Q1, Q2 | failed: the card's older libstdc++ loaded (exit 1) | | not measured |

**SQLite detail.**
- 2.13 M calls. Most of the in-call time is in calls of 0-15 bytes:
  - memcpy 4-15 B: 104 M of 118 M ticks, about 100 ticks a call;
  - memmove 0 B and 8-15 B: 46 M ticks;
  - memset 0 B: 12 M ticks;
  - memmove 128-1023 B: 62 M ticks.
- Sites with a fixed size carry only 5% of the in-call ticks, so known-size expansion does not reach SQLite.
- Under 64 B the rule assumed a 2x ratio. That assumption supplies 78 M of SQLite's 116-142 M saved ticks, which is
  why the 0-63 B probe was added before deciding.
- The shim adds 24% to SQLite's run time (above the rule's 10%), so its share is given as a range.

**Staging error (mine).** `memstat-run` did not set `LD_LIBRARY_PATH` to the run directory, as the S15-09 `ab`
driver does. It now sets it.

Engineer note: gcc-knc-16.2.0-4, -O2 -march=knc, k1om glibc 2.21 from the toolchain sysroot, knc-twin 0.4.0
(profile card-7120-measured). Sources: `tools/s15_08/`. Staged jobs: `.work/_shared/S15-08/` (README.md, lead.sh).

## What runs today (read from the binaries)

- A known-size `__builtin_memcpy(d, s, 256)` at -O2 -march=knc is `movl $256,%edx; jmp memcpy`. A runtime-size
  memset is `jmp memset`. A dword copy loop is vectorized: an unpack/pack pair per 64 B, with prefetch 2 KiB (L2)
  and 1 KiB (L1) ahead.
- **k1om glibc `memcpy`** (`libc-2.21.so` 0x7f540) is the generic C word copy. It aligns the destination to 8 with
  a byte loop. If the source then has the same offset modulo 8, it runs 8 loads and 8 stores per 64 B, 21
  instructions in all (0x7f630-0x7f680), with no prefetch. Otherwise it runs a shift-and-merge loop, about 36
  instructions per 32 B (0x7f7b8-0x7f838). A byte loop handles the tail.
- **glibc `memset`** (0x7eea4): 12 ops build the 8-byte fill, then a byte loop to 8-byte alignment, then 8 stores
  plus 3 loop ops per 64 B (0x7eefa), then 8-byte stores, then a byte tail. S14-54 read the same code.
- **PLT call sites in the development units' binaries** (objdump; "const" means `mov $imm,%edx` just before the call):

| Unit | memcpy (const) | memset (const) | memmove (const) | Constant sizes seen |
|---|---|---|---|---|
| STREAM | 1 (1) | 1 (1) | 0 | memcpy and memset both 134,217,728 B (the Copy kernel and an init loop, after loop distribution) |
| zlib | 28 (1) | 6 (0) | 0 | 5952 |
| SQLite | 203 (12) | 127 (43) | 26 (1) | memset 136-144; memcpy 132-496, 32632, 32768 |
| MilkyWay | 57 (26) | 31 (18) | 4 (3) | memcpy 240-640, memset 240-384 |
| NPB-CG / NPB-MG | 4 / 0 | 7 / 2 | 0 | none constant |
| PB-heat-3d, Q1, Q2, Q6 | 0 | 0 | 0 | none |

PB-heat-3d's M4 "memcpy 8.16%" therefore comes from inside libc, probably stdio on the dump path. Neither
compiler expansion nor an interposed routine changes it.

## Existing profile evidence

All shares below are from the M4 serial SIGPROF profiles (`docs/research/m4-baseline.md`, S11-15). Those were
GCC-KNC builds of the M4 era, not -4.

| Unit | mem* evidence | Share p |
|---|---|---|
| STREAM | libc memcpy aligned helper | 36.26% of PCs, 2.846 s CPU. The Scale loop moves the same bytes in 0.896 s |
| PB-heat-3d | libc memcpy, 4 of 49 PCs | 8.16% (binomial 95% range about 2-20%), libc-internal (see above) |
| SQLite | unnamed libc PCs (12 of 173), which may include memcpy's unsized helpers | at most 6.94%, composition unknown |
| NPB-CG, PB-cholesky | libc memcpy | 0.17%, 0.24% |
| zlib | not in the leading rows (deflate_slow 34%, slide_hash 17%, inflate_fast 12%) | unknown. S15-09: `-finline-stringops` (an inline scalar loop in place of the calls) made zlib 10.3% slower, so its copies matter |
| WRF | PhiWeather (reported, wrf-input-2026-11-06.md): a 16-lane prefetching copy was 1.6-3.4x glibc | -2.5% WRF wall |
| EP, IS, MG, ludcmp, atax, jacobi-2d, gemm | no mem* row in the leading functions | small |
| Q1/Q2, Q4, Q6, MilkyWay | no profile | unknown |

## Model

```text
Region / fixed work: one call of memcpy/memset of n bytes. Profile share p per unit as in the table above.
  STREAM: p = 0.3626, plausible s = 2.5-3.5, Amdahl cap 1/(1-p) = 1.57x.
Hardware: 7120, full profile, one core, 1 and 4 threads per core.
Accounting unit: one 64-byte line copied or set. Time unit: TSC ticks (1.232 GHz, characterization_tsc_clock R).
  twin rows are core cycles.
Evidence date: 2026-11-19. Uncertainty: twin rows are static bounds. Memory rows rest on one M4 profile.
```

| Term | Formula | Inputs | Source | Value |
|---|---|---|---|---|
| glibc aligned copy, issue | static loop MII per 64 B | 21 instructions, 16 memory ops | libc 0x7f630-0x7f680 counted; twin `bounds --loop`, 1 and 4 ctx | 22 cycles/line per context (conditional bound) |
| glibc shift copy, issue | count/2-cycle interval | about 72 instructions per 64 B, shifts by %cl | libc 0x7f7b8-0x7f838 counted; thread_issue_interval V | about 72 or more cycles/line (E) |
| glibc memset, issue | count | 11 instructions per 64 B | libc 0x7eefa counted | 12-22 cycles/line (E) |
| glibc fixed cost | entry, alignment, jump table, exit | about 50 instructions for 64 B (destination 8-aligned) | counted | 60-100 cycles per call (E) |
| IMCI aligned copy with prefetch | static loop MII | 10 instructions (vmovaps load/store, 4 prefetches, 4 scalar) | twin `bounds --loop` | 10 cycles/line |
| IMCI unpack/pack copy | static loop MII | 8 instructions | twin `bounds --loop` | 8 cycles/line |
| L1 miss per line, no prefetch | dependent L2 load | l2_load_latency_idle | machine R | 24.4 ticks (1 thread), stalls the thread |
| glibc copy, from memory | STREAM Copy | 5.37 GB read+write in 2.846 s CPU | m4-baseline (R) | 83 ticks/line (1.89 GB/s) |
| vector loop, from memory | STREAM Scale, same traffic | 5.37 GB in 0.896 s | m4-baseline (R) | 26 ticks/line (6.0 GB/s) |
| per-core memory roof | measured core rate | about 5.8 GB/s per core (7120); 19.48 ticks/line load at 4 threads | docs/card-run.md; memory_effective_load_reciprocal_throughput R | conditional, about 21-26 ticks/line for a copy |
| store traffic | no-read stores skip the RFO read | card-wide normal 82.4, nr 110.8, ngo 204.5 GB/s | c1_completed_store_bandwidth R | NR store gain 1.3-2x at memory (E for one core) |

T_lb per line, one thread: L1-hot IMCI 8-10 cycles. Memory-resident IMCI is at the core's memory roof, about 21-26
ticks.
T_pred, glibc against IMCI, one thread, both buffers 64-aligned:

| Size (both buffers) | glibc copy, ticks/call | IMCI copy, ticks/call | Ratio | memset ratio |
|---|---|---|---|---|
| 64 B | 80-140 | 15-30 | 3-5x | 3-5x |
| 4 KiB (L1) | 1500-2800 | 600-900 | 2-3.5x | 2-4x |
| 64 KiB (L2) | 45-65 per line | 10-15 per line (prefetched) | 3-5x | 2-4x |
| 1 MiB (memory) | about 83 per line | about 26 per line (`a`), 20-26 (`nr`) | about 3x | 1.3-2x (`nr`) |
| m4/m3 offsets | 72+ per line (shift path) | `u` 8-12 (m4), `u8` 20-32 (m3) | 2-6x | n/a |

At 4 threads per core, glibc is issue-bound per thread, so the core's rate can rise up to 2x. IMCI at memory is
already near the roof, so the predicted memory-level ratio falls to about 1.5x. The L1 and L2 ratios stay at about
2-3x.

**Predicted program effect** (to be replaced by the profile):
- **STREAM:** a 3x faster copy (range 2.5-3.5x) on p = 0.363 gives STREAM time x0.75-0.80. That clears 5%.
- **SQLite:** at most 7% x (1 - 1/3) = at most 4.7%. Undecided.
- **zlib, MilkyWay:** unknown. Both have constant-size sites of a few hundred bytes, where the fixed glibc cost
  dominates.
- **WRF:** below 5% (reported -2.5%). Not profiled here: the shim is serial-only and WRF runs as 120 threads.
- **heat-3d:** libc-internal, so no lever.

## Staged card jobs (lead; `.work/_shared/S15-08/README.md` has every line)

- **Probe:** `python tools/card_run --benchmark --threads 4 --timeout 900 .work/_shared/S15-08/probe/memprobe`
  - Rows: glibc memcpy/memset against these IMCI loops: `u` (unpack/pack), `up` (the same with the vectorizer's
    prefetches), `a` (aligned vmovaps with prefetch, exclusive on the destination), `nr` (vmovnrngoaps and one
    fence), and `u8` (uint8 conversion, any byte offset).
  - Offsets: al (both aligned), m8, m4, m3 (source offset). Sizes 64 B to 1 MiB.
  - Threads: 1 and 4 on one core.
  - Each row checks one call against the expected bytes and 64 guard bytes.
  - Expected card time about 2 min (E).
- **Profiles:** 18 serial development units (STREAM, zlib, SQLite, PB atax/gemm/jacobi-2d/cholesky/ludcmp/heat-3d,
  NPB IS/MG/CG/EP, Q1, Q2, Q4, Q6, MilkyWay 400-body), each run through `memstat-run`.
  - `memstat-run` preloads `libmemstat.so`, which wraps memcpy, memmove, memset, mempcpy and bzero (PLT calls only).
  - Per function it prints calls, bytes and ticks by power-of-two size class, the 64-B alignment counts, the 24
    hottest call sites with their size range (min = max marks a fixed size), and the executable mappings.
  - Plain run time adds up to about 370 s. Staging adds about 15-20 s a job. Expected card time is about 15 min.
  - Held out, never built: bzip2, Q3, Q5, PB-adi, PB-durbin. HPCG was left out at about 10 min a launch.
- **All jobs:** `bash .work/_shared/S15-08/lead.sh`. It is resumable and writes captures to
  `.work/_shared/S15-08/out/`.

## Decision rule (fixed before the card run)

1. **Per unit.** The predicted saving is
   `sum over size classes of in-call ticks x (1 - t_IMCI/t_glibc)`, divided by
   `total_ticks - calls x rdtsc_pair_min`.
   - t_IMCI and t_glibc are the probe's 1-thread ticks per call at the same size and offset.
   - Use the best IMCI row whose check is ok.
   - Interpolate in log2 size. Below 64 B, use the 64 B ratio capped at 2x.
   - If the shim run is more than 10% longer than the plain run time above, report the unit's share as a range,
     not a point.
2. **Gate.** Phase 2 starts only if the predicted saving is at least 5% on at least two development units.
   Otherwise this ticket closes as a measured no-go, with the profile kept in this note.
3. **Which phase 2.**
   - **Known-size expansion (cpymem/setmem with masked tails, size limit).** Chosen if most of the saving sits in
     sites with min = max at or below the limit (the limit comes from the probe's crossover).
   - **Runtime routine with a documented link path.** Chosen if the saving is in runtime-size calls of 4 KiB or more.
   - **No library call at all.** STREAM's single constant 128 MiB copy is a vectorizable loop that loop distribution
     turned into a memcpy call. Keeping it a vector loop, or expanding large known sizes into the `a`/`nr` loop,
     reaches it without a library. That is a third option for the lead.
4. **Probe sanity.** Any `check=FAIL` row is excluded and reported. If IMCI is not at least 1.5x glibc at a size
   at 1 thread, no IMCI path is proposed for that size.

## Proposed ticket (lead to file): keep large copy loops vectorized on KNC instead of calling memcpy

**Gap.** STREAM's Copy kernel (`c[j] = a[j]`, 128 MiB, constant trip count) is a vectorizable loop. At -O2
-march=knc, loop distribution (`-ftree-loop-distribute-patterns`) turns it into one memcpy call. The k1om glibc
memcpy is a scalar 8-byte copy with no prefetch. In S15-08 it took 33% of STREAM's ticks (memstat, card
2026-11-19). The vectorizer's own loop for the same copy is 2.6x glibc at 1 MiB and 4.4x at 64 KiB (memprobe row
`up`). STREAM's 128 MiB init fill becomes a memset the same way: glibc takes 740 k ticks per MiB, the
exclusive-prefetch vector fill 322 k.

**Change.** For `TARGET_KNC` only, stop loop distribution from replacing a copy loop (and, if measured
equally, a fill loop) with a library call when the loop would otherwise vectorize. A small known size stays a
pattern call, or stays inline as today. The threshold comes from memprobe's crossover: the vectorizer's loop already
wins from 64 B (31 against 122 ticks), so the expected rule is "always keep the loop". Check S14-54's short-clear
note and WRF's 110 zeroing loops before changing fills, and decide fills on a card A/B.

**Acceptance.**
- Red-then-green T1: a `c[j] = a[j]` loop at -O2 -march=knc emits the vector loop, not `call memcpy`.
- x86 identical (ADR-0006).
- Card A/B on STREAM: Copy region predicted 2.3-2.6x, STREAM run x0.78-0.82.
- A no-regression A/B on zlib, SQLite and NPB-MG.
- ICE sweeps.

**Not this ticket.** A KNC memcpy/memset routine or known-size cpymem expansion. S15-08 measured both below the
gate.
