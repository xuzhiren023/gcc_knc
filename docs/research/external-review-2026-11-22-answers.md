# Answers to questions-1 (tech lead, 2026-11-22)

Each answer was drafted from the repository and then fact-checked against the cited files. Where the repo has no evidence, the answer says so.

## 1. Historical knc-boinc N-body timings and AVX-512 hardware

## Short answer
The two arms ran on different hardware with different builds. The x86 18.0 s was measured on the old **laptop** (6 cores / 12 threads). Neither repo records its CPU model. It was not the Z840, and no x86 build in the comparison used AVX or AVX-512. The card's 23.7 s and the x86's 18.0 s used the same input (`large`), but they **differ in options, -O level, compiler and timer**: different tree/walk options, O2 against O3, GCC-KNC against Cygwin GCC, and the app's phase timer against process wall time. Neither raw receipt is in git (`runs/` and `build/` are gitignored). The S8-09 run and build folders were also not copied to the Z840. Only summaries remain.

## Where the line comes from
- gcc_knc `CURRENT_STATE.md:178-181`: the lead's copy of knc-boinc's window 14 note.
- Source: `../knc-boinc/STATUS.md:329-334` (window 14, 2026-11-17 04:49-05:09Z, 16 jobs, all bit-identical, "S8-07 pool 23.72/9.91/12.69 (best)"). It was committed as knc-boinc `fb9d660`.
- The x86 and stock figures come from `../knc-boinc/docs/research/s8-integration-model.md:202-218`, with the table at :211-215.

## x86 arm (18.0 s)
- **Hardware:** the files say "laptop six cores, 12 threads" (`s8-integration-model.md:7`; `work/tickets/S8-09.md:10`). gcc_knc records the laptop as "12 logical cores, 16 GB RAM" (`CURRENT_STATE.md:291`). The CPU model is not recorded.
- **Not isolated:** "ambient laptop activity was not controlled" (`s8-integration-model.md:204-205`). The five binaries ran one after another, after the heavy validation jobs.
- **Threads:**
  - Settings: `OMP_NUM_THREADS=12` and `OMP_DYNAMIC=FALSE` (`scripts/s8_integration.py:69`; 12 threads at `scripts/s8_sequential_bench.py:26`).
  - No `OMP_PROC_BIND`, `OMP_PLACES` or affinity is set in either script.
- **Timed scope:** whole-process wall time, measured with `time.monotonic()` around `subprocess.run` (`s8_integration.py:71-74`). It includes process start, Lua setup and output I/O.
- **Builds** (large / core-small, in seconds):
  - portable-scalar 18.000 / 33.219
  - native-sse-scalar 17.969 / 34.921
  - native-sse-vector 22.141 / 34.547
  - portable-vector 22.984 / 35.156
  - stock-196 23.078 / 149.344
  - The file's own "observed minima" is 17.969 s for large (:217-218).
- **portable-scalar build:**
  - Path: `build/s8-09/x86-final/milkyway_nbody.exe` (`s8_sequential_bench.py:16`).
  - Compiler: Cygwin GCC (`mk/Makefile:4,17`). That toolchain reports `gcc (GCC) 14.4.0` today.
  - Flags: `-O3 -g -fopenmp -fno-strict-aliasing -ffp-contract=off -fno-math-errno`, with no -march (`mk/sources.mk:55-56` plus `OPTFLAGS=-O3` from `config/s8-09.env`).
  - Options: `TREE_VARIANT=2 WALK_LAYOUT=1 PARALLEL_QUAD=1 STATIC_INTEGRATE=1 VECTOR_GRAVITY=0 FORCE_CHUNK=4`. This is the S8-09 integrated build, knc-boinc commit `fb594c6`, with MilkyWay 1.96 pinned at `1e640779` (`docs/PLAN.md:38`).
