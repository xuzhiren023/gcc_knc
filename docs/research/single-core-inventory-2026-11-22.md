# GCC-KNC single-core work: inventory for round 3 (tech lead, 2026-11-22)

Drafted from the repository and fact-checked against the cited files.

## A. In-order core facts that limit one thread on KNC (7120, as the repo records them)

Units are TSC ticks per op per thread. The TSC runs at about 1232 MHz and the core at 1238 MHz, so ticks and core cycles agree within 0.5% (docs/research/knc-characterization.md:10-14).

**Issue and pairing**
- One thread issues at most every other cycle (`thread_issue_interval: 2` core cycles per bundle). The core issues 1 bundle per cycle (docs/research/knc-machine.yaml:90-110; ADR-0009:20).
- Vector op: 2.08 per op at 1 thread. At 2 threads it is 2.07 per thread, which is the core limit of one vector op per cycle (knc-characterization.md:17-19).
- Integer MAC: `vpmadd231d` costs 2.07 at 1 thread (from S8-07) and 1.038 per core at 2 threads per core. The int32 MAC ceiling is 7.7 per tick at 1 thread and 15.2 at 4, so a single thread reaches half of the core's vector rate. A dot product also needs an issue slot for its other load, which halves its bound again (knc-machine.yaml:691-722, S15-67).
- U/V pairing:
  - A vector op paired with a scalar op costs 2.08 per pair at 1 thread.
  - The one vector+vector pair tested did not pair (4.09).
  - Scalar integer and mask ops pair with each other: 1.07 per op, latency 2 (knc-characterization.md:26-31; table :169-171).
  - "U-only for vectors" is the project's conservative model only. Per R02 p.34/p.56, some stores, packstores and mask ops can use the V pipe (ADR-0009 amendment 3 point 1, :118-122).
- AGI (address-generation interlock): a load right after its address register is written costs 3.11 instead of about 2.1. With gaps of 1-4 instructions it costs 4.15/6.16/8.18/10.19. At 4 threads the interlock is hidden (4.26) (knc-characterization.md:43-46, :172-176; knc-machine.yaml:211-231).
- Scalar `imul` costs about 9.06-9.08 ticks/op, both on one dependent chain and on 8 independent chains, so it is not pipelined (docs/research/s12-21-phase1.md:187-196). The KNC cost table now prices it at 10 instead of 3 (TI 20 instead of 6) (work/tickets/S12-21.md:87, :107).

**Vector latency** (knc-characterization.md:19-25; knc-machine.yaml:134-154)
- 4 cycles: add, mul, FMA, integer, logic, int/float conversion (`vaddps.lat` 4.02).
- 6 cycles: permute, swizzle, `vrcp23ps` (6.04).
- 7 cycles: double-to-int (7.04).
- Memory-operand forms (masked load/store, up/down convert, spill-reload) have latency 12 at 1 thread and 13 at 4. A spill-reload pair costs 5.09 in throughput at 1 thread (:32-36; `spill_reload.lat` 12.11).
- A recurrence carried through memory costs about 11 per link at 1 thread (11.07), against 4.02 in a register. Unrolling recovers only about a quarter of that (C9 S8-12 rerun, knc-characterization.md:434-448).
- A 4-cycle chain needs 2 independent chains at 1-3 threads per core. More contexts do not shorten a single chain (ADR-0009 amendment 3 point 3, :125-127).
- C9, dependent vector add at 1 thread: u1 4.02, u2 3.02, u4 2.52. The loop costs about 2 per vector op plus 2 per loop branch (knc-characterization.md:417-432).

