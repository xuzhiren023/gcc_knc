# Matrix/tensor optimization layer: independent review (2026-11-19)

Review of [matrix-layer-proposal.md](matrix-layer-proposal.md). The owner asked for it, and a Claude subagent wrote
it after reading gcc_knc read-only, with no card contact. PhiWeather relayed it and the lead filed it on
2026-11-19. The lead's check of its [M] citations is in the section "Lead verification" at the end.

Labels: [M] measured in GCC-KNC (file cited), [S] cited source or spec, [E] estimate, [U] unknown. Effort figures and
targets are [E] estimates, not commitments.

## 1. Verdict

The core idea is sound: IMCI already has every primitive a fast matrix kernel needs. But the proposal aims at the
wrong layer. On KNC, speed comes from a register-blocked micro-kernel plus packing, software prefetch and thread
placement. Intel shipped that as a library (MKL); ICC only recognised matmul nests and called it. A GCC-internal
"matrix instruction" adds almost nothing until there is a fast kernel to lower into.

The biggest risk is automatic recognition of ordinary C/Fortran loops. GCC-KNC has already measured three blockers:
GCC's loop analysis fails on this code, Graphite tiling destroys vectorisation, and the strict FP contract forbids
reordering reductions.

The most valuable first step is to write and measure one hand IMCI DGEMM/SGEMM micro-kernel, on one core and then on
60 cores. In parallel, rebuild decode GEMV around an exact-order packed weight layout. Neither needs a GCC change.

## 2. Grading the findings table

- **No new opcode:** correct.
- **Compiler-level matrix instruction:** partly. GCC can carry an opaque IFN/builtin with shape arguments. But GIMPLE
  has no matrix type and no standard optab names a matmul. Nothing produces the IFN, since C/C++ has no matrix
  operator, and nothing optimises across it.
- **IMCI can implement it:** correct, and understated. The card measured register-resident FMA at 2,286 GFLOP/s, 96%
  of FP32 peak [M knc-characterization C12]. Intel's native DGEMM reached 89.4% [S Heinecke et al. 2013].
- **Runs natively:** correct, with a missing caveat. The PCIe link is Gen2 x4 at 1.41-1.67 GB/s [M CURRENT_STATE
  S11-02], so the data must live on the card.
- **Recognition "straightforward for structured":** wrong.
  - PolyBench: "dependence analysis failed" (scev_not_known); no interchange or tiling. Naive ijk at -O3 gets
    neither interchange nor vectorisation [M s15-10, optimization-review-2026-11-18].
  - Graphite with isl made gemm at least 10x slower, because transformed subscripts become gathers [M s15-15].
  - Only Fortran MATMUL and explicit BLAS calls are reliably structured.
- **GPU functional parity:** partly.
  - Works: FP32, and FP16 inputs with FP32 accumulation (exact products, exact {float16} up-conversion).
  - BF16 needs a {uint16} load plus a shift.
  - No counterpart: TF32, FP8, INT8 dot-product, structured sparsity.
  - GPU accumulation order is unspecified, so the honest claim is "same API semantics", not "same results".
- **Bandwidth not the only bottleneck:** correct, but it misses the sharper point: for decode GEMV the bound is not
  even reached. The kernels get 68%/48%/38% of matched read for fp32/fp16/int8. The causes are scalar address and
  prefetch control, 20 vector register copies per iteration, and x87 horizontal reductions [M knc-memory-bandwidth
  S11-09].
- **Final conclusion:** partly. "Feasible" is true, but "modern matrix/tensor capability" and "closer to
  theoretical" are unscoped.
  - S15-55 found no hot fixed-shape small-matrix product in any M5 unit.
  - The only corpus targets are Q4 dgemm, PB-gemm and the planned decode GEMV [M s15-55, favorable-targets].
  - A library delivers most of the value; the compiler layer is the smaller and later part.

## 3. Corrections and missing facts

**Peaks**
- 61 x 1.238 GHz x 8 x 2 = 1208.3 GFLOP/s FP64, 2416.6 FP32 [E from S ARK].
- One core serves the card OS, so 60 are usable: 1188.5 / 2377.0 [M favorable-targets, C12].
- Turbo is 1.333 GHz, but under full FMA load the clock stayed at 1,238,094 kHz [M C12], so do not plan on Turbo.
  *(Lead: superseded the same evening, see "Lead verification".)*

**Bandwidth**
- 352 GB/s = 16 channels x 5.5 GT/s x 4 B, a paper figure.
- Measured best medians: read 185-189, triad 167-168, copy 164-166 GB/s [M CURRENT_STATE sweep 3,
  knc-memory-bandwidth].
- Colfax reported 176 GB/s STREAM [S via host-phi-workstation].
- Plan with about 185 GB/s read.