- **native-sse-scalar build:** `-O3 -march=native -mtune=native -mno-avx -mno-avx2 -mno-avx512f -mno-fma` (`scripts/s8_host_bench.sh:10`).
- **Stock 23.1 s:** the stock 1.96 x86 executable on the same laptop (23.078 s), not on the card.

## Card arm (23.7 s)
- **Hardware:** Xeon Phi 7120, 240 threads (`card-launch.sh OMP_NUM_THREADS=240`, `s8_integration.py:292`), with no binding set.
  - MPSS 3.7.1 at the time: the card was re-imaged to 3.8.6 on 2026-11-18, and the note says "was 3.7.1" (`CURRENT_STATE.md:7`).
  - ECC was on. The card has run with ECC off since 2026-11-20 15:03 EST (`CURRENT_STATE.md:521`).
  - Turbo state for window 14 is not recorded. The S8-09 model assumes 1.238 GHz (`s8-integration-model.md:7`), which is an assumption, not a reading.
- **Build:** "S8-07 pool tree, `TREE_VARIANT=2`, parallel quadrature, static integrator, scalar force, chunk 4, O2" (`knc-boinc/work/tickets/S9-01.md:7-8`).
  - Walk layout was off. This is inferred: the pool+layout build is listed separately in `STATUS.md:332`.
  - Compiler: gcc-knc-16.2.0 (`mk/Makefile:8`). The exact knc revision is not stated.
- **Timed scope:** the app's own `PHASE whole_run` timer (whole / tree / force), not process wall time. This is how `s8_integration.py:216-218` reads card results.
- **Not like-for-like:** the build with the x86 options (pool + walk layout) ran 30.61 s on the card in the same window (`STATUS.md:332`).

## Modern AVX-512 machine
- The repos record none.
  - The current host is an HP Z840 with 2x E5-2690 v3 (Haswell-EP, AVX2/FMA, no AVX-512) and DDR4-2133 ECC RDIMMs (`work/tickets/S12-11.md:24-25`; `CURRENT_STATE.md:143`).
  - Its DIMM population is still an open check. Only HP placement guidance and a "read BIOS/dmidecode" item exist (`docs/research/host-phi-workstation.md:44-48,222`).
- Every "-mavx512f" in gcc_knc is compile-only:
  - an x86 assembly identity check (`CURRENT_STATE.md:492`)
  - S0-07's corpus coverage: "a host proxy only ... nothing was run" (`CURRENT_STATE.md:290`).
- The repos contain no x86 run timings of corpus programs.
- knc-boinc's own x86 baselines are "Pending" and must be re-measured "on this host" (`knc-boinc/STATUS.md:59-62`; `docs/benchmarks.md:63-65`).
- For your plan: keep 18.0 s as a separate laptop datum. The repos have no w7-2595X or other AVX-512 timings.

## 2. Panel rows, inputs and current identity

**There is no frozen row list for S15-90 yet, and no small/large input pairs.** S15-90 is `state: ready` with no work done (work/tickets/S15-90.md:4). ADR-0017 requires "at least one small and one large frozen input" per unit (docs/adr/0017-whole-card-metric.md:33-34). No machine-readable panel table exists. S15-83 `collect` has not been run on the captures: the heading of .work/_shared/S15-83/detail.md:1 still says "none run".

**Compiler and runtime identity**
- Every capture below was built with prefix `.work/_shared/gcc-knc-16.2.0-5`. Its VERSION file says: knc 975d3a900ea, slot 3 build, installed 2026-11-19 EST. The prefix is set in tools/s15_77.py:238 (used by s15_83 through `S.build_m5`) and tools/s15_63.py:40.
- 975d3a900ea is the S15-20 merge (libgomp keeps surplus threads parked). It does not include the S15-86 libgomp fix (3b4c6ad195b).
- The knc head is 17fecb616db ("Merge S15-86"), 26 commits ahead of the prefix. No prefix is installed for it: only -5 has a VERSION file.
- Slot 1 (.work/_shared/gcc) is checked out, detached, at the S15-87 commit 93ac3be0504, which is not merged into knc. With it, `-mphinix` implies `-fopenmp`.
- **Pre-S15-91/92 anchor:** the S15-83 data was built with 16.2.0-5. The latest merged code is 17fecb616db, but it has no installed build.