**Scalar FP is x87 (no SSE)**
- Scalar FP stays on x87 under the K1OM ABI (ADR-0003:7). `-march=knc` rejects SSE/AVX/MMX options (docs/gcc-knc-flags.md:19).
- x87 add: latency 3.02, 1 per cycle per core. x87 mul: latency 3.02, 1 per 2 cycles per core. x87 divide: latency 39.25 and 37.94 per core; it is not pipelined (knc-characterization.md:40-42, :143-148; knc-machine.yaml:178-198).
- The x87 compare/status-transfer chain costs 7.076 at 1 thread and 13.106 at 2. This is the full chain, not the compare latency alone (window-10 rows, S14-50; knc-machine.yaml:664-678).
- x87 tail: 7.05 per element at 1 thread. An aligned masked tail beats x87 from n=2 (C6, knc-characterization.md:382-405).
- WRF x87 chains are dependency bound (RecMII 1,116 vs ResMII 412), so unrolling or interleaving gains little there (work/tickets/S12-27.md:37, :39).

**Caches, TLB and memory**
- Geometry:
  - L1: 32 KB, 8-way, 64 B lines, no hardware prefetcher.
  - L2: 512 KB, 8-way, with a streaming prefetcher.
  - There is no L3 (ADR-0009:25-26; knc-machine.yaml:233-263, :469-489).
  - The L2 prefetcher tracks 16 streams per core within 4 KB pages (ADR-0009:101; knc-machine.yaml:480-489).
- Load latency at 1/2/4 threads (knc-machine.yaml:287-328):
  - L1: 3.03/3.08/4.13.
  - L2: 24.42/24.93/25.68.
  - Memory: 356.53/357.96/365.76.
  - ADR-0009:27 cites about 275 ns from its sources.
- Memory load throughput: 37.35 per line at 1 thread and 19.48 per line per core at 4 threads (knc-characterization.md:186). That is about 4 GB/s per core when one core runs (:47-49).
- TLB: the first-level DTLB has 64 entries for 4 KiB pages, so its reach is 256 KiB. Beyond that, each load costs about 29 ticks more at 1 thread (31.76 vs 3.02) (C4 S8-12 rerun, knc-characterization.md:263-279).
- 2 MiB pages need hugetlbfs, because THP gives none under MPSS 3.8.6. The 29-stream kernel from memory is 1.8-2.3x faster with 2 MiB pages (CURRENT_STATE.md:115).

**Gather and scatter**
- All 16 lanes in one line: latency 15.10, throughput 7.08 at 1 thread (7.02 per core).
- Lanes on 16 lines: latency 183.58, throughput 175.14 at 1 thread and 126.70 per core. That is about the cost of 16 scalar L1 misses (knc-characterization.md:37-39, :165-168; knc-machine.yaml:545-565).
- Scatter costs 11.2 cycles per additional completion line at 1 thread (marginal cost only; knc-machine.yaml:567-576).
- Consequences:
  - Vectorized histograms and scatter-adds are a no-go: modelled 3-5x slower on NPB-IS (work/tickets/S15-12.md:28).
  - When fewer than 4 iterations are left, the loop runs a scalar copy instead of a gather/scatter masked tail (ADR-0009 amendment 4, :132-139).

**Branches**
- A fixed-direction branch costs 6.22 per branch and a pseudorandom one 11.27. The difference is 5.05 at 1 thread and 10.74 at 4 (C10, knc-characterization.md:450-461).
- The penalty per mispredict is unmeasured (`branch_mispredict_penalty: null`, knc-machine.yaml:654-662).

**Prefetch rules**
- `vprefetch0` pairs with a vector op at no extra cost. `vprefetch1` costs 1.92 at 1 thread and runs at about 1 per 2.25 cycles per core at 2-4 threads (C2, knc-characterization.md:236-249).
- Distances (C5 S8-12 decision, knc-characterization.md:377-380):
  - Always issue the L2 prefetch at 32 iterations.
  - The L1 distance is 16 for 1-2 streams and 8 for many streams.
  - The L2 distance must exceed the L1 one, and an L1 prefetch is never issued without an L2 one.
  - Caveat: the S8-12 rerun found 32/64 faster for the 4-thread stream/stencil cases (knc-machine.yaml:600-620).
- Outstanding requests:
  - The R01 guide gives about 38 combined requests.
  - 56-60 L2 MSHRs is a range from the R06 sample, not a production 7120 constant.
  - No usable production limit is established (knc-machine.yaml:491-543).