**Facts that decide GEMM design**
- *Issue:* in-order core. One hardware thread issues a vector op at most every other cycle; two threads reach one per
  cycle [M knc-characterization point 1]. One thread caps at 50% of peak, 9.9 GFLOP/s FP64 per worker.
- *Latency:* FMA 4 cycles, permutes and swizzles 6, memory-operand instructions 12 [M points 1, 3]. Folding a
  broadcast is free in throughput but lengthens dependency chains.
- *Registers and caches:* 32 zmm and 8 mask registers per thread; L1D 32 KiB and L2 512 KiB per core, no L3. L1 is
  shared by 2-4 threads, so a 30x8 DP kernel with kc=64 needs 15 KiB of A panel per thread [E]; threads on one core
  must share panels.
- *TLB:* 64 DTLB entries x 4 KiB = 256 KiB reach. THP gives no 2 MiB anonymous pages under this MPSS, but
  MAP_HUGETLB does [M S15-11]; use hugetlbfs for packed buffers.
- *Prefetch:* software prefetch is essential (vprefetch0/1 at 8/64 lines) [M S11-09].
- *References:* there is no KNC ICC or MKL here [M s15-51], so every reference must be hand code on this card.

**Integer and quantized formats**
- Only 32/64-bit integer lanes: no 8/16-bit SIMD integer arithmetic and no dot-product instruction. vpmadd231d is a
  modular int32 multiply-add. INT8 buys bytes, not FLOPs.
- The Sf32 memory operand accepts {float16}, {uint8}, {uint16}, {sint16}, {1to16} and {4to16}, but not {sint8}, so
  signed int8 needs a separate up-converting load [M knc-conversions, imci-vs-avx512].
- INT4 has no up-conversion: about 2-3 extra ops per 16 weights [E].
- FP16 up-conversion is exact and ignores DAZ; there is no FP16 arithmetic.

**Memory:** 16 GB. A 7B model fits at fp16 (14 GB, little headroom) or int8; 13B only at int8 or below [E].

## 4. Design critique

GCC has no matrix type to "preserve". Front ends lower to GIMPLE, loops become a CFG, and arrays become MEM_REFs
recovered via SCEV.
- Only gfortran sees MATMUL. It already inlines small ones (-finline-matmul-limit) or calls libgfortran/external BLAS
  (-fexternal-blas, -fblas-matmul-limit).
- Loop distribution recognises only memset, memcpy and memmove.
- "Preserve matrix structure" fits LLVM with Clang matrix types, or MLIR, not GCC.

What LLVM did:
- Clang matrix types are experimental and fixed-size. They lower to llvm.matrix.* on flat vectors via
  LowerMatrixIntrinsics. This suits small constant matrices; it recognises no loops.
- The loop precedent is Polly's MatmulOptimizer: pattern-match in SCoPs, then BLIS-style tiling and packing around a
  micro-kernel. It needs affine, alias-free regions and took years.
- ICC -qopt-matmul recognised the triple loop and called MKL [M s15-51 row I33].

Options, best value per effort first:
- **(c) Library micro-kernels,** BLIS-style or LIBXSMM-style static. Hook them in via BLAS symbols, gfortran
  -fexternal-blas, and a KNC variant of libgfortran matmul_r4/r8, which already has target variants and dispatch
  [M knc-libgfortran ll.321-322].
- **(b) Narrow idiom recognition:** a perfect affine 3-deep C+=A*B nest becomes a library call with runtime alias
  versioning. Only after (c), and gated on the project's 5%-on-two-programs rule.
- **(a) An IFN with shapes,** only if fusion is later needed.
- **(d) RTL patterns:** the wrong level for matrices. The needed patterns already exist: *knc_fma<mode>4 231/132/213,
  *knc_fma<mode>4_bcst with folded {1toN}, and swizzle reductions [M imci.md:779-878, 1893-1982].

Today the backend can emit micro-kernel instructions but lacks loop legality, tiling and register blocking (S15-10 and
S15-15 were no-gos). The one shipped GEMV kernel is inline asm (tests/bench/membw/membw.c:379-392).

## 5. Performance reality

**GEMV (decode)**
- Intensity is 0.5/1/2 FLOP/B for fp32/fp16/int8. At 185 GB/s the bounds are 92.5/185/370 GFLOP/s, which is
  3.9%/7.8%/15.6% of FP32 peak [E].
- Measured: 62.7/87.3/140.1 GFLOP/s, or 31.3/43.6/70.0 Gweights/s [M S11-09].
- 7B int8 decode: about 10 tok/s now, about 26 at the read bound [E].
- Target: 85-90% of matched read, about 155-165 GB/s for fp32 [E], in line with knc-bandwidth-moonshot's 145-180.