**S15-83 arms and card state**
- Arms (s15/S15-83:tools/s15_83.py:19-33): ser = `-O3 -march=knc -g`. parN = `-O3 -march=knc -ftree-parallelize-loops=N` with N = 60, 120 or 240 (plus `-fopt-info-loop-optimized`, which only reports). graN = parN plus `-floop-parallelize-all`.
- Captures were written 2026-11-22 from 11:40 EST (file times), on mpss 3.8.6. **MilkyWay-Nbody.txt was still being written when I checked:** it was last modified at 15:45 and I checked at 15:47 EST. The other 24 files run from 11:40 to 15:14.
- The card was ECC off and Turbo off (detail.md:78; CURRENT_STATE.md:519-520). Every launch logs a maximum frequency of 1238094 kHz.
- The logged OMP_NUM_THREADS, OMP_PROC_BIND, OMP_DYNAMIC and GOMP_CPU_AFFINITY were all unset. OMP_PLACES is not logged. The ser launches log affinity 1-240. Every par/gra launch logs affinity 1-4, which is presumably the master thread's place under libgomp's default.
- 25 files exist in .work/_shared/S15-83/card/out/. MilkyWay-Nbody.txt has no `S15J end` line yet. Its sampled pass has finished for every arm, including gra120 and gra240, and the timed launches are still running.

**How I computed the table**
- 1w = the fastest exit-0 serial launch.
- best = the fastest arm whose launches all exited 0 and whose printed output matched serial after filtering. Only one launch per arm (the sampled one) prints output.
- Before comparing I removed these lines: CORPUS_ENV environment and memory-map lines, timing and rate lines, bare elapsed-time numbers (clox), NPB's `CFLAGS`/`FFLAGS` echo line (it always differs by arm), and MilkyWay's clock-time prefixes. That is my own filter, not `collect`'s. I did not check PolyBench or STREAM arrays.

| row | M5 role | OpenMP in source (built without -fopenmp) | S15-83 input | 1w s (n) | best exact arm, s | x | not exact / failed |
|---|---|---|---|---|---|---|---|
| spectral-norm | S15-63 prog | no | n=1000 | 2.138 (3) | par60 0.143 | 14.90 | - |
| spectral-norm-100 | small | no | n=100 | 0.026 (1) | par240 0.052 | 0.50 | - |
| nbody / nbody-1000 | S15-63 | no | default / 1000 | 2.090 (3) / 0.007 (1) | par240 2.116 / gra240 0.033 | 0.99 / 0.21 | - |
| fannkuch-redux / -7 | S15-63 | no | default / 7 | 2.175 (3) / 0.007 (1) | par240 2.199 / par120 0.034 | 0.99 / 0.20 | - |
| clox (9 benches) | S15-63 | no | lox benches | 3.048-53.170 (3 each) | - | 0.99-1.01 | - |
| clox-tests | S15-63 | no | test suite | 1.292 (1) | par60 7.616 | 0.17 | - |
| bullet | S15-63 | no | default | 63.574 (3) | par240 63.440 | 1.00 | - |
| tramp3d-v4 | S15-63 | no | default | 2.532 (3) | par240 2.562 | 0.99 | - |
| STREAM | M5 dev | yes | M5 frozen | 9.359 (3) | par60 4.775 | 1.96 | - |
| NPB-CG | M5 dev | yes | M5 | 27.890 (3) | par60 28.153 | 0.99 | par120's sampled launch was killed (signal 9, timeout=1), so its output is unverified |
| NPB-EP | M5 dev | yes | M5 | 100.271 (3) | par60 100.307 | 1.00 | - |
| NPB-IS | M5 dev | yes | M5 | 11.379 (3) | par60 11.422 | 1.00 | - |
| NPB-MG | M5 dev | yes | M5 | 21.256 (3) | par60 21.353 | 1.00 | gra60/120/240 change "Error is" (0.1977e-12 becomes 0.2008e-12): a real difference |
| HPCG | M5 dev | yes (built with HPCG_NO_OPENMP) | M5 | 709.935 (1) | par60 700.129 | 1.01 | - |
| PB-atax / cholesky / gemm | M5 dev | no (only utilities/polybench.c has a pragma) | M5 | 0.480 / 11.739 / 0.904 | par60 0.354 / gra240 10.339 / gra60 0.913 | 1.36 / 1.14 / 0.99 | - |
| PB-heat-3d / ludcmp | M5 dev | no | M5 | 0.391 / 17.797 | gra60 0.418 / gra60 15.873 | 0.93 / 1.12 | heat-3d has no par arms |
| PB-jacobi-2d, Q6 | M5 dev | no | M5 | 0.699 / 0.004 | serial only (`--threads 1`) | - | - |
| Q1 / Q2 / Q4 | M5 dev | no | M5 | 0.022 / 9.794 / 0.045 | par240 0.049 / par60 7.358 / gra240 0.073 | 0.45 / 1.33 / 0.62 | - |
| SQLite / zlib | M5 dev | no | M5 | 1.800 / 1.233 | gra240 1.759 / gra60 1.200 | 1.02 / 1.03 | - |
| MilkyWay-Nbody | M5 dev | OpenMP build is a labelled side track (docs/adr/0016-m5-definition.md:27-28) | core-small | 153.238 (1 so far) | so far gra120 153.229 | 1.00 | capture still running; numbers will change |
| WRF, LLM GEMV unit | M5 dev | WRF: `-fopenmp` commented out in tools/corpus/wrf-arch.entry:7-8 | - | no capture | - | - | missing rows |