**Threads per core for one program's speed**
- Design default: tune for 4 per core; `--param=knc-threads-per-core=N` targets fewer. M4's serial programs run at 1 per core and WRF at 2 (ADR-0009:36-39, amendment 3 point 4 :128-130; gcc-knc-flags.md:15, :74-75).
- S12-21: the density-1 build was 8.7% slower on NPB-MG in both orders. The whole-program effect of the imul fix was neutral: a 2-pair A/B within about ±1.5%, with ludcmp +2.8% (s12-21-phase1.md:174-181; work/tickets/S12-21.md:107).
- S15-44: at density 1, ludcmp ran at 0.876 (from scheduling) and gemm at 0.975 (from unroll), but STREAM lost 8% (1.082) and NPB-MG 9% (1.086). The cause was a doubled memory-bridge cost, which rejected in-order FP reductions and strided stores (docs/research/s15-44-density-param.md:10-25, :72-73, :173).
- S15-75 fixed this. Density 1 now gives ludcmp 0.884, atax 0.960, gemm 0.972, STREAM 1.013, MG 1.000 and CG 0.957 (s15-44-density-param.md:205-209; work/tickets/S15-75.md:67).
- S8-20: the small-loop unroll follows density (gcc-knc-flags.md:75). Density 1 lost 3-7% on long streams (CURRENT_STATE.md:255).
- OpenMP, S13-02: the best single density beats 4 per core on all five programs (CURRENT_STATE.md:112):
  - CG -18.5% and EP -13.4% at 2 per core;
  - IS -42.8%, MG -19.8% and STREAM -20.3% at 1 per core;
  - switching team size per region is about 12x slower (MG replay).
- The OpenMP default stays at 4. The S13-02 approve note says long compute-heavy programs (HPCG, MilkyWay) lose about 10% at 2. What was measured: HPCG +11% and knc-boinc +10%, and the MilkyWay pilot was killed at 1200 s. `GOMP_KNC_THREADS_PER_CORE=1-4` is available (work/tickets/S13-02.md:53, :55).
- Using a sibling context for a serial program (S15-52 phase 1): a helper prefetch thread is 1.18x over the best in-thread hint on the NPB-IS scatter at 1 worker per core, and 0.97x at 2 (CURRENT_STATE.md:28).
- S15-28: the serial geomean of `-mphinix` is 0.974 of -O2. The best measured combination (LTO, threads-per-core, 2 MiB pages) is 0.951 (CURRENT_STATE.md:28).

Source note: every figure above was checked against the cited lines in the repo at HEAD 5d204388. STATUS.md is unmodified (103,102 bytes), so the earlier note that it was 0 bytes no longer applies.

Corrections against the draft:
- **Citations fixed:**
  - C9 memory rerun: :434-448, not :431-447.
  - C5 decision: :377-380, not :354-358.
  - S15-44 figures: :10-25, :72-73, :173 and :205-209, not :10-42.
  - x87 compare: yaml :664-678; the measurement comes from the window-10 rows.
  - S12-27: :37 and :39.
- **Imul cost:** the cost table now prices it at 10 for QI/HI/SI/DI and 20 for TI.
- **Qualifiers added:**
  - The L2 MSHR 56-60 range is not a production constant.
  - The C5 rule has the 32/64 caveat.
  - The 12x per-region figure is the MG replay.
  - The ±1.5% has a ludcmp +2.8% outlier.
  - MilkyWay's "about 10%" comes from the approve note, but the pilot was killed and not measured.
- **Stale STATUS.md note** replaced.

## B. Single-core (serial) work so far

STATUS.md was briefly empty at 20:27 while it was being regenerated. It was rewritten at 20:28 (commit 5d204388, 103 KB), so its rows come from `git show HEAD:STATUS.md`. Ticket results come from `work/tickets/<id>.md` (the submit, approve and lead-note lines). All ratios are time new/old (below 1 is faster) unless marked "x faster".