**GEMM**
- The ridge point is 6.4 FLOP/B FP64 and 12.8 FP32, so n >= 77 clears DRAM [E].
- The real limits are in-core: at least 2 threads per core, enough accumulators for 4/12-cycle latency, shared L1
  panels, and about 10.7 B/cycle of L2 per core [E from M].
- Published: Intel native DGEMM 89.4% (944 GFLOP/s, pre-production card), HPL 78.8% [S]; Colfax 984 GFLOP/s DGEMM on
  a 7120P, 83% of the 60-core peak [S].
- A 30x8 DP register block is reported [S arXiv 1611.08035].
- Today's GCC-KNC: serial PB-gemm takes about 0.76 s for 268 MFLOP, which is 0.35 GFLOP/s or 3.5% of the 9.9 serial
  ceiling. Hand k-blocking gave 1.046x [M s15-15, s15-10].
- Credible targets: library DGEMM at 70-80% of 1188.5 (830-950 GFLOP/s) for n >= 2048. Recognised loops reach that only
  through the library call. Compiler-generated tiling should not be expected to beat 30-50% [E].
- Host offload is not viable: n=4096 DP moves about 0.40 GB over about 1.6 GB/s (0.25 s), against about 0.15 s of
  compute [E].

## 6. Numerical contract (no fast-math)

GEMM can be bit-exact if SIMD lanes span output columns and k runs ascending in each lane, provided that:
- the contraction policy matches (with -ffp-contract=off use vmul+vadd, which halves peak; the project's bit-identical
  builds use contraction off [M ADR-0003 §3, S15-55 §3]);
- the first term starts on +0, to keep signed zero;
- k-blocks are applied in order;
- threads partition M/N only, never K.

Split-K, Strassen and 3M/4M stay behind explicit flags.

Row-major GEMV vectorised along k cannot be exact, because fold_left_plus is a serial chain on KNC. The fix is
interleaved packed weights, 16 rows per zmm, so each lane sums its own row in k order. The weights are packed once,
so there is no run-time cost.

The current S11-09 kernels already reorder the sum. Their "exact" check used exactly representable inputs, so it
never tested rounding order [M S11-09].

x87 scalar tails can differ from vector lanes, so use masked vector tails instead. FP16/INT8 up-conversion is exact;
down-conversion rounds by MXCSR.RC. Anything beyond IEEE rounding stays behind explicit flags [M ADR-0003 §6].

## 7. Staged plan

| Stage | Effort [E] | Work | Go condition |
| --- | --- | --- | --- |
| 0 | 1-2 wk | Hand IMCI DGEMM/SGEMM micro-kernels (30x8 DP, about 30x16 SP) with packing, folded {1toN} and prefetch; knc-twin first; one core at 1/2/4 threads | >= 85% of per-core peak at >= 2 threads (>= 16.8 of 19.8 GFLOP/s DP); diagnose below 60% |
| 1 | 1-2 wk | 60-core blocked GEMM, M/N partitioning, shared panels, hugetlbfs | >= 70% of 1188.5 for n >= 2048, bit-exact against the k-ascending reference |
| 2 | 1-2 wk | Decode GEMV library with interleaved packed fp32/fp16/int8 and exact row order | >= 85% of matched read (fp32 >= 155 GB/s) and exact on random non-exact inputs |
| 3 | 1 wk | BLAS subset, gfortran -fexternal-blas, KNC matmul_r4/r8 in libgfortran | Q4 dgemm matches Stage 1 rate and results |
| 4 | 3-6 wk | Narrow matmul idiom recognition, then a library call with alias versioning | Fires on PB-gemm and Q4, zero miscompiles across the corpus plus YARPGen, passes the >= 5% whole-program gate on two units |
| 5 | months | IFN with shapes and fused epilogues, mixed-precision tensor ops | Only if Stage 4 shows epilogue fusion is a measured bottleneck |

## 8. References checked

- **LinpackXeonPhi2013.pdf:** fetched, but text extraction failed, so its numbers come from abstracts: DGEMM
  89.4%/944 GFLOP/s, HPL 78.8%. It supports "IMCI can reach near peak" and option (c), a hand-tuned library. Its
  kernel scheme is unverified.
- **LLVM LangRef matrix intrinsics:** the section was not reached in the fetch window. Verified instead through the
  LowerMatrixIntrinsics.cpp source and the Clang MatrixTypes docs (experimental). It partly supports the claim: small
  fixed shapes, front-end driven, no loop recognition.
- **gccint Patterns.html:** describes define_insn only, so it supports option (d), not a matrix operation. Standard
  Pattern Names for Vectorization has dot-product, fold_left_plus, vec_duplicate and gather_load, and no matmul.