**Notes on the table**
- The ADR's figures for spectral-norm (2.138 s and 0.147 s, 14.5x; ADR-0017:11-12) are the serial minimum and the par60 median of 0.143, 0.150 and 0.147 s.
- **Rows whose source has OpenMP but builds with plain flags:** STREAM, NPB-CG/EP/MG/IS and HPCG (tools/corpus.py:54). The M5 primary build removes `-fopenmp` (tools/corpus.py:543-546; tools/corpus/README.md:34-35). No S15-83 build log or build directory contains `-fopenmp`. So these rows run serially today, apart from what autopar takes, and they become threaded once S15-87 makes `-mphinix` imply `-fopenmp`.
- No captured row is threaded by OpenMP with plain flags today.

**Latest development-unit baseline: S15-77, before the S15-86 fix**
- It ran on the card serially on one core, ECC off and Turbo off, and ended 2026-11-21 00:11 EST (docs/research/s15-77-fast-math.md:1).
- It covers 19 M5 development units and the 6 S15-63 programs (25 in all), built with the -5 prefix, against GCC 5.1.1 `-O2`.
- Speedup of the exact arms over GCC 5.1.1 `-O2` (`-O3` / `-mphinix`): median 1.149 / 1.144, geomean 1.498 / 1.493. These are over the 22 programs where every fast-math arm passes, not all 25: clox, Q2 and MilkyWay are excluded (s15-77-fast-math.md:5-11; collect.txt:156,159).
- The per-unit table is .work/_shared/S15-77/collect.txt.
- S15-77 has no WRF and no LLM GEMV unit. The held-out units, never in the panel, are bzip2, Q3, Q5, PB-adi, PB-durbin and FFTW (work/tickets/S15-90.md:21).
- The repo has no CPU-seconds, peak-memory or chosen-worker-count data for any row. card_run records `memory_mb: null` in the S15-83 captures.

## 3. Temporal-blocking bound for the five-point stencil

## Bound: 2-D FP64 5-point stencil, 4096², 64 steps, full sweep vs T=4/8 overlapped tiles (256x16 core)