**Ceiling.** One thread issues at most one bundle every other cycle (`docs/research/knc-machine.yaml:90` `thread_issue_interval: 2`). One serial worker's FP64 ceiling is therefore 9.9 GFLOP/s (CURRENT_STATE.md:29). Overall: serial -O2 is a median 2.194x faster than GCC 5.1.1 on 17 programs, with a one-sided 95% lower bound of 2.162x (M4, CURRENT_STATE.md:42). On ordinary whole programs, -O2 runs at 0.993x the speed of GCC 5.1.1, -O3 at 1.055x and -mphinix at 1.059x (S15-63, CURRENT_STATE.md:22).

**Vectorizer and IMCI codegen (all shipped except S15-72)**
- Masked tails that never touch an unmapped page (S8-02): mat8 3.4x faster, short loops up to 1.8x faster, stencils 4-6% faster. Remainders of 1-3 on unaligned data are 1.2-1.3x slower; this was accepted.
- Small leftovers go scalar (S15-72, state `review`; ADR-0009 amendment 4, `docs/adr/0009-knc-tuning-model.md:132`). When fewer than 4 iterations are left, the loop now runs a scalar copy instead of the gather/scatter masked epilogue. dlsoda-vdp went from 1.282x to 1.151x of GCC 5.1.1. A two-iteration loop is still 1.29-1.30x slower than novec (S15-95, ready).
- Memory operands and `{1to16}`/`{1to8}` broadcasts on add/sub/mul/FMA (S8-06): mat16 2.1x faster, mat8 1.5-1.65x faster, short loops 16% faster, affine streams 7% faster.
- -O2 cheap cost model and stride versioning (S8-09): corpus loops vectorized at -O2 went from 17 to 64.
- Gather/scatter: 16-lane (S5-13, CURRENT_STATE.md:106) and 8-lane double/long via int index (S5-14), which the lead's approve note reports as passing on the card.
- Alignment: -malign-data=cacheline and the L2 parameter set to 256 KB (S8-14). Misaligned masked access uses a guarded aligned split (S4-14), applied only when the cost model is bypassed. Unaligned packed copies use unmasked load/store pairs at address and address+64 (S3-05).
- Streaming stores beyond L2 (S8-13): about 30% faster beyond L2. Starting them at 256 KB is 15-31% faster at 288-448 KB (S8-14 note).
- Copy/fill loops stay vector loops instead of glibc calls (S15-66): STREAM copy 0.806. Tiny memmove/rotate loops also stay loops (S15-69): fannkuch went from 1.37x to 1.14x of GCC 5.1.1's time.
- Bridge cost at density 1 (S15-75): ludcmp 0.884, atax 0.960, gemm 0.972, STREAM 1.013, MG 1.000, CG 0.957.

**Scheduling**
- Pipe model v0 (S6-06, shipped): stencil1 4-7% faster, mat8 10% slower. The owner accepted the loss for the time being, pending the Sprint 8 small-matrix work. (S8-19 removed a separate 1.105x mat8 loss caused by alignment nops, from S8-08.)
- Scheduler experiment (S9-20, flags only, nothing shipped): at 1 thread/core, scheduling helps vector code 4-12% (nosched affine 1.11, prepress affine 0.92) and hurts x87 (pre 1.21/1.25). At 4 threads/core every variant is 0.992-1.013.
- Compare/branch pairing kept adjacent in scalar blocks (S12-31, shipped): HPCG +8.8%. zlib gives back 2-3% but stays about 2.5% faster than GCC 5.1.1.
- Pairing-by-encoding model refresh (S14-03): no-go. Schedules changed, but no kernel ran faster.
- SMS, selective, superblock and pre-RA pressure scheduling (S15-26): no-go at 1 thread/core; 4 threads/core was not run. HPCG was within 0.8%, and CG's best was 0.98, inside its own 17% noise. The patch is kept in `docs/research/s15-26/`.

**Unrolling and chains (shipped)**
- Small-loop unroll x4 (S8-15): mat16 0.787 and stencil1 0.906 at 1 thread/core. At 4 threads/core affine_f64 lost (1.032-1.072).
- Unroll follows thread density (S8-20): at density 4, affine_f64 0.931/0.994. At 1 thread/core long streams still want unroll 4 (3-7%, backlog E7-12).
- `--param knc-threads-per-core`: two reduction chains at 1-3 threads/core (`docs/gcc-knc-flags.md:74`).