- **libxsmm_samples:** shows KNC builds (OFFLOAD=1 KNC=1, static fixed-MNK kernels, SPECFEM on a 5110P). The
  1.4.3-era README says the JIT had no IMCI and KNC was off by default; current READMEs no longer mention KNC (the
  removal version is unverified).
- **Also checked:** Intel ARK 7120P; Polly matmul (llvm-commits 2016-05/06, D114336, D137037); arXiv 1611.08035
  (snippet only). BLIS IPDPS 2014: the fetch was refused, so its KNC numbers are unverified.

GCC-KNC files read: CURRENT_STATE.md; docs/research/{knc-characterization, knc-memory-bandwidth, knc-small-matrix,
s15-55-small-matrix-census, s15-10-loop-nests, s15-15-graphite, favorable-targets, knc-conversions, imci-vs-avx512,
knc-libgfortran, s15-51-icc-inference, s15-33-clock-sensitivity}.md; docs/adr/0003-fp-defaults-and-division.md;
.work/_shared/gcc/gcc/config/i386/imci.md; tests/bench/membw/membw.c.

Unverified [U]: the Heinecke kernel scheme; whether MKL for KNC could legally be installed here; int8/int4 conversion
throughput; the actual tuned DGEMM rate on this 7120P.

## Lead verification

Checked 2026-11-19 ~21:00 EST. Two independent read-only readers checked each of the 27 [M] claims against the
cited files, and a second reader settled every disputed one. Result: 13 confirmed as written. None is wrong in a way
that changes the verdict or the staged plan, but the following need correcting before anyone builds on them.

- **Turbo:** C12 says only that the clock held at 1,238,094 kHz with no throttling. Turbo was disabled then.
  S15-33 (2026-11-19 evening) enabled it: 1,333,332 kHz in every sample under full load, 82 °C peak, no throttling,
  FMA +7.7%. The owner has left Turbo on, so plan with 1.333 GHz while it stays on.
- **Bandwidth figures:** sweep 3 alone gives read 185.1, copy 166.1 and triad 167.1 GB/s. The quoted ranges mix in
  sweep-2 values (copy 163.9, triad 168.2) and S11-09's huge-page read (189.1). S15-29 (same evening) adds the
  delivery curve: 188 GB/s read at 60 cores, latency 292 ns idle and 477 ns under full load.
- **Graphite:** the 10x-or-worse gemm slowdown applies only to the restrict build. On plain PolyBench pointers,
  graphite left gemm unchanged (0.763 to 0.762 s). The hand k-blocked gemm got 3.4x slower under graphite.
- **ICC matmul (S15-51 I33):** the row says ICC recognises a matmul nest and calls "an optimized library
  (opt-matmul)". It does not name MKL. S15-51 records no KNC-capable ICC here; MKL availability is not recorded
  anywhere.
- **Favorable targets:** there are six target rows (STREAM triad and copy, Q4 dgemm, PB-gemm, PB-jacobi-2d,
  PB-heat-3d). Q4 dgemm and PB-gemm are the only matrix-product rows. The decode GEMV has no target row; it is not
  yet in the corpus. FP32 2,377 comes from C12, not favorable-targets.
- **S11-09 GEMV costs:** the 68/48/38% figures and the three costs are in the doc. The doc calls them visible costs
  and optimization targets, not proven causes; its leading explanation also includes dependent accumulation and
  conversion work.
- **S11-09 prefetch:** vprefetch0/1 at 8/64 is the measured winner, but "essential" is not supported: packed GEMV did
  as well or better with one hint level removed.
- **Integer lanes:** 64-bit integer lanes are logic only, with no 64-bit add, subtract or multiply.
- **libgfortran matmul:** knc-libgfortran cites only matmul_r4.c (lines 321-323). It presents the target variants and
  dispatch as a configuration hazard to keep off for k1om, not as a ready hook. Option (c) must add a KNC variant
  deliberately.
- **Contraction:** ADR-0003 section 3 does not say the project's builds use -ffp-contract=off. GCC-KNC's default
  keeps GCC's contraction (ADR-0003 point 6, owner option c). The contraction-off guidance in section 6 and S15-55
  concerns users' bit-identical builds (knc-boinc, MilkyWay). A bit-exact GEMM reference must therefore name its
  contraction policy explicitly.
- **membw.c:379-392:** these lines are the inline-asm conversion and FMA helpers of the native build. The GEMV kernel
  itself is C (gemv_group) in a benchmark, not shipped compiler code.
- **PCIe and the S11-09 sum order:** both are confirmed, from separate CURRENT_STATE entries and the membw
  README/source respectively.

The review's main conclusions stand on the verified facts: there is no KNC MKL here, the GCC loop optimizers did not
transform these nests (S15-10, S15-15), and GEMV sits below its read bound. Library micro-kernels first, recognition
later, is consistent with them. Effort and target figures remain [E].