**Existing evidence.** No repo experiment has tested overlapped or halo temporal blocking at T=4 or T=8, and none has ruled this shape out. The closest evidence:
- **S15-10 (`docs/research/s15-10-loop-nests.md:10-12,75-76,89-90`).** PolyBench jacobi-2d with skewed fusion (one thread, 7120 card) measured **1.391x**, 0.566 -> 0.407 s. Counted traffic fell from 12 to 8 MiB per sweep pair, and the fused version was still 1.9x its memory T_lb of 0.21 s. Heat-3d gained **1.063x** and was "not memory bound". The note does not record ECC or turbo state.
- **S15-15 (`docs/research/s15-15-graphite.md:16,26-30`).** Graphite produced no fusion anywhere. With restrict, graphite's jacobi ran **11.6x slower** (0.567 -> 6.60 s). The vectorizer did not recognise graphite's subscripts as unit stride ("not suitable for gather load"), so the loops stopped vectorizing. This is a compiler no-go, not a verdict on temporal blocking.
- **S15-56 (`work/tickets/S15-56.md:15-17,26-31`, state `ready`).** The kernel is i54_stencil5, a 1-D 5-tap double stencil on aligned rows (`docs/research/s15-51-icc-inference.md:126`). A hand count gives 19 vector issues per 8 outputs before valignd realignment and 16 after. The ticket says knc-twin 0.4 rejects `valignd`. I reran `knc_twin.py capabilities` and confirmed it: there is no valignd entry. vloadunpacklpd/hpd, vaddpd, vmovnrngoapd and vprefetch0/1 are all listed.
- **No twin run or card run.** The repo has no compiled kernel for this stencil, so everything below is analytical.

**Measured inputs [R].**
- **Memory: S11-06 sweep 2, 2026-11-12, boot da3144f1 (`docs/research/knc-machine.yaml:372-381`; `docs/research/knc-memory-bandwidth.md:451-459,556-563`).** Copy **163.90**, triad 168.23 and read 186.14 GB/s. Each is its class's best configuration: read at 120 threads, the others at 60. The rates exclude RFO and ECC traffic. The run predates the 2026-11-20 ECC change. The repo's ECC-on record of the system is `knc-bandwidth-moonshot.md:39`. Turbo state is not recorded.
- **Logical stencil rate.** The logical stencil rate is **326.22** GB/s (`knc-machine.yaml:394-403`). That kernel is a 1-D FP32 3-tap with taps one cache line apart (k±16 floats). It counts 3 reads + 1 write (`tests/bench/membw/membw.c:337,1080`). The bandwidth note puts its compulsory traffic at about 2 of the 4 logical accesses (`knc-memory-bandwidth.md:77`), which is about 163 GB/s, the same as copy.
- **Card now (`CURRENT_STATE.md:519-521`).** Since 2026-11-20 15:03 EST the card runs ECC off and Turbo off at 1.238 GHz. S15-34 measured full-card read -1.5 to -1.9% and write +2.3% with ECC off. That comparison is confounded: the ECC-off runs were at base clock, while the ECC-on references ran with Turbo on. The clock-corrected estimate is about +1.4% read and +5.7% write. That is an estimate, not a measurement.
- **Core.** vaddpd.rt is 2.08 ticks at 1 thread, 2.07 per thread at 2 and 4.19 at 4, about 1.05 per core (`knc-characterization.md:125-126`). One context issues at most one bundle every 2 cycles (`knc-machine.yaml:90-99`). A vloadunpack pair costs twice a plain vector op: 4.09 at 1 thread, 8.14 at 4 (`knc-characterization.md:33-34`). L2 effective load is **5.96** ticks per line per core, measured at four threads (`knc-machine.yaml:350-359`).
- **Caches and TLB.** L1 is 32 KiB and L2 is 512 KiB per core, shared by its threads (`knc-machine.yaml:243-263`). The DTLB holds 64 x 4 KiB pages, a 256 KiB reach [E] (`knc-machine.yaml:265-285`). Beyond 64 pages a load costs about 29 extra ticks at one thread. Sibling threads hide part of that at 4 threads, and 2 MB pages remove the limit (`knc-characterization.md:274-279`). The L2 hardware prefetcher tracks 16 streams per core, within small pages (`knc-machine.yaml:480-489`).