**Prefetch (shipped)**
- Two-level prefetch (S8-03): L2-sized streams 11-21% faster, memory-sized 2-4% faster. Short loops of length 5 and 13 are 9-13% slower; this was accepted.
- Masked rows are prefetched (S8-21): column loop 0.662 at density 4, 0.809 at density 1.
- Unknown-trip prefetch unroll capped at 2 (S15-73): fannkuch scalar runs at 0.830 of GCC 5.1.1's time. Against the build before the change, ludcmp is 0.936 and EP 1.012.

**Inlining, dispatch and alias**
- -O2 uses the -O3 inline limits (S15-70, state `doing`; red approved): tramp3d 0.697 of -O2 (1.058x GCC 5.1.1), dev geomean 0.997, text up to +27% (CURRENT_STATE.md:25).
- Switch dispatch reads the opcode byte once (S15-71 diagnosis, S15-74 fix, shipped): clox-equality went from 0.897x to 1.019x of GCC 5.1.1's speed, fib to 1.032x, and all nine clox benchmarks are ahead.
- Alias precision, -fipa-pta with and without LTO (S15-25): no-go. No hot loop changed, and LTO+ipa-pta loses two NPB-MG vector loops.

**x87, div/sqrt and math**
- x87 register allocation, scalarization and fsqrt/fdiv scheduling (S15-04): no-go, about 1.3% modeled. The 8-deep x87 stack blocks keeping sums in registers.
- Scalar double in zmm lane 0 (S14-44): no-go, models 1.20x against a 1.5x bar.
- Faster double-to-int conversion (S15-07): no-go. fldcw costs only 7 ticks, and the only exact alternative is 1.28-1.40x slower.
- Correctly rounded vector div/sqrt (ADR-0003 point 4, `docs/adr/0003-fp-defaults-and-division.md:18`): FP32 in S5-10/S5-11, FP64 since S10-09. Scalar FP stays on x87.
- libknc_vmath via -mveclibabi=knc (S10-03, ADR-0014; shipped). Vector over scalar libm, memory set, 4 threads/core: expf 3.26x, logf 2.70x, powf 2.46x, exp 1.57x, log 1.20x, pow 2.35x, WRF-shaped column 3.14x (CURRENT_STATE.md:52). Double exp/log/pow are 1.5-1.8x, 1.1-1.3x and 2.2-2.7x faster on the three card profiles (S12-18).
- Fast math (S15-77): stays user-only (owner decision 2026-11-21, CURRENT_STATE.md:119). Geomean 1.026 (-O3) / 1.024 (-mphinix) on 22 programs (median 1.005/1.010). It breaks clox, Q2 and MilkyWay. Real gains are only in EP 1.36x, atax 1.18x and tramp3d 1.12x.

**PGO, LTO and -mphinix**
- PGO and branch hints (S9-18, works but is not a default): PGO 0.809 (skewed) and 0.788 (calls), 1.002 on pointer chasing. Hints give at most 4% and can cost 4-5%. zlib is about 0.8% faster (S11-17).
- LTO (S14-07, works with no GCC change; not the default): the host model predicts 1.00 on most units (`docs/research/s14-07-lto.md:205`). MilkyWay runs at 0.913 of -mphinix (`docs/research/s15-28-autotune.md:34`). The fp-contract guard it needed is S15-16 (done).
- -mphinix (S8-16; pathologies fixed by S8-22): -O3 with no alignment peel and no cunrolli growth. mat16 went from 12.9x slower than -O2 to 0.82-0.92 of -O2.
- Autotune phase 1 (S15-28, 18 development units, serial): -mphinix is 0.974 of -O2 by geomean. The best measured combination is 0.951 of -O2, mostly from whole-program choices (LTO, threads-per-core, 2 MiB pages).