**Full sweep [E, traffic counted].**
- Each grid is 128 MiB.
- Useful traffic is a read of a plus a write of b, 16 B per point or 268.4 MB per step. This assumes NGO stores and that three rows of a (96 KiB) stay in L2.
- Normal stores add an RFO, giving 402.7 MB per step. Logical traffic is 48 B per point.
- Memory term: 268.4 MB / 163.9 GB/s = **1.64 ms/step**, or **105 ms** for 64 steps. This is a conditional empirical roof; the 160-186 GB/s range gives 1.44-1.68 ms.
- Issue count per 8 points, on 60 cores at 1.238 GHz:
  - 4 vaddpd, with the centre and y±1 loads folded in as aligned operands.
  - x±1 built from 2 unpack pairs (4 issues), or from 1 load + 2 valignd.
  - 1 NGO store and 3 vprefetch0.
  - That is about 11-15 issues, or 1.4-1.9 cycles per point per core.
- Issue term: **0.31-0.42 ms/step** at 2 or more threads per core, 0.62-0.85 ms at 1 thread per core. The full sweep is therefore memory-bound by about 2-5x.

**Overlapped tiles.**
- 4096 tiles of 256x16 final points. The read region is (256+2T)x(16+2T), rounded up to whole cache lines.
- Each tile uses two private ping-pong layers and publishes its final core to b with NGO stores.

| | T=4 | T=8 |
|---|---|---|
| Input region (line-rounded) | 272x24, 51 KiB | 272x32, 68 KiB |
| Private layers, 1 / 2 workers per core | 99 / 198 KiB (2 x 264x24 x 8 B) | 136 / 272 KiB |
| L2 share at 1 / 2 workers per core; size at 4 workers per core | 19% / 39%; 396 KiB | 27% / 53%; 544 KiB, exceeds 512 KiB |
| Points computed / useful (overlap work) | 19,704 / 16,384 = **1.203** | 48,560 / 32,768 = **1.482** |
| Memory traffic per point-step | 5.19 B (3.08x less) | 3.13 B (5.12x less) |
| Memory term per step | 0.53 ms | 0.32 ms |
| Issue term per step, 2+ threads per core | 0.37-0.51 ms | 0.46-0.63 ms |
| L2<->L1 term per step (~2 lines per 8 points per layer x 5.96 ticks) | 0.41 ms | 0.50 ms |
| **T_lb per step / bound speedup, 2+ threads per core** | 0.53 ms / **≤3.1x** (memory) | 0.50-0.63 ms / **≤2.6-3.3x** (issue or L2) |
| Same at 1 thread per core (issue x2) | 0.75-1.02 ms / ≤1.6-2.2x | 0.92-1.26 ms / ≤1.3-1.8x |

**Reading the table.**
- T=8 cuts memory traffic further, but its 48% redundant work makes issue or L2 the limit, which cancels the gain. T=4 at 2+ threads per core is roughly balanced between memory and issue. A layer (51-68 KiB) does not fit in L1, so each layer streams from L2.
- If issue and L2 time add instead of overlapping, the result is about 1.8-2.1x at T=4 and 1.5-1.7x at T=8. That is a prediction, not a bound.
- **DTLB.** With 4 KiB pages, one tile touches about 65-105 pages at T=4 and 82-130 at T=8, against 64 entries per core. Use 2 MB pages, or count about 29 ticks per extra page. The cost is unknown. At T=4 it ranges from about 3% of a tile at T_lb, if each extra page misses only once, to about 20-30%, if every page misses again in every layer [E].
- **Prefetch.** A tile reads 24-32 short row segments of 2.1 KiB each, 32 KiB apart. That is more than the 16 hardware stream trackers, so software prefetch is needed. Nothing has measured bandwidth for this access pattern. Using the 163.9 GB/s copy rate for it is the largest uncertainty.

**Unsupported or unmeasured.**
- valignd in the twin, and valignd on the card in this pattern.
- The bandwidth of many short row bursts.
- The cost of L2 writebacks of the private layers. I used the load rate as a proxy [E].
- The memory roof was measured with ECC on, and Turbo state was not recorded. The issue terms use today's 1.238 GHz clock.
- Boundary handling: tiles at the grid edge need masked forms.
- Exactness: each point keeps its addition order and the redundant halo points are recomputed identically, so the result should be bit-exact. No test checks this yet.

## 4. Evidence on array forwarding and compact shadow layouts

**Short answer: the repo has no native evidence and no planned path for either candidate as stated.** It has nearby probes, and most of them are no-go. Card state: S15-10, S15-15 and knc-boinc S8-08 all ran before the 2026-11-20 ECC-off boot, and their files do not say whether ECC or Turbo was on. ECC has been off since 2026-11-20 15:03 EST (`docs/research/bandwidth-p9-batch.md:10-11`).

**(a) Forwarding a dead private temporary array between loop stages**
- No probe forwards a dead temporary tile by tile. No probe has several consumers, and none weighs spilling or recomputing against traffic. Searches for temporary array, producer/consumer, recompute and materialize found nothing relevant. "Contraction" hits are all about FP contraction.
- Closest probe, S15-10: hand-fused jacobi-2d sweeps on the card, 1 thread. The lead reported the results on 2026-11-18 at 20:58 EST (`work/tickets/S15-10.md:34,36`). Result: 0.566 -> 0.407 s, 1.391x, which is jacobi-2d +29% with p 0.809 (`docs/research/s15-10-loop-nests.md:89`). The model gives memory per step of 12 -> 8 MiB, but this was not measured (`:43`). Both arrays are ordinary program arrays, not a dead temporary. heat-3d gave 1.063x, +3.9% with p 0.633 (`:90`).
- S15-10 verdict for distribution/fusion: **no-go**. Only one program cleared the 5% gate, GCC has no fusion pass, and skewed fusion needs Graphite (`s15-10-loop-nests.md:109`; approved at `S15-10.md:40`).
- Fusion found illegal: atax, where the reduction must finish `tmp[i]` before the update uses it (`s15-10-loop-nests.md:36`). GCC's only distribution event turns zeroing loops into memset (`:4-5`).
- S15-15 (Graphite): **no-go**. Without restrict it left the PolyBench-style nests untouched, and it produced none of the expected gains (jacobi fusion, gemm tiling). With restrict it transformed some nests, which then lost vectorization because the vectorizer sees gathers:
  - atax: 0.134 -> 0.517 s, 3.9x slower.
  - jacobi (unfused): 0.567 -> 6.60 s, 11.6x slower.
  - gemm: timed out.
  - Sources: `docs/research/s15-15-graphite.md:7-8,15-16,26-31` and `work/tickets/S15-15.md:54`.
- S15-37 / P9 (batch reads and writes in registers, no temporary in memory): **NO-GO by bound, no card run**. Copy and triad already run within 4% of the measured read/write limits, so the best case is +3.7% copy and +1.1% triad (`work/tickets/S15-37.md:42,46`; `bandwidth-p9-batch.md:6`).
- Open work: S15-92 (state doing) studies checked interchange plus a register tile on ludcmp, cholesky and one independent panel update. It reports setup and solve separately (`work/tickets/S15-92.md:4,33`). It does not cover array contraction. S15-35 (GEMV) is a draft moved to the llm-edition backlog, so it is not a path here (`work/tickets/S15-35.md`, last note).