**Loop nests**
- Hand-transformed nests (S15-10): ludcmp 23x and jacobi-2d 1.39x faster. Each helps only one program and GCC cannot do either without graphite, so all four are no-go.
- Graphite (S15-15): no-go. It loses vectorization and runs 3.9-11.6x slower.
- Order-preserving interchange plus register tile (S15-92, hand prototype only): ludcmp 7.7x, cholesky 5.5x, byte-identical output. Cholesky's gain is setup-only, and ludcmp's solve alone is 1.52x. A compiler pass still needs an independent-source transfer test.

**Pattern.** What shipped addresses memory, vector shape, prefetch and dispatch. Pure in-order latency hiding at 1 thread/core is still mostly open: scheduler variants help vector code only by 4-12% (S9-20), and the x87 levers are all no-go.

---
Corrections made:
1. STATUS.md: it is not 0 bytes now. It was rewritten at 20:28:38 EST, 103,102 bytes, commit 5d204388.
2. S15-28: 0.974 is -mphinix against -O2, not "serial geomean".
3. S6-06: S8-19 fixed a different mat8 loss (the S8-08 alignment nops). Owner approval was "for now".
4. S3-05: "unpack/pack pairs" became the approve wording "unmasked load/store pairs at address and address+64".
5. S15-73: ludcmp and EP are measured against the previous build, not GCC 5.1.1.
6. S15-92: added the caveat that cholesky's gain is setup-only and ludcmp's solve alone is 1.52x.
7. S15-07: the slowdown range is 1.28-1.40x.
8. S5-13 was added as the 16-lane gather/scatter ticket; the line still cites CURRENT_STATE.md:106.
9. Added context lines:
   - M4's lower bound (2.162x).
   - S15-75's CG 0.957.
   - S8-03's accepted short-loop loss.
   - S15-26 ran at 1 thread/core only.
   - S15-95 is in state ready.
   - The citation for the fast-math decision (CURRENT_STATE.md:119).
10. Fixed the inverted wording for S15-63 and S15-74. Those figures are relative speed (above 1 is faster), not time.

Every other number and line citation was checked against the repo and matches.

## C. Single-core performance: what has been measured, and how far it is from the per-thread limit

**Headline results (one thread, GCC-KNC against GCC 5.1.1)**
- **M4 gate (accepted 2026-11-16):** strict serial `-O2 -march=knc` against `-O2` on 17 programs, card 7120 full profile, six AB/BA pairs. Median **2.194x**, one-sided 95% LB **2.162x** (bar 1.25x), CI 2.137-2.223. Regular numerical code gains 1.6-3.8x (PB-cholesky 3.78, PB-atax 3.14, STREAM 2.78, NPB-CG 1.99, NPB-MG 1.58). Integer, branchy and scalar-FP programs gain 5-15% (NPB-IS 1.15, NPB-EP 1.09, HPCG 1.08, zlib 1.06, SQLite 1.05). bzip2 (held out) lost at 0.927x (CI 0.900-0.936). It is a documented known limit. Sources: `docs/research/m4-result.md:3-21`, `CURRENT_STATE.md:42`.
- **bzip2 follow-up:** S14-16 stopped the compiler parking scalar integers in mask registers: a mask-to-GPR move now costs 4 (a spill) instead of 1, and zlib has 0 scalar kmov round trips. S14-17 stopped the operand swap on a repeated unsigned compare, so the compare reuses the flags and folds its load: a byte-compare loop runs about 10% faster on the card (7.46 to 6.67 ns/byte). The bzip2 speedup itself "is confirmed at the M5 gate", so it is not measured yet. Sources: `work/tickets/S14-16.md:79` (approve 2026-11-18), `work/tickets/S14-17.md:34`, STATUS.md:147-148.
- **S15-63, untuned whole programs** (serial, one core, Turbo on). Each of the 6 programs is counted once: -O2 **0.993**, -O3 **1.055**, -mphinix **1.059**. Without clox: 1.021 / 1.067 / 1.067. Losses: fannkuch-redux 0.732, tramp3d-v4 -O2 0.738 (but 1.484 at -O3), clox 0.965 (equality 0.897). Sources: `docs/research/s15-63-whole-programs.md:5-9`, STATUS.md:257.
  - Fixes since then:
    - S15-74 makes the switch read the opcode once. All nine clox benchmarks now beat GCC 5.1.1 (equality 0.897x -> 1.019x, fib 1.032x, the rest 1.006-1.057x).
    - S15-69 keeps memmove-shaped loops as loops: fannkuch-redux goes from 1.37x to 1.14x of GCC 5.1.1's time.
    - S15-73 caps the prefetch unroll at 2: fannkuch's scalar form runs at 0.83x of GCC 5.1.1's time, and -O2 at 1.109x, the rest being the masked-tail cost. NPB-EP pays a known +1.2%.
    - S15-70 (tramp3d -O2 inline limits) is in progress.
    - Sources: `work/tickets/S15-74.md:49`, `S15-69.md:57`, `S15-73.md:57,69`, STATUS.md:263-268.
- **S15-62, hard cases** (adaptive solvers, pointer chasing, search): all 76 results correct. The only -O2 loss is dlsoda-vdp at 1.334x GCC 5.1.1's time. The card ablation puts 77% of the gap on vectorized 2-element loops (masked gather/scatter epilogues) and 17% on memcpy/memset from loop distribution. S15-72 (waiting for review) sets `--param=vect-masked-epilogue-min-niters=4` for -march=knc. In its own card job, dlsoda-vdp goes from 1.282x to **1.151x** of GCC 5.1.1. The N=2 reproducer still runs at 1.29x of the no-vector build, which is recorded as an open gap for a separate ticket. Sources: `work/tickets/S15-62.md:68,78`, `work/tickets/S15-72.md:64-68`, STATUS.md:266.
- **S15-57, breadth check** on TSVC-2, LLVM SingleSource, Rodinia and PolyBench. These are **interim round-1 numbers and the ticket is still in progress**. -O2 gives **1.357x** over all, **1.119x** outside TSVC and **1.068x** by suite vote. 314/325 runs are verified and 16 are below 0.95x. Reruns are queued. They cover OpenMP (libgomp was not staged in round 1) and `-ffp-contract=off` arms for six mismatches: gramschmidt, cfd and heartwall against GCC 5.1.1, plus seidel-2d, s126 and himeno for Graphite against -O3. The interim doc `docs/research/s15-57-breadth.md` is only on branch `s15/S15-57`, not on main. Sources: `work/tickets/S15-57.md:66-68,74`, STATUS.md:251.

**Where single-thread time still goes**
- **S15-83**, run-time shares of 25 programs (23 profiled), from one SIGPROF-sampled serial launch each, classed by the first autopar refusal at N=60. Each share is an upper bound: alias 20.9%, exit 13.9%, libraries/kernel 13.2%, other (carried scalars, real dependences) 13.1%, already parallelized 12.3%, fp_reduction 11.5%, code outside loops 8.3%, indirect 3.7%, cost 2.0%, call 1.2%. Exit-bound programs: clox 83%, SQLite 53%, zlib 46%. Source: `docs/research/s15-83-serial-shape.md:13-19,22-24,45`.
- **Dispatch / interpreters:** the clox dispatch head now matches GCC 5's (S15-74). The `exit` class stays out of reach for parallelization with exact results (`s15-83-serial-shape.md:45`). Two single-thread interpreter levers from the moonshot review are ticketed but not started: S15-104 (specialize the value path across handlers) and S15-110 (fuse hot dispatch pairs with handler clones).
- **x87 share (scalar double):**
  - S15-04 found the patterns only in MilkyWay nbGravity. Keeping its 3 accumulators and 3 invariants in registers would need an x87 stack about 14 deep against the 8-deep register stack, an ISA limit. All legal fixes together model at about 1.3% whole-program (ceiling 2.2% with `-fno-math-errno`), and below 1% on any other unit. Verdict: no-go. Sources: `docs/research/s15-04-x87-census.md:13-21,58,112-115`, `work/tickets/S15-04.md:61`.
  - S15-07: the fnstcw/fldcw switch costs only about 7 cycles, and the only exact alternative is 28-40% slower. Verdict: no-go. Sources: `work/tickets/S15-07.md:35,39`, STATUS.md:189.
  - S14-44: scalar double in zmm lane 0 models at best 1.20x on tree build (bar 1.5x), and no M4 program shows a 5% whole-program gain. Verdict: no-go. Sources: `docs/research/s14-44-lane0-scalar.md`, `work/tickets/S14-44.md:72`, STATUS.md:170.
  - x87 issues alone: it does not pair with a scalar instruction (S12-31 microbenchmark). Saturated FMA uses 0.071 nJ/flop, 34x less than x87 (C12 card power run). Sources: `docs/research/s14-03-model-disagreements.md:14` (row 1), `CURRENT_STATE.md:110` (C12).