**(b) Compact shadow layout with 32-bit offsets for a read-only pointer-rich structure**
- No pointer-compression, 32-bit-offset or shadow-layout probe exists. The only "32-bit offset" hits are about the gather index type (`docs/research/knc-gather-reduce.md:289,302`). The external review lists this idea only inside hypothesis 5: pack hot fields if escape analysis proves the layout private, or else build a temporary read-only side array and charge its construction (`docs/research/external-review-2026-11-22.md:136-142`).
- knc-boinc S8-08: walk-order layout copy plus hand vprefetch0, window 14, 2026-11-17, 240 threads, bit-identical. Force time went 12.98 -> 20.51 s scalar (+58%) and 12.79 -> 19.95 s vector (+56%), so it was **slower**. The force timer includes the copy, remap and scatter, so the layout effect is not separated (`work/tickets/S14-48.md:44`; `CURRENT_STATE.md:181`).
- In-place prefetch with no copy (window 8, WALK_PREFETCH): force 12.82 vs 12.71 s (+0.9%), null (`docs/research/s14-48-tree-walk.md:161,171-173`). knc-boinc's WALK_PREFETCH, HOT, ORDER and HUGEPAGES builds were all null or negative (`S14-48.md:50`).
- Reason (S14-48): the walk (nbGravity) is 3.05 s of 12.43 s active force-loop time per thread, about 25% (`s14-48-tree-walk.md:15,42`). The walk runs near the shared x87 unit floor, so at 4 threads per core the hint can gain at most 1.1x (`:161`). This assumes the sibling threads load the x87 unit as hard as the walk does. A residual of 1.2-1.9x is unsettled (`:190`). Final verdict: no compiler path (`S14-48.md:60`).
- Layout detail: the `More` field sits at offset 72 in a 96-byte body, and the hot layout moves it to 128 (`s14-48-tree-walk.md:139-140`).
- Whole-program shares:
  - Walk: at most 59.5% of the step phase (knc-boinc S13-10). The M5 core-small unit is not measured (`docs/research/s15-04-x87-census.md:86-87`).
  - Force map with the packet walk on, card 2026-11-18 14:58-15:13 EST, 240 threads. At -O3 it is 5.320 s of 9.516 s post-setup, which I compute as 55.9%. At -O2 it is 6.603 of 10.778 s, 61.3% (`CURRENT_STATE.md:7`). This is the share of the whole force map, not of the walk alone.
  - S15-04: the reachable x87 code fixes are worth 1.3-2.2% of the whole program, and 11.4% even at the unreachable ceiling (`s15-04-x87-census.md:91-95`).
- Generic pointer chase (S15-27 runs): the next-node hint gives 1.80x when per-node work is close to the miss latency and 1.03x with no work (`s14-48-tree-walk.md:167-168`). A sibling helper thread does not beat in-thread prefetch on pointer chases. The engineer reported them equal, and the lead's approval calls it a loss (`work/tickets/S15-27.md:42,44`).

**Whole-program share left after setup and materialization**
- Only S8-08 charged its copy (materialization), and the force phase was +56-58% slower. No probe reports the share left once both setup and materialization are counted.
- S15-10 counted setup as zero ("init code, no gate credit"). Its 6.19x input-build gain was excluded (`s15-10-loop-nests.md:38,88`). S15-92 now times setup separately and counts it in the whole-program result (`S15-92.md:18,33`).

**Prior no-go tests not to repeat**
1. Fusing stencil sweeps: only one program clears 5% (S15-10).
2. Graphite `-floop-nest-optimize` on KNC: loses vectorization (S15-15).
3. Register-batched copy/triad: bound under 5% (S15-37).
4. Walk-order layout copy plus hand prefetch: force phase +56-58% (knc-boinc S8-08).
5. In-place next-node prefetch: null; and HOT/ORDER/HUGEPAGES layouts: null or negative (S14-48).
6. Scalar double in vector lane 0 for the tree build: 1.20x modeled against a 1.5x gate (`STATUS.md:170`).
7. Sibling prefetch-helper thread on pointer chases: no gain over in-thread prefetch (S15-27).