**Gap to the per-thread hardware limit**
- **The in-order rule that sets the limit:** one context issues at most one bundle every 2 core cycles. A legal U/V pair counts as one bundle, and the core issues 1 bundle per cycle (`docs/research/knc-machine.yaml:90-110`, `thread_issue_interval: 2`, `core_bundle_rate: 1`). The machine file notes that pairing or slow decode can lengthen the interval. On the card, one thread gets 2.08 cycles per vector op, and two threads reach the core's limit of one vector op per cycle (`docs/research/knc-characterization.md:17-19`). A serial program can therefore use at most half of the core's issue slots, before any stalls.
- **S14-26, SMS bound** (knc-twin, static bodies):
  - Five of six M4 hot loops (GEMM, Jacobi, heat-3d, MG, zlib) have a critical path no longer than ResMII. Their ResMII is set by context spacing (GEMM: 5 issue events -> ResMII 10), so software pipelining has a **0%** cap on them.
  - Only NPB-CG has headroom: a cap of 25% of its loop (MII 12 vs CP 16), or **21.060%** after multiplying by its historical PC share. That share is not qualified for current whole-program timing.
  - All of these are static upper bounds, not measurements.
  - Sources: `docs/research/s14-26-sms-bound.md:3-11,41-46,58-60`, `work/tickets/S14-26.md:58`.
- **Model against card measurement (knc-twin, one thread, L1):** for int8 dot `.L8`, the twin predicted 1.78 against a measured 1.995 MAC/cycle (11% pessimistic). For `.L78` it predicted 1.68 against 1.526 (10% optimistic). Source: `docs/research/intdot-baseline.md:194-201`. The twin's disagreements with `knc.md` on measured or assumed rules are listed in `docs/research/s14-03-model-disagreements.md`.
- **Not established:** there is no whole-program measurement of the achieved issue rate against the one-bundle-per-2-cycles limit for the M4 or S15-63 programs. S14-44 also records T_lb/T_meas as unknown for its shapes because no matching native region timing exists (`s14-44-lane0-scalar.md:17-19`). Apart from the static loop bounds above, the measured gap to the per-thread limit is still open.

---
Corrections made:
1. Dropped "No single-thread lever is ticketed beyond S15-74". S15-104 and S15-110, both interpreter levers, are ticketed and not started.
2. S15-72: the 1.151x result is measured against S15-72's own 1.282x baseline, not S15-62's 1.33x. Said so.
3. S15-62: "caused by n=2 epilogues" now gives the ablation split, 77% vectorized 2-element loops and 17% memcpy/memset.
4. S15-04: "14 stack slots" changed to "an x87 stack about 14 deep against the 8-deep register stack".
5. Issue limit: it is per bundle (a U/V pair is one bundle), not per instruction. Added `core_bundle_rate`.
6. S15-57: the interim doc is only on branch `s15/S15-57`. The "six FMA/Graphite mismatches" are now named.
7. S15-83: shares are upper bounds by first refusal, over 25 programs with 23 profiled. Line citations fixed to 13-19, 22-24 and 45.
8. Small additions: M4 CI and approve date, S14-17's card number, S15-73's -O2 1.109x and the EP +1.2% cost.

Verified unchanged: the M4 figures, S15-63 figures, S15-74/69 numbers, S14-26 caps, intdot figures, C12 34x, S15-07 7 cycles and 28-40%, and S14-44 1.20x against the 1.5x bar.
